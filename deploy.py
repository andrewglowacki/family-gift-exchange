#!/usr/bin/env python3
"""Interactive deployment walkthrough for the Family Gift Exchange.

    python deploy.py              # Windows (or `python3 deploy.py` on macOS/Linux/WSL)
    python deploy.py --dry-run    # show every command it would run, without running anything
    python deploy.py --from 5     # jump to a step (e.g. after fixing something)
    python deploy.py --test-email # only send a test email from the deployed backend (AWS) to the sender address

It explains each step, asks before running anything, and is safe to re-run: finished steps are detected
and skipped. Your answers (except the setup password) are remembered in deploy.local.json (git-ignored).
The setup password and the Gmail app password are only written to backend/samconfig.toml, which is also git-ignored.

Steps
  1. Check tools            git, AWS CLI, SAM CLI, GitHub CLI (+ Node.js if building the UI locally)
  2. Check AWS sign-in      `aws sts get-caller-identity`
  3. Your settings          GitHub user/repo, AWS region, how email is sent, passwords, hosting choice
  4. Email                  Gmail: test the app password (and send yourself a test email);
                            SES: verify the sender address, warn if the account is still in the sandbox
  5. Backend                write backend/samconfig.toml, `sam build`, `sam deploy`, read the API URL
  6. GitHub repository      commit, create the repo, set the API_URL variable, enable Pages, push
  7. Publish the UI         GitHub Actions workflow (default) or build locally and push a gh-pages branch
  8. Smoke test             check the API and the site respond, print your links
"""

import argparse
import getpass
import json
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(ROOT, "backend")
FRONTEND = os.path.join(ROOT, "frontend")
STATE_FILE = os.path.join(ROOT, "deploy.local.json")
SAMCONFIG = os.path.join(BACKEND, "samconfig.toml")

DRY_RUN = False
state = {}


# ---------------------------------------------------------------------------------------------- helpers

def say(text=""):
    print(text, flush=True)


def header(n, title, why):
    say()
    say("=" * 78)
    say(f" Step {n}: {title}")
    say("=" * 78)
    for line in why.strip().splitlines():
        say("  " + line.strip())
    say()


def ask(prompt, default=None, validate=None):
    while True:
        suffix = f" [{default}]" if default else ""
        answer = input(f"  {prompt}{suffix}: ").strip() or (default or "")
        problem = validate(answer) if validate else (None if answer else "Please enter a value.")
        if not problem:
            return answer
        say(f"  ! {problem}")


def yes(prompt, default=True):
    hint = "Y/n" if default else "y/N"
    answer = input(f"  {prompt} [{hint}]: ").strip().lower()
    return default if not answer else answer.startswith("y")


def tool(name):
    """Full path to a command-line tool (finds .cmd/.exe wrappers on Windows), or None."""
    return shutil.which(name)


def run(cmd, cwd=ROOT, capture=False, check=True, env=None, show=True):
    """Run a command (a list). With capture=True returns stdout as text. Honours --dry-run."""
    exe = tool(cmd[0]) or cmd[0]
    pretty = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    if show:
        say(f"  $ {pretty}" + (f"   (in {os.path.relpath(cwd, ROOT) or '.'})" if cwd != ROOT else ""))
    if DRY_RUN:
        return "" if capture else None
    full_env = {**os.environ, **(env or {})}
    result = subprocess.run([exe, *cmd[1:]], cwd=cwd, env=full_env, text=True,
                            capture_output=capture, encoding="utf-8", errors="replace")
    if check and result.returncode != 0:
        if capture:
            say((result.stderr or result.stdout or "").strip())
        raise SystemExit(f"\n  Command failed: {pretty}\n  Fix the problem above, then re-run: python deploy.py --from {state.get('_step', 1)}")
    return (result.stdout or "").strip() if capture else result.returncode


def quiet(cmd, cwd=ROOT):
    """Run a read-only check; returns (ok, output). Runs even in --dry-run (it changes nothing)."""
    exe = tool(cmd[0])
    if not exe:
        return False, ""
    r = subprocess.run([exe, *cmd[1:]], cwd=cwd, text=True, capture_output=True, encoding="utf-8", errors="replace")
    return r.returncode == 0, (r.stdout or r.stderr or "").strip()


