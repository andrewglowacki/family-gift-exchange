"""Gift exchange API: one Lambda behind a Lambda Function URL, built to stay inside the AWS free tier.

Single endpoint: POST /  with a JSON body {"k": <access key>, "op": <operation>, ...args}.
The body is sent as text/plain, which makes every call a CORS "simple request": browsers send no
preflight OPTIONS request, so each user action is exactly one round trip and one invocation.
Each page loads with one `load` call. Changes return only what changed, and large responses are gzipped.

A key is either a member key (their gift page) or an organizer key (the organizer page).

  no key     init       {password, exchangeName, name, email, family?, participating} -> {adminKey, emailed}
  member     load       -> {ex, me, people, giveTo}
             gifts      {gifts: [{id?, text, link, notes}]}  -> {gifts, giftsUpdatedAt}
             buyingFor  {ids: [personId] or []}  (no-pairing mode: the ONE person I'm buying for;
                        the next morning's run emails me their list if it changed)
  organizer  load       -> {ex, meId, people}
             settings   {name?, mode?, message?, budget?, eventDate?, reminders?} -> {ex}
             people     {people: [{id?, name, email, family?, ...}]}  add (no id) or edit (id), also bulk import
                        (family is optional and only used to keep relatives apart when drawing names)
             remove     {id}
             link       {id, kind: member|admin, action: send|new, send?: bool}  email a link / replace it
             draw | undraw
             launch     {message}  draw if needed, email every member their link (organizers CC'd)
             remind     email reminders now to members with fewer than MIN_IDEAS ideas

Scheduled (EventBridge) invocations of the same Lambda:
  {"op": "weeklyReminders"}  remind members with fewer than MIN_IDEAS ideas (exchanges with reminders on)
  {"op": "nightlyChecks"}    (07:00 local by default) one email per opted-in organizer with every list that changed
                             since the last run; no-pairing mode: one email per member whose chosen person's list
                             changed, and organizers are told when 2+ members claim the same person
"""

import base64
import gzip
import hmac
import json
import logging
import os
import random
import re
import secrets
import time
import uuid
from datetime import datetime, timezone

from emails import (QUIPS, admin_email, changes_digest_email, claims_conflict_email, gifts_updated_email,
                    invite_email, reminder_email)
from pairing import PairingError, generate_pairings

log = logging.getLogger()
log.setLevel(logging.INFO)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_GIFTS = 50
MAX_PEOPLE = 200
MIN_IDEAS = 3


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_tz():
    """The schedules' timezone (SCHEDULE_TIMEZONE), so dates match the family's calendar."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(os.environ.get("SCHEDULE_TIMEZONE") or "America/New_York")
    except Exception:  # noqa: BLE001  (no tz database: fall back to UTC)
        return timezone.utc


def local_today():
    return datetime.fromisoformat(now()).astimezone(today_tz()).date()


def emails_closed(ex, today=None):
    """True from Dec 25 of the exchange's Christmas on: no more emails of any kind for it. Its Christmas is the
    first Dec 24 on or after the day it was created (local time), so next year's new exchange starts fresh."""
    today = today or local_today()
    created = ex.get("createdAt")
    try:
        start = datetime.fromisoformat(created).astimezone(today_tz()).date() if created else today
    except ValueError:
        start = today
    eve = start.replace(month=12, day=24)
    if start > eve:
        eve = eve.replace(year=eve.year + 1)
    return today > eve


CLOSED_MSG = "Christmas Eve has passed, so this exchange doesn't send emails any more."


def new_token():
    return secrets.token_urlsafe(24)


def _str(body, field, max_len, required=False):
    value = body.get(field)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(400, f"{field} must be text")
    value = value.strip()
    if required and not value:
        raise ApiError(400, f"{field} is required")
    if len(value) > max_len:
        raise ApiError(400, f"{field} is too long (max {max_len} characters)")
    return value


def _bool(body, field, default=False):
    value = body.get(field, default)
    if not isinstance(value, bool):
        raise ApiError(400, f"{field} must be true or false")
    return value


def _email(body):
    value = _str(body, "email", 254, required=True)
    if not EMAIL_RE.match(value):
        raise ApiError(400, f"'{value}' is not a valid email address")
    return value


