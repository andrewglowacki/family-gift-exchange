"""Email templates and senders: Gmail (or any SMTP server), SES, or an in-memory log for tests and local dev."""

import html
import logging
import os

log = logging.getLogger(__name__)

RED, GREEN, GOLD, CREAM = "#b3001b", "#1f6f3f", "#d4a017", "#fffaf0"


class LogMailer:
    """Records messages instead of sending them."""

    def __init__(self):
        self.sent = []

    def send(self, to, subject, html_body, text_body, cc=None):
        msg = {"to": list(to), "cc": list(cc or []), "subject": subject, "html": html_body, "text": text_body}
        self.sent.append(msg)
        log.info("EMAIL to=%s cc=%s subject=%s\n%s", msg["to"], msg["cc"], subject, text_body)


class SesMailer:
    def __init__(self, sender=None):
        import boto3

        self.client = boto3.client("sesv2")
        self.sender = sender or os.environ["SENDER_EMAIL"]

    def send(self, to, subject, html_body, text_body, cc=None):
        dest = {"ToAddresses": list(to)}
        cc = [c for c in (cc or []) if c.lower() not in {t.lower() for t in to}]
        if cc:
            dest["CcAddresses"] = cc
        self.client.send_email(
            FromEmailAddress=self.sender,
            Destination=dest,
            Content={
                "Simple": {
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": {
                        "Html": {"Data": html_body, "Charset": "UTF-8"},
                        "Text": {"Data": text_body, "Charset": "UTF-8"},
                    },
                }
            },
        )


class SmtpMailer:
    """Sends through an SMTP server over SSL: by default Gmail, signed in with an app password.

    One connection is opened on the first email and reused for the rest of the batch (an invitation run
    sends one email per person); if the server has dropped it in between, it reconnects once.
    """

    def __init__(self, sender=None, password=None, user=None, host=None, port=None, name=None, smtp=None):
        import smtplib

        self.sender = sender or os.environ["SENDER_EMAIL"]
        self.user = user or os.environ.get("SMTP_USER") or self.sender
        # Google shows app passwords as four groups of four letters; the spaces aren't part of it.
        self.password = (password if password is not None else os.environ.get("SMTP_PASSWORD", "")).replace(" ", "")
        self.host = host or os.environ.get("SMTP_HOST") or "smtp.gmail.com"
        self.port = int(port or os.environ.get("SMTP_PORT") or 465)
        self.name = name if name is not None else os.environ.get("SENDER_NAME", "Family Gift Exchange")
        self._smtp_class = smtp or smtplib.SMTP_SSL
        self._disconnected = smtplib.SMTPServerDisconnected
        self._conn = None

    def _connect(self):
        conn = self._smtp_class(self.host, self.port, timeout=20)
        conn.login(self.user, self.password)
        self._conn = conn
        return conn

    def send(self, to, subject, html_body, text_body, cc=None):
        from email.message import EmailMessage
        from email.utils import formataddr, make_msgid

        to = list(to)
        cc = [c for c in (cc or []) if c.lower() not in {t.lower() for t in to}]
        msg = EmailMessage()
        msg["From"] = formataddr((self.name, self.sender)) if self.name else self.sender
        msg["To"] = ", ".join(to)
        if cc:
            msg["Cc"] = ", ".join(cc)
        msg["Subject"] = subject
        msg["Message-ID"] = make_msgid(domain=self.sender.rsplit("@", 1)[-1])
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        if self._conn is None:
            self._connect().send_message(msg)
            return
        try:
            self._conn.send_message(msg)
        except (self._disconnected, ConnectionError):
            # The reused connection went stale (Lambda freezes between invocations): reconnect once.
            self.close()
            self._connect().send_message(msg)

    def close(self):
        if self._conn is not None:
            try:
                self._conn.quit()
            except Exception:  # noqa: BLE001
                pass
            self._conn = None


def make_mailer():
    mode = os.environ.get("EMAIL_MODE", "ses")
    if mode == "log":
        return LogMailer()
    if mode in ("gmail", "smtp"):
        return SmtpMailer()
    return SesMailer()


# ---------------------------------------------------------------- templates

e = html.escape


def _wrap(title, inner):
    return f"""<!DOCTYPE html><html><body style="margin:0;background:{CREAM};font-family:Georgia,serif;color:#222">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#fff;border:3px solid {GREEN};border-radius:12px">
<tr><td style="background:{RED};color:#fff;padding:18px 24px;border-radius:9px 9px 0 0;font-size:24px">&#127876; {e(title)}</td></tr>
<tr><td style="padding:24px;font-size:16px;line-height:1.5">{inner}</td></tr>
<tr><td style="background:{GREEN};color:#fff;padding:10px 24px;font-size:12px;border-radius:0 0 9px 9px">
&#10052; Keep your link private: anyone with it can edit your list. &#10052;</td></tr>
</table></td></tr></table></body></html>"""