def save_state():
    if DRY_RUN:
        return
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in state.items() if not k.startswith("_")}, f, indent=2)


def pause(msg="Press Enter to continue (Ctrl+C to stop)..."):
    input(f"  {msg}")


def site_url():
    return f"https://{state['github_user'].lower()}.github.io/{state['repo']}/"


def origin():
    return f"https://{state['github_user'].lower()}.github.io"


def http(url, data=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers={"content-type": "text/plain"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


# ---------------------------------------------------------------------------------------------- steps

def step_tools():
    header(1, "Check tools", """
        The deployment uses these command-line tools. Anything missing is listed with where to get it.
        (Node.js is only needed if you choose to build the web page on this computer in step 3.)""")
    needed = [
        ("git", "Git", "https://git-scm.com/downloads"),
        ("aws", "AWS CLI v2", "https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"),
        ("sam", "AWS SAM CLI", "https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html"),
        ("gh", "GitHub CLI", "https://cli.github.com/"),
    ]
    if state.get("hosting") == "branch":
        needed.append(("npm", "Node.js (includes npm)", "https://nodejs.org/"))
    missing = []
    for cmd, name, url in needed:
        path = tool(cmd)
        say(f"  {'OK ' if path else '-- '} {name:24} {path or 'not found: ' + url}")
        if not path:
            missing.append(name)
    if missing:
        say()
        say(f"  Install {', '.join(missing)}, then open a NEW terminal (so it's on your PATH) and re-run.")
        say("  On Windows, `winget install Amazon.AWSCLI Amazon.SAM-CLI GitHub.cli` installs the AWS and GitHub tools.")
        if not DRY_RUN:
            raise SystemExit(1)
    ok, _ = quiet(["git", "config", "user.email"])
    if not ok:
        say("  Git doesn't know who you are yet (needed to make a commit). Run:")
        say('    git config --global user.name "Your Name"')
        say('    git config --global user.email "you@example.com"')
        if not DRY_RUN:
            raise SystemExit(1)


def step_aws_login():
    header(2, "Check AWS sign-in", """
        The AWS tools need credentials for your AWS account. If you haven't set them up, the simplest way is
        `aws configure` with an access key from the AWS console (IAM > Users > Security credentials), or
        `aws configure sso` if your account uses IAM Identity Center.""")
    ok, out = quiet(["aws", "sts", "get-caller-identity", "--output", "json"])
    if ok:
        who = json.loads(out)
        say(f"  Signed in to AWS account {who['Account']} as {who['Arn'].split('/')[-1]}.")
        return
    say("  Not signed in to AWS.")
    if DRY_RUN:
        say("  (dry run: continuing as if signed in)")
        return
    if yes("Run `aws configure` now?"):
        run(["aws", "configure"])
        ok, out = quiet(["aws", "sts", "get-caller-identity", "--output", "json"])
        if ok:
            say(f"  Signed in to AWS account {json.loads(out)['Account']}.")
            return
    raise SystemExit("  Sign in to AWS, then re-run: python deploy.py --from 2")


def step_settings():
    header(3, "Your settings", """
        A few answers decide where things go. Press Enter to accept the value in [brackets].
        Everything except the passwords is remembered in deploy.local.json for next time.""")
    ok, login = quiet(["gh", "api", "user", "--jq", ".login"])
    state["github_user"] = ask("GitHub username", state.get("github_user") or (login if ok else None),
                               lambda v: None if re.fullmatch(r"[A-Za-z0-9-]+", v or "") else "Letters, digits and dashes only.")
    state["repo"] = ask("GitHub repository name", state.get("repo") or "family-gift-exchange",
                        lambda v: None if re.fullmatch(r"[A-Za-z0-9._-]+", v or "") else "Letters, digits, . _ - only.")
    ok, region = quiet(["aws", "configure", "get", "region"])
    state["region"] = ask("AWS region", state.get("region") or (region if ok and region else "us-east-1"))
    state["stack"] = ask("CloudFormation stack name", state.get("stack") or "family-gift-exchange")
    say()
    say("  How should the emails be sent?")
    say("    1. Gmail (recommended): free, no domain or AWS approval needed. Uses a Gmail account and an app password.")
    say("       Tip: a separate account such as ourfamilysanta@gmail.com keeps it tidy. Up to ~500 emails a day.")
    say("    2. Amazon SES: needs a verified sender and, to email anyone, AWS production access (domain recommended).")
    choice = ask("Choose 1 or 2", "2" if state.get("email_mode") == "ses" else "1",
                 lambda v: None if v in ("1", "2") else "Type 1 or 2.")
    state["email_mode"] = "ses" if choice == "2" else "gmail"
    is_email = lambda v: None if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v or "") else "That doesn't look like an email address."
    if state["email_mode"] == "gmail":
        state["sender"] = ask("Gmail address the gift emails come FROM", state.get("sender"),
                              lambda v: is_email(v) or (None if v.lower().endswith(("@gmail.com", "@googlemail.com")) or
                                                        yes(f"{v} isn't a gmail.com address. Is it a Google Workspace account?", False)
                                                        else "Use a Gmail (or Google Workspace) address."))
    else:
        state["sender"] = ask("Email address the gift emails come FROM (must be yours: it gets verified)",
                              state.get("sender"), is_email)
    state["sender_name"] = ask("Name shown as the sender", state.get("sender_name") or "Family Gift Exchange")
    state["setup_route"] = ask("Secret name for the 'start a new exchange' page (part of its URL)",
                               state.get("setup_route") or "elf-workshop",
                               lambda v: None if re.fullmatch(r"[a-z0-9-]{3,40}", v or "") else "Use 3-40 lowercase letters, digits or dashes.")
    say()
    say("  How should the web page be published to GitHub Pages?")
    say("    1. GitHub Actions workflow (recommended): GitHub builds it; every push to main republishes.")
    say("    2. Build here and push a gh-pages branch: no workflow; needs Node.js here; re-run step 7 to update.")
    choice = ask("Choose 1 or 2", "2" if state.get("hosting") == "branch" else "1",
                 lambda v: None if v in ("1", "2") else "Type 1 or 2.")
    state["hosting"] = "branch" if choice == "2" else "workflow"
    if state["hosting"] == "branch" and not tool("npm"):
        say("  Note: Node.js (npm) isn't installed here. Install it from https://nodejs.org/ before step 7.")

    say()
    saved = saved_secrets()
    if saved.get("InitPassword") and \
            not yes("Change the setup password? (No keeps the one already in backend/samconfig.toml)", False):
        state["_keep_password"] = True
    else:
        say("  The setup password lets someone create a new exchange (and nothing else). At least 8 characters,")
        say("  no spaces or quotes. It's stored only in backend/samconfig.toml, which is never committed.")
        while True:
            pw = getpass.getpass("  Setup password: ")
            if len(pw) < 8 or re.search(r"[\s\"'\\]", pw):
                say("  ! At least 8 characters, with no spaces, quotes or backslashes.")
                continue
            if getpass.getpass("  Same again: ") != pw:
                say("  ! They didn't match.")
                continue
            state["_password"] = pw
            break
    if state["email_mode"] == "gmail":
        say()
        if saved.get("SmtpPassword") and \
                not yes("Change the Gmail app password? (No keeps the one already in backend/samconfig.toml)", False):
            state["_smtp_password"] = saved["SmtpPassword"]
        else:
            say(f"  Gmail needs an APP PASSWORD for {state['sender']} (your normal password won't work):")
            say("    1. Sign in to that Google account and turn on 2-Step Verification (myaccount.google.com/security).")
            say("    2. Open https://myaccount.google.com/apppasswords, name it 'Gift exchange', and click Create.")
            say("    3. Paste the 16 letters it shows below (spaces don't matter). It's stored only in backend/samconfig.toml.")
            while True:
                app_pw = getpass.getpass("  Gmail app password: ").replace(" ", "")
                if re.fullmatch(r"[A-Za-z]{16}", app_pw):
                    state["_smtp_password"] = app_pw
                    break
                say("  ! An app password is 16 letters (Google shows it as four groups of four).")
    save_state()
    say()
    say(f"  Your site will be:   {site_url()}")
    say(f"  Start new exchanges: {site_url()}#/{state['setup_route']}")


def saved_secrets():
    """Passwords already in backend/samconfig.toml (written by an earlier run), by parameter name."""
    if not os.path.exists(SAMCONFIG):
        return {}
    text = open(SAMCONFIG, encoding="utf-8").read()
    return {k: v for k, v in re.findall(r'"(InitPassword|SmtpPassword)=([^"]*)"', text) if v}


def step_email():
    if state.get("email_mode", "gmail") == "ses":
        return step_ses()
    header(4, "Email (Gmail)", f"""
        Checks that the app password signs in to {state['sender']}.""")
    app_pw = state.get("_smtp_password") or saved_secrets().get("SmtpPassword")
    if not app_pw:
        raise SystemExit("  No Gmail app password yet: run step 3 first (python deploy.py --from 3).")
    while True:
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20, context=ssl.create_default_context()) as smtp:
                smtp.login(state["sender"], app_pw)
                say(f"  OK  Signed in to Gmail as {state['sender']}.")
            return
        except smtplib.SMTPAuthenticationError:
            say("  !! Gmail refused the sign-in. Check that 2-Step Verification is on, the address is right,")
            say("     and that you pasted the APP password (not your normal password).")
        except (OSError, smtplib.SMTPException) as err:
            say(f"  !! Couldn't reach Gmail's mail server from this computer: {err}")
            say("     Many home networks, routers and antivirus programs block outgoing mail ports. That's fine:")
            say("     the real emails are sent from AWS, not from here. `python deploy.py --test-email` checks it from AWS instead.")
            if DRY_RUN or yes("Skip this check and continue?"):
                state["_gmail_unchecked"] = True
                return
            raise SystemExit("  Re-run when ready: python deploy.py --from 4")
        if DRY_RUN or not yes("Enter a different app password and try again?"):
            raise SystemExit("  Fix the Gmail settings, then re-run: python deploy.py --from 3")
        app_pw = getpass.getpass("  Gmail app password: ").replace(" ", "")
        state["_smtp_password"] = app_pw


