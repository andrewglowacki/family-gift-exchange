# 🎄 Family Gift Exchange

Organize a family Christmas gift exchange: wish lists, Secret Santa name drawing that never pairs people
from the same family, festive emails with private links, and weekly nudges for anyone whose list is
looking thin. There are no logins and no passwords for members: everyone gets a personal link.

```
 GitHub Pages (Vue 3 + Vite + Bootstrap)  ──POST──►  Lambda Function URL (Python 3.12, 128 MB, arm64)
                                                        ├── DynamoDB (one table, provisioned 5/5)
 EventBridge Scheduler (weekly, nightly) ──────────────►├── Gmail (or SES) for email
```

## Who sees what

| Who | Link | Sees / can do |
|---|---|---|
| **Member** | `#/p/<key>` (emailed) | Their own page only: edit their wish list, see everyone's lists (never who has whom), and who they're buying for (see below). |
| **Organizer** | `#/admin/<key>` (emailed) | Add, import, edit and remove people (name, family, email); mark organizers; pin "always gives to" pairs; draw, re-draw and view names; send invitations with an optional message; re-send any link or replace it (the old one stops working); weekly reminders; an email copy of any list when it changes. |
| **Whoever starts exchanges** | `#/elf-workshop` (hidden) | Creates a new, empty exchange with the setup password and becomes its first organizer. Nothing else. |

The site root (`#/`) only tells visitors to open the link from their email. The setup page isn't linked
from anywhere. Change its route with the `SETUP_ROUTE` repository variable if you like.

### Buying for
* **Draw names (Secret Santa)**: after invitations go out, each member sees the one person they drew
  and that person's list. Nobody draws themselves or their own family; organizer pins override this.
* **Wish lists only** (no drawing): there's no "Who I'm buying for" section unless the member chooses
  someone. On *Everyone's lists* they can check "I'm buying for …" on **one** person's card (checking
  someone else switches). That person then appears under "Who I'm buying for", and whenever they change
  their list the member gets the full revised list by email **the next morning at 7**. Organizers see
  everyone's picks on the **Who's buying for whom** tab, and the same 7 am run emails the organizers if
  two or more people have picked the same person (only when that's new or has changed, so it isn't
  repeated every day). Each organizer can turn these alerts off, separately from the list-change summary, and
  can choose not to be told *who* was picked ("Dan and Eve are both buying for the same person"). An organizer
  is never shown their own name as the one picked.

### Emails
* **Invitations** go to each member with organizers CC'd, and include the organizers' optional message.
* **Organizer links** are emailed separately when someone is made an organizer.
* **Daily list-change summaries** (optional, per organizer): one email at 7 am with the full current
  list of everyone who changed theirs since the previous summary, which doubles as a backup. Nothing
  is sent on days without changes, and saving a list never emails anyone straight away.
* **Weekly reminders** (optional, per exchange) go to members with fewer than 3 ideas, each with a
  random Christmas joke ("Rudolph's nose is dimming with every empty slot on your wish list…").
  They run on Saturdays at 11 am and count down the days to Christmas Eve. Organizers can also *Send reminders now*.
* **Emails stop after Christmas Eve.** From December 25 an exchange sends nothing at all (no summaries, reminders,
  alerts, invitations or links); links keep working and organizers can still copy them. An exchange's Christmas is
  the first December 24 on or after the day it was created, so next year's new exchange emails as normal.
* Scheduled emails use the `ScheduleTimezone` setting (default `America/New_York`; `deploy.py` asks).

### Importing people
**People → Import list** takes one person per line, a name followed by an email:
```
Jane Smith jane@example.com
John Smith, john@example.com
Grandma Rose <rose@example.com>
```
Two columns pasted from a spreadsheet also work. You can set a family for the whole batch, so importing
one family at a time sets families too. People already on the list (same name and email) are skipped.

## Built for the AWS free tier