def _button(url, label):
    return (
        f'<p style="text-align:center;margin:28px 0"><a href="{e(url)}" style="background:{GREEN};color:#fff;'
        f'padding:14px 26px;border-radius:8px;text-decoration:none;font-weight:bold;border:2px solid {GOLD}">'
        f"{e(label)}</a></p><p style=\"font-size:12px;color:#666;word-break:break-all\">Or paste this link: {e(url)}</p>"
    )


def _message_block(message):
    if not message:
        return "", ""
    h = (
        f'<div style="border-left:4px solid {GOLD};background:{CREAM};padding:12px 16px;margin:16px 0;'
        f'white-space:pre-wrap"><b>A note from the organizers:</b><br>{e(message)}</div>'
    )
    return h, f"\nA note from the organizers:\n{message}\n"


def _details(exchange):
    bits = []
    if exchange.get("budget"):
        bits.append(("Budget", exchange["budget"]))
    if exchange.get("eventDate"):
        bits.append(("Exchange date", exchange["eventDate"]))
    h = "".join(f"<li><b>{e(k)}:</b> {e(v)}</li>" for k, v in bits)
    t = "".join(f"{k}: {v}\n" for k, v in bits)
    return (f"<ul>{h}</ul>" if h else ""), t


def invite_email(person, exchange, url, message=None):
    paired = exchange.get("mode") == "paired"
    name = exchange["name"]
    msg_h, msg_t = _message_block(message)
    det_h, det_t = _details(exchange)
    if paired:
        steps = [
            "Open your personal link below.",
            "Add your gift ideas so your Secret Santa knows what you'd like.",
            "See who <b>you</b> are buying for, along with their wish list. Keep it a secret!",
            "Browse everyone's wish lists on the main list.",
        ]
    else:
        steps = [
            "Open your personal link below.",
            "Add your gift ideas so everyone knows what you'd like.",
            "Browse everyone's wish lists on the main list.",
        ]
    steps_h = "".join(f"<li>{s}</li>" for s in steps)
    steps_t = "".join(f"  {i + 1}. {s.replace('<b>', '').replace('</b>', '')}\n" for i, s in enumerate(steps))
    inner = (
        f"<p>Ho ho ho, <b>{e(person['name'])}</b>!</p>"
        f"<p>You're part of the <b>{e(name)}</b> gift exchange.</p>{msg_h}{det_h}"
        f"<p><b>How it works:</b></p><ol>{steps_h}</ol>{_button(url, 'Open my gift page')}"
    )
    text = (
        f"Ho ho ho, {person['name']}!\n\nYou're part of the {name} gift exchange.\n{msg_t}\n{det_t}\n"
        f"How it works:\n{steps_t}\nYour personal link (keep it private):\n{url}\n"
    )
    return f"🎄 {name}: your gift exchange link", _wrap(name, inner), text


def admin_email(person, exchange, url, created=False):
    name = exchange["name"]
    lead = (
        "Your new gift exchange is ready. Use this link to add people, set up pairings and send invitations."
        if created
        else "You've been made an organizer of this gift exchange."
    )
    inner = (
        f"<p>Hi <b>{e(person['name'])}</b>,</p><p>{e(lead)}</p>"
        f"<p>This is your <b>organizer</b> link. It is separate from your personal gift page link.</p>"
        f"{_button(url, 'Open the organizer page')}"
    )
    text = f"Hi {person['name']},\n\n{lead}\n\nYour organizer link (keep it private):\n{url}\n"
    return f"🎅 {name}: your organizer link", _wrap(f"{name}: Organizer", inner), text


def _gift_table(gifts):
    """(html, text) of a whole wish list."""
    if gifts:
        td = '<td style="padding:6px;border-bottom:1px solid #eee">'

        def link(g):
            return f'<a href="{e(g["link"])}">link</a>' if g.get("link") else ""

        rows = "".join(
            f"<tr>{td}{i + 1}</td>{td}{e(g.get('text', ''))}</td>{td}{link(g)}</td>"
            f"{td}{e(g.get('notes', ''))}</td></tr>"
            for i, g in enumerate(gifts)
        )
        table = (
            f'<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px">'
            f'<tr style="background:{GREEN};color:#fff"><th style="padding:6px">#</th><th style="padding:6px;text-align:left">Idea</th>'
            f'<th style="padding:6px">Link</th><th style="padding:6px;text-align:left">Notes</th></tr>{rows}</table>'
        )
        text_rows = "".join(
            f"{i + 1}. {g.get('text', '')}"
            + (f"\n   link: {g['link']}" if g.get("link") else "")
            + (f"\n   notes: {g['notes']}" if g.get("notes") else "")
            + "\n"
            for i, g in enumerate(gifts)
        )
    else:
        table, text_rows = "<p><i>The list is now empty.</i></p>", "(list is now empty)\n"
    return table, text_rows