def step_ses():
    header(4, "Email (Amazon SES)", f"""
        AWS only sends email from addresses you've proven you own. This checks {state['sender']} and,
        if needed, asks AWS to send it a verification email.""")
    region = ["--region", state["region"]]
    ok, out = quiet(["aws", "sesv2", "get-email-identity", "--email-identity", state["sender"], *region, "--output", "json"])
    verified = ok and json.loads(out).get("VerifiedForSendingStatus")
    if not verified:
        if not ok:
            run(["aws", "sesv2", "create-email-identity", "--email-identity", state["sender"], *region], capture=True)
        say(f"  AWS has emailed a verification link to {state['sender']}. Open it and click the link.")
        while not DRY_RUN:
            pause("When you've clicked the link, press Enter...")
            ok, out = quiet(["aws", "sesv2", "get-email-identity", "--email-identity", state["sender"], *region, "--output", "json"])
            if ok and json.loads(out).get("VerifiedForSendingStatus"):
                break
            say("  Not verified yet (it can take a minute). Check your spam folder too.")
    say(f"  {state['sender']} is verified for sending.")

    ok, out = quiet(["aws", "sesv2", "get-account", *region, "--output", "json"])
    if ok and not json.loads(out).get("ProductionAccessEnabled"):
        say()
        say("  ! Your SES account is in the SANDBOX: it can only send TO verified addresses. Either:")
        say("      - verify each family member's address (SES console > Identities > Create identity), or")
        say("      - request production access (SES console > Account dashboard > Request production access;")
        say("        describe it as 'family gift exchange invitations, ~20 recipients'). Usually approved in a day.")
        say("    Everything else works meanwhile; emails to unverified addresses just won't arrive.")
        pause()