def _claims_prefs(p):
    """(gets double-claim alerts, sees who was claimed): both on unless the organizer turned them off."""
    return p.get("notifyOnClaims", True) is not False, p.get("claimsShowName", True) is not False


def _participating(p):
    return p.get("participating", True)


class App:
    def __init__(self, store, mailer, base_url, init_password, rng=None):
        self.store = store
        self.mailer = mailer
        self.base_url = (base_url or "").split("#")[0]
        self.init_password = init_password or ""
        self.rng = rng or random.SystemRandom()
        self.member_ops = {"load": self.member_load, "gifts": self.save_gifts, "buyingFor": self.set_buying_for}
        self.admin_ops = {
            "load": self.admin_load, "settings": self.save_settings, "people": self.save_people,
            "remove": self.remove_person, "link": self.link, "draw": self.draw, "undraw": self.undraw,
            "launch": self.launch, "remind": self.remind_now,
        }

    # ------------------------------------------------------------------ plumbing

    def handle(self, raw_body):
        """Returns (status, payload)."""
        try:
            try:
                body = json.loads(raw_body or "{}")
            except json.JSONDecodeError as err:
                raise ApiError(400, "Request body is not valid JSON") from err
            if not isinstance(body, dict):
                raise ApiError(400, "Request body must be a JSON object")
            op = body.get("op")
            if op == "init":
                return 200, self.init_exchange(body)
            ctx = self._auth(body.get("k"))
            ops = self.admin_ops if ctx["role"] == "admin" else self.member_ops
            if op not in ops:
                raise ApiError(400, f"Unknown operation '{op}'")
            return 200, ops[op](ctx, body)
        except ApiError as err:
            return err.status, {"error": err.message}
        except Exception:  # noqa: BLE001
            log.exception("Unhandled error")
            return 500, {"error": "Something went wrong. Please try again."}

    def _auth(self, token):
        rec = self.store.get_key(token) if isinstance(token, str) and token else None
        if not rec:
            raise ApiError(401, "This link is not valid. It may have been replaced with a new one.")
        ex = self.store.get_exchange(rec["exchangeId"])
        me = self.store.get_person(rec["exchangeId"], rec["personId"])
        if not ex or not me:
            raise ApiError(401, "This link is no longer valid.")
        if rec["role"] == "admin" and not me.get("isAdmin"):
            raise ApiError(403, "You are no longer an organizer of this exchange.")
        return {"role": rec["role"], "ex": ex, "me": me}

    def member_url(self, p):
        return f"{self.base_url}#/p/{p['participantKey']}"

    def admin_url(self, p):
        return f"{self.base_url}#/admin/{p['adminKey']}"

    def _issue_key(self, person, kind):
        token = new_token()
        self.store.put_key(
            {"token": token, "exchangeId": person["exchangeId"], "personId": person["id"], "role": kind}
        )
        field = "adminKey" if kind == "admin" else "participantKey"
        if person.get(field):
            self.store.delete_key(person[field])
        person[field] = token

    def _send(self, to, msg, cc=None):
        subject, html_body, text_body = msg
        self.mailer.send(to=[to], subject=subject, html_body=html_body, text_body=text_body, cc=cc)

    @staticmethod
    def _admin_emails(people, exclude=""):
        seen, out = {exclude.lower()}, []
        for p in people:
            addr = p.get("email", "")
            if p.get("isAdmin") and addr and addr.lower() not in seen:
                seen.add(addr.lower())
                out.append(addr)
        return out

    def _send_invite(self, person, ex, people):
        self._send(person["email"], invite_email(person, ex, self.member_url(person), ex.get("message")),
                   cc=self._admin_emails(people, exclude=person["email"]))
        person["invitedAt"] = now()
        self.store.put_person(person)

    def _send_admin_link(self, person, ex, created=False):
        self._send(person["email"], admin_email(person, ex, self.admin_url(person), created=created))

    # ------------------------------------------------------------------ views (only what each page needs)

    @staticmethod
    def public_exchange(ex):
        return {k: ex.get(k) for k in ("name", "mode", "status", "message", "budget", "eventDate")}

    @staticmethod
    def admin_exchange(ex):
        out = {k: ex.get(k) for k in ("name", "mode", "status", "message", "budget", "eventDate", "pairings",
                                      "pairingsDrawnAt", "launchedAt", "reminders")}
        out["emailsClosed"] = emails_closed(ex)
        return out

    @staticmethod
    def public_person(p):
        # No family here: it's only an organizer setting for drawing names, never shown to members.
        return {"id": p["id"], "name": p["name"], "gifts": p.get("gifts") or [],
                "giftsUpdatedAt": p.get("giftsUpdatedAt")}

    @staticmethod
    def admin_person(p):
        out = {k: p.get(k) for k in ("id", "name", "family", "email", "isAdmin", "participating", "notifyOnChanges",
                                     "pinnedTo", "gifts", "giftsUpdatedAt", "invitedAt", "lastRemindedAt")}
        out["notifyOnClaims"], out["claimsShowName"] = _claims_prefs(p)
        out["pk"] = p.get("participantKey")
        out["ak"] = p.get("adminKey") if p.get("isAdmin") else None
        out["buyingFor"] = p.get("buyingFor") or []  # self-chosen, used in wish-lists-only mode
        return out

    @staticmethod
    def pairing_ok(ex, people):
        """True when the stored pairings still match the participants, families and pins."""
        pairs = ex.get("pairings") or {}
        members = {p["id"]: p for p in people if _participating(p)}
        ids = set(members)
        if not pairs or set(pairs) != ids or set(pairs.values()) != ids:
            return False
        for g, r in pairs.items():
            giver, receiver = members[g], members[r]
            if giver.get("pinnedTo"):
                if giver["pinnedTo"] != r:
                    return False
                continue
            fam = (giver.get("family") or "").strip().lower()
            if g == r or (fam and fam == (receiver.get("family") or "").strip().lower()):
                return False
        return True

    # ------------------------------------------------------------------ init

    def init_exchange(self, body):
        password = body.get("password") or ""
        if not self.init_password or not hmac.compare_digest(str(password).encode(), self.init_password.encode()):
            time.sleep(1)  # slow down guessing
            raise ApiError(403, "That password is not correct.")
        ex = {
            "id": uuid.uuid4().hex[:12], "name": _str(body, "exchangeName", 80, required=True), "mode": "paired",
            "status": "draft", "message": "", "budget": "", "eventDate": "", "pairings": {},
            "pairingsDrawnAt": None, "launchedAt": None, "reminders": False, "createdAt": now(),
        }
        person = self._new_person(ex, body)
        person["isAdmin"] = True
        self._issue_key(person, "admin")
        self.store.put_exchange(ex)
        self.store.put_person(person)
        self.store.set_ids("EXCHANGES", self.store.get_ids("EXCHANGES") | {ex["id"]})
        emailed = True
        try:
            self._send_admin_link(person, ex, created=True)
        except Exception:  # noqa: BLE001
            log.exception("Could not send organizer email")
            emailed = False
        return {"adminKey": person["adminKey"], "emailed": emailed}

    def _new_person(self, ex, body):
        person = {
            "id": uuid.uuid4().hex[:12], "exchangeId": ex["id"], "gifts": [], "giftsUpdatedAt": None,
            "invitedAt": None, "lastRemindedAt": None, "createdAt": now(), "participantKey": None,
            "adminKey": None, "isAdmin": False, "pinnedTo": None, "buyingFor": [],
            "name": _str(body, "name", 80, required=True), "email": _email(body),
            "family": _str(body, "family", 60), "participating": _bool(body, "participating", True),
            "notifyOnChanges": _bool(body, "notifyOnChanges", False),
            "notifyOnClaims": _bool(body, "notifyOnClaims", True), "claimsShowName": _bool(body, "claimsShowName", True),
        }
        self._issue_key(person, "participant")
        return person

    # ------------------------------------------------------------------ member

    def member_load(self, ctx, body):
        ex, me = ctx["ex"], ctx["me"]
        people = self.store.list_people(ex["id"])
        members = {p["id"]: p for p in people if _participating(p)}
        give_to = None
        if ex.get("mode") == "paired" and ex.get("status") == "launched" and _participating(me):
            rid = (ex.get("pairings") or {}).get(me["id"])
            give_to = rid if rid in members else None
        buying_for = [i for i in me.get("buyingFor") or [] if i in members and i != me["id"]][:1] if ex.get("mode") != "paired" else []
        return {
            "ex": self.public_exchange(ex),
            "me": {"id": me["id"], "name": me["name"], "participating": _participating(me),
                   "isAdmin": bool(me.get("isAdmin")), "gifts": me.get("gifts") or [], "buyingFor": buying_for},
            "people": [self.public_person(p) for p in members.values()],
            "giveTo": give_to,
        }

    def save_gifts(self, ctx, body):
        ex, me = ctx["ex"], ctx["me"]
        items = body.get("gifts")
        if not isinstance(items, list):
            raise ApiError(400, "gifts must be a list")
        if len(items) > MAX_GIFTS:
            raise ApiError(400, f"Please keep it to {MAX_GIFTS} ideas or fewer")
        gifts = []
        for item in items:
            if not isinstance(item, dict):
                raise ApiError(400, "Each gift must be an object")
            text = _str(item, "text", 200)
            if not text:
                continue
            link = _str(item, "link", 1000)
            if link and not re.match(r"^https?://", link, re.I):
                link = "https://" + link
            gid = item.get("id") if isinstance(item.get("id"), str) and 0 < len(item["id"]) <= 40 else None
            gifts.append({"id": gid or uuid.uuid4().hex[:10], "text": text, "link": link,
                          "notes": _str(item, "notes", 300)})

        def strip(gs):
            return [(g["text"], g.get("link", ""), g.get("notes", "")) for g in gs]

        if strip(gifts) != strip(me.get("gifts") or []):
            me["gifts"] = gifts
            me["giftsUpdatedAt"] = now()  # emailed in the next nightly digest, not now
            self.store.put_person(me)
        return {"gifts": me.get("gifts") or [], "giftsUpdatedAt": me.get("giftsUpdatedAt")}

    def set_buying_for(self, ctx, body):
        ex, me = ctx["ex"], ctx["me"]
        if ex.get("mode") == "paired":
            raise ApiError(400, "Names are drawn for this exchange, so you can't choose who you're buying for.")
        ids = body.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ApiError(400, "ids must be a list")
        if len(ids) > 1:
            raise ApiError(400, "You can only buy for one person. Pick just one.")
        valid = {p["id"] for p in self.store.list_people(ex["id"]) if _participating(p)} - {me["id"]}
        me["buyingFor"] = [i for i in dict.fromkeys(ids) if i in valid]
        self.store.put_person(me)
        return {"buyingFor": me["buyingFor"]}

    # ------------------------------------------------------------------ organizer

    def admin_load(self, ctx, body):
        people = self.store.list_people(ctx["ex"]["id"])
        return {"ex": self.admin_exchange(ctx["ex"]), "meId": ctx["me"]["id"],
                "people": [self.admin_person(p) for p in people]}

    def save_settings(self, ctx, body):
        ex = ctx["ex"]
        for field, max_len in (("message", 2000), ("budget", 60), ("eventDate", 60)):
            if field in body:
                ex[field] = _str(body, field, max_len)
        if "name" in body:
            ex["name"] = _str(body, "name", 80, required=True)
        if "mode" in body:
            if body["mode"] not in ("paired", "unpaired"):
                raise ApiError(400, "mode must be 'paired' or 'unpaired'")
            ex["mode"] = body["mode"]
        if "reminders" in body:
            ex["reminders"] = _bool(body, "reminders")
            ids = self.store.get_ids("REMINDERS")
            if (ex["id"] in ids) != ex["reminders"]:
                self.store.set_ids("REMINDERS", ids | {ex["id"]} if ex["reminders"] else ids - {ex["id"]})
        self.store.put_exchange(ex)
        return {"ex": self.admin_exchange(ex)}

    def _validate_pin(self, person, pinned, people):
        if pinned in (None, ""):
            return None
        by_id = {p["id"]: p for p in people}
        if not isinstance(pinned, str) or pinned not in by_id:
            raise ApiError(400, "The pinned person is not on this exchange.")
        if pinned == person["id"]:
            raise ApiError(400, "A person cannot be paired with themselves.")
        for other in people:
            if other["id"] != person["id"] and other.get("pinnedTo") == pinned:
                raise ApiError(400, f"{other['name']} is already pinned to {by_id[pinned]['name']}.")
        return pinned

    def save_people(self, ctx, body):
        """Add (no id) or edit (id) one or many people. Adding someone with the same name and email as an
        existing person is skipped, so pasting an import list twice does no harm."""
        ex = ctx["ex"]
        items = body.get("people")
        if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
            raise ApiError(400, "people must be a non-empty list")
        me_id = ctx["me"]["id"]
        if any(i.get("id") == me_id and "isAdmin" in i and not _bool(i, "isAdmin") for i in items):
            raise ApiError(400, "You can't remove your own organizer access. Another organizer can do that for you.")
        people = self.store.list_people(ex["id"])
        by_id = {p["id"]: p for p in people}
        existing = {(p["name"].lower(), p["email"].lower()) for p in people}
        changed, new_admins, new_people, skipped, revoked = [], [], [], [], []
        try:
            self._apply_people(ex, items, by_id, existing, changed, new_admins, new_people, skipped, revoked)
        except ApiError:
            for person in new_people:  # nothing was saved: drop keys issued for this batch
                for key in (person.get("participantKey"), person.get("adminKey")):
                    if key:
                        self.store.delete_key(key)
            raise
        for person in changed:
            self.store.put_person(person)
        for key in revoked:  # organizer access removed: only now that the change is saved
            self.store.delete_key(key)
        return self._after_people_saved(ctx, ex, by_id, changed, new_admins, new_people, skipped)

    def _apply_people(self, ex, items, by_id, existing, changed, new_admins, new_people, skipped, revoked):
        for item in items:
            if item.get("id"):
                person = by_id.get(item["id"])
                if not person:
                    raise ApiError(404, "That person is not on this exchange.")
                for field, max_len in (("name", 80), ("family", 60)):
                    if field in item:
                        person[field] = _str(item, field, max_len, required=field == "name")
                if "email" in item:
                    person["email"] = _email(item)
                for field in ("participating", "notifyOnChanges", "notifyOnClaims", "claimsShowName"):
                    if field in item:
                        person[field] = _bool(item, field)
            else:
                if len(by_id) >= MAX_PEOPLE:
                    raise ApiError(400, f"An exchange can have at most {MAX_PEOPLE} people.")
                person = self._new_person(ex, item)
                ident = (person["name"].lower(), person["email"].lower())
                if ident in existing:
                    self.store.delete_key(person["participantKey"])
                    skipped.append(person["name"])
                    continue
                existing.add(ident)
                by_id[person["id"]] = person
                new_people.append(person)
            if "pinnedTo" in item:
                person["pinnedTo"] = self._validate_pin(person, item.get("pinnedTo"), list(by_id.values()))
            if "isAdmin" in item:
                want = _bool(item, "isAdmin")
                if want and not person.get("isAdmin"):
                    person["isAdmin"] = True
                    self._issue_key(person, "admin")
                    new_admins.append(person)
                elif not want and person.get("isAdmin"):
                    if not any(p.get("isAdmin") for p in by_id.values() if p["id"] != person["id"]):
                        raise ApiError(400, "The exchange needs at least one organizer. Make someone else an organizer first.")
                    person["isAdmin"] = False
                    if person.get("adminKey"):
                        revoked.append(person["adminKey"])
                    person["adminKey"] = None
            changed.append(person)

    def _after_people_saved(self, ctx, ex, by_id, changed, new_admins, new_people, skipped):
        warnings = []
        all_people = list(by_id.values())
        if emails_closed(ex) and (new_admins or (ex.get("status") == "launched" and new_people)):
            warnings.append(f"{CLOSED_MSG} Nobody was emailed: share links from the menu next to each name.")
            new_admins, new_people = [], []
        for person in new_admins:
            try:
                self._send_admin_link(person, ex)
            except Exception:  # noqa: BLE001
                log.exception("admin link email failed")
                warnings.append(f"Could not email the organizer link to {person['email']}.")
        if ex.get("status") == "launched":
            for person in new_people:
                if _participating(person):
                    try:
                        self._send_invite(person, ex, all_people)
                    except Exception:  # noqa: BLE001
                        log.exception("invite email failed")
                        warnings.append(f"Could not email the invitation to {person['email']}.")
        if skipped:
            warnings.append(f"Already on the list, skipped: {', '.join(skipped)}")
        if any(p["id"] == ctx["me"]["id"] and not p.get("isAdmin") for p in changed):
            return {"removedSelf": True}
        return {"people": [self.admin_person(p) for p in changed], "warnings": warnings}

    def _person_or_404(self, ex, pid):
        p = self.store.get_person(ex["id"], pid) if isinstance(pid, str) else None
        if not p:
            raise ApiError(404, "That person is not on this exchange.")
        return p

    def remove_person(self, ctx, body):
        ex = ctx["ex"]
        person = self._person_or_404(ex, body.get("id"))
        if person["id"] == ctx["me"]["id"]:
            raise ApiError(400, "You can't remove yourself. Another organizer can do that for you.")
        people = self.store.list_people(ex["id"])
        if person.get("isAdmin") and not any(p.get("isAdmin") for p in people if p["id"] != person["id"]):
            raise ApiError(400, "The exchange needs at least one organizer. Make someone else an organizer first.")
        for key in (person.get("participantKey"), person.get("adminKey")):
            if key:
                self.store.delete_key(key)
        self.store.delete_person(ex["id"], person["id"])
        for other in people:
            if other.get("pinnedTo") == person["id"]:
                other["pinnedTo"] = None
                self.store.put_person(other)
        if person["id"] == ctx["me"]["id"]:
            return {"removedSelf": True}
        return {"ok": True}

    def link(self, ctx, body):
        ex = ctx["ex"]
        person = self._person_or_404(ex, body.get("id"))
        kind, action = body.get("kind", "member"), body.get("action", "send")
        if kind not in ("member", "admin") or action not in ("send", "new"):
            raise ApiError(400, "kind must be member|admin and action send|new")
        if kind == "admin" and not person.get("isAdmin"):
            raise ApiError(400, f"{person['name']} is not an organizer.")
        if (action == "send" or _bool(body, "send")) and emails_closed(ex):
            raise ApiError(400, CLOSED_MSG)
        if action == "new":
            self._issue_key(person, "admin" if kind == "admin" else "participant")
            self.store.put_person(person)
        if action == "send" or _bool(body, "send"):  # a new link is only emailed when asked to
            if kind == "admin":
                self._send_admin_link(person, ex)
            else:
                self._send_invite(person, ex, self.store.list_people(ex["id"]))
        if kind == "admin" and action == "new" and person["id"] == ctx["me"]["id"]:
            return {"newAdminKey": person["adminKey"]}
        return {"person": self.admin_person(person)}

    def draw(self, ctx, body):
        ex = ctx["ex"]
        if ex.get("mode") != "paired":
            raise ApiError(400, "This exchange has name drawing turned off. Turn it on in Settings first.")
        try:
            ex["pairings"] = generate_pairings(self.store.list_people(ex["id"]))
        except PairingError as err:
            raise ApiError(400, str(err)) from err
        ex["pairingsDrawnAt"] = now()
        self.store.put_exchange(ex)
        return {"pairings": ex["pairings"], "pairingsDrawnAt": ex["pairingsDrawnAt"]}

    def undraw(self, ctx, body):
        ex = ctx["ex"]
        ex["pairings"], ex["pairingsDrawnAt"] = {}, None
        self.store.put_exchange(ex)
        return {"pairings": {}, "pairingsDrawnAt": None}

    def launch(self, ctx, body):
        ex = ctx["ex"]
        if emails_closed(ex):
            raise ApiError(400, CLOSED_MSG)
        if "message" in body:
            ex["message"] = _str(body, "message", 2000)
        people = self.store.list_people(ex["id"])
        members = [p for p in people if _participating(p)]
        if not members:
            raise ApiError(400, "Add some people before sending invitations.")
        if ex.get("mode") == "paired" and not self.pairing_ok(ex, people):
            try:
                ex["pairings"] = generate_pairings(people)
            except PairingError as err:
                raise ApiError(400, str(err)) from err
            ex["pairingsDrawnAt"] = now()
        ex["status"] = "launched"
        ex["launchedAt"] = ex.get("launchedAt") or now()
        self.store.put_exchange(ex)
        invited, failed = {}, []
        for person in members:
            try:
                self._send_invite(person, ex, people)
                invited[person["id"]] = person["invitedAt"]
            except Exception:  # noqa: BLE001
                log.exception("invite failed for %s", person["id"])
                failed.append(person["email"])
        return {"ex": self.admin_exchange(ex), "invited": invited, "failed": failed}

    # ------------------------------------------------------------------ reminders

    def send_reminders(self, ex):
        """Email every member with fewer than MIN_IDEAS ideas. Returns {personId: remindedAt}."""
        done, today = {}, local_today()
        for person in self.store.list_people(ex["id"]):
            if not _participating(person) or len(person.get("gifts") or []) >= MIN_IDEAS:
                continue
            try:
                self._send(person["email"],
                           reminder_email(person, ex, self.member_url(person), self.rng.choice(QUIPS), MIN_IDEAS,
                                          today))
                person["lastRemindedAt"] = now()
                self.store.put_person(person)
                done[person["id"]] = person["lastRemindedAt"]
            except Exception:  # noqa: BLE001
                log.exception("reminder failed for %s", person["id"])
        return done

    def remind_now(self, ctx, body):
        if emails_closed(ctx["ex"]):
            raise ApiError(400, CLOSED_MSG)
        if ctx["ex"].get("status") != "launched":
            raise ApiError(400, "Send the invitations first.")
        return {"reminded": self.send_reminders(ctx["ex"])}

    def weekly_reminders(self):
        ids = self.store.get_ids("REMINDERS")
        keep, total = set(), 0
        for ex_id in ids:
            ex = self.store.get_exchange(ex_id)
            if not ex or not ex.get("reminders"):
                continue
            if emails_closed(ex):
                continue  # season over: drop it from the weekly run for good
            keep.add(ex_id)
            if ex.get("status") == "launched":
                total += len(self.send_reminders(ex))
        if keep != ids:
            self.store.set_ids("REMINDERS", keep)
        log.info("weekly reminders: %d exchanges, %d emails", len(keep), total)
        return total

    # ------------------------------------------------------------------ nightly: clashing "buying for" claims

    @staticmethod
    def claim_conflicts(people):
        """{receiverId: [giverId, ...]} for everyone claimed by two or more members."""
        members = {p["id"]: p for p in people if _participating(p)}
        claims = {}
        for p in members.values():
            for rid in (p.get("buyingFor") or [])[:1]:
                if rid in members and rid != p["id"]:
                    claims.setdefault(rid, []).append(p["id"])
        return {rid: sorted(givers) for rid, givers in claims.items() if len(givers) > 1}

    def check_claims(self, ex):
        """Email the organizers if members' claims clash, but only when the clashes are new or have changed
        since the last email (so an unresolved clash isn't re-sent every night). Returns emails sent."""
        if ex.get("mode") == "paired":
            return 0
        people = self.store.list_people(ex["id"])
        conflicts = self.claim_conflicts(people)
        signature = json.dumps(conflicts, sort_keys=True) if conflicts else ""
        if signature == (ex.get("claimsNotified") or ""):
            return 0
        sent = 0
        if conflicts:
            by_id = {p["id"]: p for p in people}
            for admin in (p for p in people if p.get("isAdmin") and p.get("adminKey")):
                wants, show_names = _claims_prefs(admin)
                if not wants:
                    continue
                try:
                    self._send(admin["email"], claims_conflict_email(ex, conflicts, by_id, self.admin_url(admin),
                                                                     show_names=show_names, viewer_id=admin["id"]))
                    sent += 1
                except Exception:  # noqa: BLE001
                    log.exception("claims email failed for %s", admin["id"])
        ex["claimsNotified"] = signature
        self.store.put_exchange(ex)
        return sent

    def send_digests(self, ex, cutoff=None):
        """Once a day: every list changed since the last run goes out in ONE email per opted-in organizer, and
        (no-pairing mode) each member buying for someone whose list changed gets that person's list.
        Changes are those saved at or after the previous cutoff and before this one. Returns emails sent."""
        cutoff = cutoff or now()
        since = ex.get("digestAt") or ""
        people = self.store.list_people(ex["id"])
        changed = [p for p in people if since <= (p.get("giftsUpdatedAt") or "") < cutoff and p.get("giftsUpdatedAt")]
        sent = 0
        if changed:
            changed.sort(key=lambda p: p["name"].lower())
            by_id = {p["id"]: p for p in changed}
            done = set()
            for admin in (p for p in people if p.get("isAdmin") and p.get("notifyOnChanges") and p.get("adminKey")):
                theirs = [p for p in changed if p["id"] != admin["id"]]
                if not theirs or admin["email"].lower() in done:
                    continue
                try:
                    self._send(admin["email"], changes_digest_email(ex, theirs, self.admin_url(admin)))
                    done.add(admin["email"].lower())
                    sent += 1
                except Exception:  # noqa: BLE001
                    log.exception("digest email failed for %s", admin["id"])
            if ex.get("mode") != "paired":
                for p in people:
                    picks = p.get("buyingFor") or []
                    target = by_id.get(picks[0]) if picks else None
                    if not target or not _participating(p) or target["id"] == p["id"]:
                        continue
                    try:
                        self._send(p["email"], gifts_updated_email(target, ex, self.member_url(p)))
                        sent += 1
                    except Exception:  # noqa: BLE001
                        log.exception("list-update email failed for %s", p["id"])
        ex = self.store.get_exchange(ex["id"]) or ex  # check_claims may have saved it meanwhile
        ex["digestAt"] = cutoff
        self.store.put_exchange(ex)
        return sent

    def nightly_checks(self):
        sent = 0
        cutoff = now()
        ids = self.store.get_ids("EXCHANGES")
        keep = set()
        for ex_id in ids:
            ex = self.store.get_exchange(ex_id)
            if ex and not emails_closed(ex):
                keep.add(ex_id)
                sent += self.send_digests(ex, cutoff)
                ex = self.store.get_exchange(ex_id) or ex
                sent += self.check_claims(ex)
        if keep != ids:
            self.store.set_ids("EXCHANGES", keep)  # finished seasons (and deleted exchanges) leave the nightly run
        log.info("nightly checks: %d emails", sent)
        return sent