| Choice | Why |
|---|---|
| **Lambda Function URL**, no API Gateway | Function URLs cost nothing extra. API Gateway's free tier ends after 12 months. |
| **One endpoint**: `POST /` with `{k, op, ...}` sent as `text/plain` | A CORS "simple request" means no preflight, so one user action is one request and one invocation. |
| **One call per page load** | The member page (own list, everyone's lists, who they're buying for) and the organizer page each load with a single `load`. |
| **Changes return only what changed** | For example, saving a list returns the saved list, and editing a person returns that person. Links are built in the browser from keys. |
| **gzip** for responses over 1 KB | Wish-list JSON compresses 5–10×. |
| **DynamoDB provisioned 5 RCU / 5 WCU** | On-demand isn't covered by the always-free tier. Provisioned capacity up to 25/25 is free forever. |
| **Reminder index item** | The weekly job reads one item to find exchanges with reminders on, so it never scans the table. |
| **128 MB arm64 Lambda, 14-day log retention** | Cheapest compute, and logs don't pile up. |
| **EventBridge Scheduler** | 14 million free invocations a month; this uses about 35 (weekly reminders + nightly checks). |

Email goes through **Gmail** by default: free (up to about 500 a day), with no domain or AWS approval
needed. Amazon SES is still available (`EmailMode=ses`) at about $0.10 per 1,000 emails, but new SES
accounts can only email verified addresses until AWS grants production access.

### API
| key | op | args → result |
|---|---|---|
| none | `init` | `password, exchangeName, name, email, family, participating` → `adminKey` |
| member | `load` | → `ex, me, people, giveTo` |
| | `gifts` | `gifts[]` → `gifts, giftsUpdatedAt` |
| | `buyingFor` | `ids: [id]` or `[]` → `buyingFor` (wish-lists-only mode, one person) |
| organizer | `load` | → `ex, meId, people` |
| | `settings` | `name? mode? message? budget? eventDate? reminders?` → `ex` |
| | `people` | `people[]` (no `id` = add, with `id` = edit; used for import too) → changed `people`, `warnings` |
| | `remove` | `id` |
| | `link` | `id, kind: member/admin, action: send/new, send?` → `person` |
| | `draw` / `undraw` | → `pairings, pairingsDrawnAt` |
| | `launch` | `message` → `ex, invited, failed` |
| | `remind` | → `reminded` |

## Run it locally (no AWS needed)
Needs Python 3.10+ (standard library only). Node.js 20+ is only needed to build or develop the UI.

**All-in-one server**: UI and API on one port, listening on all interfaces, so phones and other computers
on your network can use it. On Windows, run it with Windows Python (not inside WSL) so it binds to the
real network adapter:
```bash
cd frontend && npm install && npm run build:local   # once, and after UI changes (can be done in WSL)
py backend\dev_server.py --demo --ui                 # Windows; use python3 elsewhere
```
It prints links for this machine and for other devices (your LAN address, port 8000). `--demo` loads
sample families, and the setup password is `letmein`. The first time, Windows Firewall asks whether
Python may accept connections: allow it on **Private** networks.

**UI development with hot reload:**
```bash
python3 backend/dev_server.py                     # API on :8787
cd frontend && npm run dev                        # http://localhost:8000 (proxies /api to :8787)
python3 -m unittest discover -s backend/tests -v  # backend tests
```
Data lives in memory only, and emails are printed to the console instead of being sent.

## Deploy

**The easy way:** run the walkthrough script from the project folder and follow the prompts:
```bash
python deploy.py            # Windows; `python3 deploy.py` elsewhere. Add --dry-run to preview every command.
```
It checks your tools and AWS sign-in, tests your Gmail app password (or verifies an SES sender), deploys the backend, creates the GitHub
repository, builds the page and publishes it to the `gh-pages` branch, turns on GitHub Pages and checks it all works.
It asks before each command and is safe to re-run (`--from N` resumes at step N). After the first
deployment, `python deploy.py --backend` redeploys backend changes and `python deploy.py --gui` republishes the web page. The manual steps it automates:

### 1. Email (Gmail)
1. Pick the Gmail account the emails come from. A separate one, like `ourfamilysanta@gmail.com`, keeps it tidy.
2. Turn on **2-Step Verification** for it (myaccount.google.com/security).
3. Create an **app password** at <https://myaccount.google.com/apppasswords>. Its 16 letters go in
   `SmtpPassword` (without the spaces), with `SenderEmail` set to the Gmail address and `EmailMode=gmail`.
   Your normal Google password won't work here.

**Using Amazon SES instead** (`EmailMode=ses`): verify the sender address (or a domain) in the SES console.
New SES accounts are in the **sandbox** and can only send *to* verified addresses, so either verify each
family member's address or request production access. In practice, the console offers that only once
you've verified a domain.

### 2. Backend (AWS SAM)
```bash
cd backend
cp samconfig.example.toml samconfig.toml   # git-ignored: holds your setup password
# edit samconfig.toml: InitPassword, SenderEmail, SmtpPassword, AppBaseUrl, AllowedOrigin, region
sam build && sam deploy
```
Note the `ApiUrl` output (the Function URL). `EmailMode=log` writes emails to CloudWatch Logs instead
of sending them, which is handy for a dry run. The free-tier DynamoDB allowance is 25 RCU / 25 WCU
per account across all tables, so lower `CapacityUnits` if other tables already use some of it.

### 3. Frontend (GitHub Pages, gh-pages branch)
The page is built on your computer and pushed to a `gh-pages` branch, so no GitHub Actions workflow of
yours runs (GitHub's own Pages publishing job handles the branch):
```bash
cd frontend
npm ci
VITE_API_URL=<ApiUrl output> VITE_SETUP_ROUTE=elf-workshop npm run build   # PowerShell: $env:VITE_API_URL="..."; npm run build
npx gh-pages -d dist
```
Then **Settings → Pages → Source: Deploy from a branch → `gh-pages` / root** (only needed once).
The site is `https://<you>.github.io/<repo>/`, which should be the same URL as `AppBaseUrl`.
Repeat the build and `npx gh-pages` steps whenever the web page changes (or run `python deploy.py --gui`).

### 4. Start an exchange
Open `https://<you>.github.io/<repo>/#/elf-workshop`, enter the setup password, and you'll get your organizer link.

## Security notes
* Links carry a random 192-bit key in the URL **fragment** (`#…`), which is never sent to GitHub Pages
  or in Referer headers. The browser sends it to the API in the request body.
* Anyone holding a link has that link's access. Organizers can replace any link at any time.
* The setup password is a Lambda environment variable (from your local `samconfig.toml`). It only
  creates new empty exchanges, and wrong guesses are slowed down. Function URLs have no built-in
  throttling, so choose a long password.
* DynamoDB point-in-time recovery is off to stay free. The table is retained if the stack is deleted,
  and the daily list-change summaries act as a backup.

## Fun stuff
* A **North Pole News** ticker with 30 silly headlines, shuffled on every visit (hover to pause).
* An animated background: snowfall, Santa's sleigh crossing the sky, reindeer galloping and snowmen
  waddling across the snow, the three wise men on camels following the star to a nativity stable
  (Mary, Joseph, baby Jesus in the manger, sheep). It's pure CSS, so it costs no JavaScript per frame.
  The navbar toggle turns it off (remembered per device), and it stays still for anyone with "reduce motion" set.

## Layout
```
backend/
  src/app.py         operations and business rules; Lambda handler (HTTP + weekly schedule)
  src/pairing.py     name drawing (bipartite matching; families, pins, avoids A↔B swaps)
  src/emails.py      festive HTML + text emails, reminder quips; Gmail (SMTP) / SES / log senders
  src/store.py       DynamoDB single-table store (+ in-memory store for tests/dev)
  template.yaml      SAM: table, Lambda + Function URL, weekly schedule, log group
  dev_server.py      local API server
  tests/             stdlib unittest suite
frontend/
  src/main.js        router: #/ · #/elf-workshop · #/p/<key> · #/admin/<key>
  src/lib.js         API client, link builders, import parser, toasts
  src/views/         LandingView, SetupView, ParticipantView, AdminView
  src/components/    FestiveScene, NewsTicker, GiftEditor, GiftItems, EveryoneList, AppModal
```