def write_samconfig():
    saved = saved_secrets()
    if state.get("_keep_password"):
        state["_password"] = saved["InitPassword"]
    pw = state["_password"]
    mode = state.get("email_mode", "gmail")
    smtp_pw = state.get("_smtp_password") or saved.get("SmtpPassword", "")
    if mode == "gmail" and not smtp_pw:
        raise SystemExit("  No Gmail app password yet: run step 3 first (python deploy.py --from 3).")
    extra = f'  "SmtpPassword={smtp_pw}",\n' if mode == "gmail" else ""
    name = re.sub(r"[\"'\\]", "", state.get("sender_name") or "")
    if name and name != "Family Gift Exchange":  # the template's default; quoted because SAM splits on spaces
        extra += f'  "SenderName=\\"{name}\\"",\n'
    text = f"""# Written by deploy.py. Git-ignored: it contains your passwords.
version = 0.1

[default.deploy.parameters]
stack_name = "{state['stack']}"
region = "{state['region']}"
resolve_s3 = true
capabilities = "CAPABILITY_IAM"
confirm_changeset = false
parameter_overrides = [
  "InitPassword={pw}",
  "SenderEmail={state['sender']}",
{extra}  "AppBaseUrl={site_url()}",
  "AllowedOrigin={origin()}",
  "EmailMode={mode}",
]
"""
    say(f"  Writing {os.path.relpath(SAMCONFIG, ROOT)} (git-ignored)")
    if not DRY_RUN:
        with open(SAMCONFIG, "w", encoding="utf-8") as f:
            f.write(text)