# ---------------------------------------------------------------------- Lambda entry point

_app = None


def _get_app():
    global _app
    if _app is None:
        from emails import make_mailer
        from store import DynamoStore

        _app = App(DynamoStore(), make_mailer(), os.environ.get("APP_BASE_URL", ""), os.environ.get("INIT_PASSWORD", ""))
    return _app


def handler(event, context):
    app = _get_app()
    if "requestContext" not in event:  # EventBridge schedule
        if event.get("op") == "weeklyReminders":
            return {"reminded": app.weekly_reminders()}
        if event.get("op") == "nightlyChecks":
            return {"emailed": app.nightly_checks()}
        if event.get("op") == "testEmail":  # `aws lambda invoke` only (needs AWS credentials); emails the sender itself
            sender = os.environ.get("SENDER_EMAIL", "")
            try:
                app.mailer.send([sender], "Gift exchange test email", "<p>Ho ho ho! The gift exchange can send email.</p>",
                                "Ho ho ho! The gift exchange can send email.")
            except Exception as err:  # noqa: BLE001
                log.exception("test email failed")
                return {"error": f"{type(err).__name__}: {err}"}
            return {"sent": sender}
        return {"error": "unknown event"}

    if (event["requestContext"].get("http") or {}).get("method") != "POST":
        return {"statusCode": 405, "body": ""}
    body = event.get("body") or ""
    if body and event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    status, payload = app.handle(body)
    data = json.dumps(payload, separators=(",", ":"))
    headers = {"content-type": "application/json"}
    accept = {k.lower(): v for k, v in (event.get("headers") or {}).items()}.get("accept-encoding", "")
    if len(data) > 1024 and "gzip" in accept:
        headers["content-encoding"] = "gzip"
        return {"statusCode": status, "headers": headers, "isBase64Encoded": True,
                "body": base64.b64encode(gzip.compress(data.encode())).decode()}
    return {"statusCode": status, "headers": headers, "body": data}