def gifts_updated_email(person, exchange, url=None):
    """Full revised list of `person`. `url` (the recipient's own page) is added for members who follow them."""
    name = exchange["name"]
    table, text_rows = _gift_table(person.get("gifts") or [])
    who = person["name"]
    inner = f"<p><b>{e(who)}</b> updated their gift list. Here is the full revised list:</p>{table}"
    text = f"{who} updated their gift list. Full revised list:\n\n{text_rows}"
    if url:
        inner += (
            f"<p style=\"font-size:13px;color:#666\">You're getting this because you said you're buying for "
            f"{e(person['name'])}. You can change that on your page.</p>{_button(url, 'Open my gift page')}"
        )
        text += f"\nYou're getting this because you said you're buying for {person['name']}.\nYour page: {url}\n"
    return f"🎁 {name}: {person['name']} updated their list", _wrap(f"{name}: list update", inner), text


def changes_digest_email(exchange, changed, admin_url):
    """Daily summary for an organizer: the full current list of everyone whose list changed since the last one."""
    name = exchange["name"]
    names = ", ".join(p["name"] for p in changed[:4]) + (f" and {len(changed) - 4} more" if len(changed) > 4 else "")
    inner = (f"<p>{len(changed)} {'person' if len(changed) == 1 else 'people'} changed their wish list since the "
             f"last summary. Here is each full, current list (a handy backup, too):</p>")
    text = f"{len(changed)} {'person' if len(changed) == 1 else 'people'} changed their wish list since the last summary.\n"
    for p in changed:
        table, text_rows = _gift_table(p.get("gifts") or [])
        inner += f'<h3 style="color:{RED};margin:18px 0 6px">🎁 {e(p["name"])}</h3>{table}'
        text += f"\n=== {p['name']} ===\n{text_rows}"
    inner += (f'<p style="font-size:13px;color:#666">You get this daily summary because you turned on list-change '
              f"emails. You can turn them off on the organizer page.</p>{_button(admin_url, 'Open the organizer page')}")
    text += f"\nYou get this daily summary because you turned on list-change emails.\nOrganizer page: {admin_url}\n"
    return f"🎁 {name}: wish-list changes ({names})", _wrap(f"{name}: daily list changes", inner), text


# ---------------------------------------------------------------- reminders

QUIPS = [
    "Santa's elves have been refreshing your list so often they've worn out the F5 key.",
    "Rudolph's nose is dimming with every empty slot on your wish list. Think of Rudolph.",
    "If you don't add ideas, someone will get you a fruitcake. Nobody wants the fruitcake.",
    "The North Pole Department of Lists reports your wish list is 'suspiciously short'.",
    "Mrs. Claus says a list with fewer than three ideas is just a suggestion box.",
    "An elf tried to guess what you want and came back with a single mitten. Help the elf.",
    "Without your ideas, your Secret Santa is one panic-buy away from novelty socks. Again.",
    "Frosty asked us to remind you before he melts from the suspense.",
    "The reindeer refuse to take off until your list has at least three ideas. Their sleigh, their rules.",
    "Your gift-giver is currently standing in a shop holding a scented candle, crying softly.",
    "Every time a wish list stays empty, a gingerbread man loses a button.",
    "Santa's sleigh runs on Christmas spirit and well-organised wish lists. Fuel up!",
    "The Grinch has fewer than three ideas on his list. Don't be like the Grinch.",
    "Breaking: elves report wish list shortage. Experts urge you to add 'literally anything'.",
    "Dasher, Dancer, Prancer and Vixen have all filled in their lists. Comet is judging you.",
    "A partridge in a pear tree is a perfectly valid idea. So is a nice pair of slippers.",
    "Your list is looking a little like a Silent Night. Make some noise!",
    "Even the Little Drummer Boy had a plan. Pa-rum-pum-pum-please add some ideas.",
    "The elf on the shelf has seen your list. The elf on the shelf is disappointed.",
    "Nothing says 'I trust you' like a two-item wish list. Nothing says 'I love you' like five.",
    "Santa checked your list twice. Both times it was too short.",
    "Jingle bells, jingle bells, jingle all the way... to your wish list, please.",
]