def step_backend():
    header(5, "Deploy the backend to AWS", """
        Creates (or updates) the DynamoDB table, the Lambda function and its public URL, and the weekly and
        nightly schedules. The first time takes a few minutes; later runs only change what changed.""")
    if "_password" not in state and not state.get("_keep_password"):
        if os.path.exists(SAMCONFIG):
            state["_keep_password"] = True
        else:
            raise SystemExit("  No setup password yet: run step 3 first (python deploy.py --from 3).")
    write_samconfig()
    if not yes("Build and deploy the backend now?"):
        return
    run(["sam", "build"], cwd=BACKEND)
    run(["sam", "deploy", "--no-fail-on-empty-changeset"], cwd=BACKEND)
    api = run(["aws", "cloudformation", "describe-stacks", "--stack-name", state["stack"], "--region", state["region"],
               "--query", "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue", "--output", "text"], capture=True)
    if api:
        state["api_url"] = api.rstrip("/")
        save_state()
        say(f"  API URL: {state['api_url']}")


def step_github():
    header(6, "GitHub repository", f"""
        Commits the project, creates github.com/{state['github_user']}/{state['repo']} (public: free GitHub Pages
        needs a public repository; nothing secret is committed), tells it the API URL, and turns on Pages.
        The order matters: the API_URL variable is set BEFORE the first push, so the first build succeeds.""")
    ok, _ = quiet(["gh", "auth", "status"])
    if not ok:
        say("  The GitHub CLI isn't signed in.")
        run(["gh", "auth", "login"])
    full = f"{state['github_user']}/{state['repo']}"

    # Never commit secrets.
    for path in ("backend/samconfig.toml", "deploy.local.json"):
        ok, _ = quiet(["git", "check-ignore", "-q", path])
        if not ok and not DRY_RUN:
            raise SystemExit(f"  Safety stop: {path} is not git-ignored. Add it to .gitignore and re-run.")

    has_commits, _ = quiet(["git", "rev-parse", "--verify", "HEAD"])
    ok, status = quiet(["git", "status", "--porcelain"])
    if status or not has_commits:
        say("  Committing the project:")
        run(["git", "add", "-A"])
        run(["git", "commit", "-m", "Family gift exchange"])
    branch = quiet(["git", "branch", "--show-current"])[1]
    if branch != "main":
        run(["git", "branch", "-M", "main"])

    exists, _ = quiet(["gh", "repo", "view", full])
    has_origin, _ = quiet(["git", "remote", "get-url", "origin"])
    if not exists:
        run(["gh", "repo", "create", full, "--public", "--description", "Family Christmas gift exchange",
             *([] if has_origin else ["--source", ".", "--remote", "origin"])])
    elif not has_origin:
        run(["git", "remote", "add", "origin", f"https://github.com/{full}.git"])

    if state.get("api_url"):
        run(["gh", "variable", "set", "API_URL", "--repo", full, "--body", state["api_url"]])
    else:
        say("  ! No API URL yet (step 5 not done): the page won't be able to reach the backend until it is.")
    run(["gh", "variable", "set", "SETUP_ROUTE", "--repo", full, "--body", state["setup_route"]])

    if state["hosting"] == "workflow":  # (branch hosting is switched on in step 7, once gh-pages exists)
        set_pages(full, ["-f", "build_type=workflow"])
        say("  GitHub Pages: source set to GitHub Actions.")
    run(["git", "push", "-u", "origin", "main"])


def step_publish():
    full = f"{state['github_user']}/{state['repo']}"
    if state["hosting"] == "workflow":
        header(7, "Publish the web page (GitHub Actions)", """
            Pushing to main started the "Deploy UI to GitHub Pages" workflow. This waits for it to finish.
            From now on, every push that changes frontend/ republishes the page automatically.""")
        run_id = ""
        for _ in range(12):
            if DRY_RUN:
                break
            run_id = run(["gh", "run", "list", "--repo", full, "--workflow", "pages.yml", "--limit", "1",
                          "--json", "databaseId", "--jq", ".[0].databaseId"], capture=True, show=False)
            if run_id:
                break
            time.sleep(5)
        if not run_id and not DRY_RUN:
            say("  No workflow run found; starting one.")
            run(["gh", "workflow", "run", "pages.yml", "--repo", full])
            time.sleep(8)
            run_id = run(["gh", "run", "list", "--repo", full, "--workflow", "pages.yml", "--limit", "1",
                          "--json", "databaseId", "--jq", ".[0].databaseId"], capture=True, show=False)
        run(["gh", "run", "watch", run_id or "<run id>", "--repo", full, "--exit-status"])
    else:
        header(7, "Publish the web page (gh-pages branch)", """
            Builds the page here with your API URL baked in, and pushes the result to the gh-pages branch.
            Re-run this step (python deploy.py --from 7) whenever the web page changes.""")
        if not state.get("api_url"):
            raise SystemExit("  No API URL yet: deploy the backend first (python deploy.py --from 5).")
        env = {"VITE_API_URL": state["api_url"], "VITE_SETUP_ROUTE": state["setup_route"]}
        run(["npm", "ci"], cwd=FRONTEND)
        run(["npm", "run", "build"], cwd=FRONTEND, env=env)
        run(["npx", "--yes", "gh-pages", "-d", "dist", "-m", "Publish site"], cwd=FRONTEND)
        set_pages(full, ["-f", "build_type=legacy", "-f", "source[branch]=gh-pages", "-f", "source[path]=/"])
        say("  GitHub Pages: publishing from the gh-pages branch.")


def set_pages(full, fields):
    """Turns GitHub Pages on with these settings, or updates them if it's already on. GitHub can switch Pages
    on by itself moments after a gh-pages branch is pushed, so "already enabled" (HTTP 409) just means update."""
    say(f"  $ gh api repos/{full}/pages {' '.join(fields)}")
    if DRY_RUN:
        return
    ok, out = quiet(["gh", "api", "-X", "POST", f"repos/{full}/pages", *fields])
    if ok:
        return
    if "409" not in out and "already" not in out.lower():
        say(out)
        raise SystemExit(f"\n  Couldn't turn on GitHub Pages. Fix the problem above, then re-run: python deploy.py --from {state.get('_step', 1)}")
    for attempt in range(3):
        ok, out = quiet(["gh", "api", "-X", "PUT", f"repos/{full}/pages", *fields])
        if ok:
            return
        time.sleep(5)
    say(out)
    raise SystemExit(f"\n  Couldn't update the GitHub Pages settings. Fix the problem above, then re-run: python deploy.py --from {state.get('_step', 1)}")