def christmas_eve_countdown(today):
    """'18 days until Christmas Eve', or None once it has passed. today: a datetime.date."""
    days = (today.replace(month=12, day=24) - today).days
    if days < 0:
        return None
    if days == 0:
        return "It's Christmas Eve!"
    if days == 1:
        return "Christmas Eve is tomorrow!"
    return f"{days} days until Christmas Eve"


def reminder_email(person, exchange, url, quip, min_ideas, today=None):
    name = exchange["name"]
    countdown = christmas_eve_countdown(today) if today else None
    have = len(person.get("gifts") or [])
    need = min_ideas - have
    status = (
        "Your wish list is still empty!" if have == 0
        else f"You have {have} idea{'s' if have != 1 else ''} so far: just {need} more to go!"
    )
    inner = (
        f"<p>Hi <b>{e(person['name'])}</b>,</p>"
        + (f'<p style="font-size:20px;font-weight:bold;color:{RED};margin:12px 0">&#127876; {e(countdown)}</p>'
           if countdown else "")
        + f'<div style="border-left:4px solid {GOLD};background:{CREAM};padding:12px 16px;margin:16px 0;'
        f'font-style:italic">&#127877; {e(quip)}</div>'
        f"<p><b>{e(status)}</b> Adding at least {min_ideas} ideas helps whoever's buying for you.</p>"
        f"{_button(url, 'Add my gift ideas')}"
    )
    text = (
        f"Hi {person['name']},\n\n" + (f"{countdown}\n\n" if countdown else "") + f"{quip}\n\n{status} Adding at least {min_ideas} ideas helps whoever's "
        f"buying for you.\n\nYour page: {url}\n"
    )
    tag = f" ({countdown.rstrip('!')})" if countdown else ""
    return f"🦌 {name}: your wish list needs you!{tag}", _wrap(name, inner), text


# ---------------------------------------------------------------- nightly checks


def claims_conflict_email(exchange, conflicts, people_by_id, admin_url, show_names=True, viewer_id=None):
    """conflicts: {receiverId: [giverId, ...]}: people claimed by more than one member.
    show_names=False leaves out who was claimed (only the clashing buyers are named). The organizer reading it
    never sees their own name as the claimed person, whatever the setting, so their presents stay a surprise."""
    name = exchange["name"]

    def who(pid):
        return people_by_id[pid]["name"] if pid in people_by_id else "someone who left"

    def joined(names):
        return ", ".join(names[:-1]) + " and " + names[-1]

    def same(names):
        return f"{joined(names)} are {'both' if len(names) == 2 else 'all'} buying for"

    rows = []
    for r, gs in conflicts.items():
        givers = sorted(who(g) for g in gs)
        hidden = not show_names or r == viewer_id
        rows.append((hidden, "" if hidden else who(r), givers))
    rows.sort(key=lambda x: (x[0], x[1].lower(), x[2]))
    items_h = "".join(
        f"<li style=\"margin:6px 0\">{e(same(gs))} <b>the same person</b></li>" if hidden
        else f"<li style=\"margin:6px 0\"><b>{e(r)}</b> is claimed by {e(joined(gs))}</li>"
        for hidden, r, gs in rows
    )
    items_t = "".join(
        f"  - {same(gs)} the same person\n" if hidden
        else f"  - {r} is claimed by {joined(gs)}\n"
        for hidden, r, gs in rows
    )
    url = f"{admin_url}?tab=pairs"
    inner = (
        "<p>Uh-oh: some people in this exchange have said they're buying for the <b>same person</b>.</p>"
        f"<ul>{items_h}</ul>"
        "<p>Members can't see each other's choices, so they won't know. You might want to have a quiet word "
        "with them, so nobody ends up with two presents and somebody else with none.</p>"
        f"{_button(url, 'See who is buying for whom')}"
        '<p style="font-size:12px;color:#666">This is a nightly check. You\'ll get another email only if this changes.</p>'
    )
    text = (
        f"Uh-oh: some people in {name} have said they're buying for the same person:\n\n{items_t}\n"
        "Members can't see each other's choices, so they won't know.\n\n"
        f"See who is buying for whom: {url}\n\n"
        "This is a nightly check. You'll get another email only if this changes.\n"
    )
    return f"🎅 {name}: two people are buying for the same person", _wrap(f"{name}: double claims", inner), text