def step_check():
    header(8, "Smoke test", """
        Checks that the backend answers and the site is up (GitHub Pages can take a minute or two to appear).""")
    if DRY_RUN:
        say("  (dry run: skipped)")
        return
    if state.get("api_url"):
        code, body = http(state["api_url"] + "/", json.dumps({"op": "load", "k": "not-a-real-key"}).encode())
        good = code == 401 and "not valid" in body
        say(f"  {'OK ' if good else '!! '} API {state['api_url']} -> HTTP {code}" + ("" if good else f": {body[:120]}"))
        if code == 403:
            say("      A 403 usually means the Lambda function URL isn't public: check the stack's resource policy.")
    for attempt in range(12):
        code, _ = http(site_url())
        if code == 200:
            break
        time.sleep(10)
    say(f"  {'OK ' if code == 200 else '!! '} Site {site_url()} -> HTTP {code}")
    say()
    say("  All done! Next:")
    say(f"    1. Open {site_url()}#/{state['setup_route']}")
    say("    2. Enter your setup password to create the exchange, and bookmark the organizer link it gives you.")
    say("    3. Add people (or use Import list), then send the invitations.")
    say("  To check email works, run `python deploy.py --test-email` (it emails the sender address from AWS).")
    say("  Re-run `python deploy.py --from 5` after backend changes; frontend changes publish on push"
        + (" (or re-run step 7)." if state["hosting"] == "branch" else "."))


def test_email_from_aws():
    """Invokes the deployed function directly (needs your AWS credentials) to email the sender address."""
    fn = run(["aws", "cloudformation", "describe-stack-resource", "--stack-name", state["stack"], "--region", state["region"],
              "--logical-resource-id", "GiftFunction", "--query", "StackResourceDetail.PhysicalResourceId",
              "--output", "text"], capture=True, show=False)
    if DRY_RUN:
        return
    out_file = os.path.join(tempfile.gettempdir(), "gift-exchange-test-email.json")
    run(["aws", "lambda", "invoke", "--function-name", fn, "--region", state["region"], "--cli-binary-format",
         "raw-in-base64-out", "--payload", '{"op": "testEmail"}', out_file], capture=True, show=False)
    try:
        with open(out_file, encoding="utf-8") as f:
            result = json.load(f)
    finally:
        if os.path.exists(out_file):
            os.remove(out_file)
    if result.get("sent"):
        say(f"  OK  AWS sent a test email to {result['sent']}. Check that inbox (and its spam folder).")
    else:
        say(f"  !!  The test email failed: {result.get('error') or result}")
        if "Authentication" in str(result):
            say("      Gmail refused the app password: create a new one, then re-run: python deploy.py --from 3")


STEPS = [step_tools, step_aws_login, step_settings, step_email, step_backend, step_github, step_publish, step_check]


def main():
    global DRY_RUN
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the commands instead of running them")
    parser.add_argument("--from", dest="start", type=int, default=1, metavar="STEP", help="start at this step (1-8)")
    parser.add_argument("--test-email", action="store_true",
                        help="just send a test email from the deployed backend to the sender address, then stop")
    args = parser.parse_args()
    DRY_RUN = args.dry_run
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            state.update(json.load(f))
    say("Family Gift Exchange: deployment walkthrough" + ("   [DRY RUN: nothing will be changed]" if DRY_RUN else ""))
    if args.test_email:
        if not state.get("stack") or not state.get("sender"):
            raise SystemExit("  Nothing deployed yet: run python deploy.py first.")
        say(f"  Sending a test email from AWS to {state['sender']}...")
        test_email_from_aws()
        return
    if args.start > 3 and not state.get("github_user"):
        say("  (No saved settings yet, so starting with step 3: your settings.)")
        args.start = 3
    try:
        for n, step in enumerate(STEPS, 1):
            if n < args.start:
                continue
            state["_step"] = n
            step()
    except KeyboardInterrupt:
        say(f"\n  Stopped. Re-run with: python deploy.py --from {state.get('_step', 1)}")
        sys.exit(130)


if __name__ == "__main__":
    main()
