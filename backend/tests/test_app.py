"""Run with:  python3 -m unittest discover -s backend/tests -v   (stdlib only, no AWS needed)"""

import json
import os
import random
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import App  # noqa: E402
from emails import QUIPS, LogMailer, SmtpMailer  # noqa: E402
from pairing import PairingError, generate_pairings  # noqa: E402
from store import MemoryStore  # noqa: E402


def people(spec):
    """spec: list of (id, family)"""
    return [{"id": i, "name": i.upper(), "family": f, "participating": True} for i, f in spec]


class PairingTests(unittest.TestCase):
    def check(self, group, pairs):
        by = {p["id"]: p for p in group}
        self.assertEqual(set(pairs), set(by))
        self.assertEqual(sorted(pairs.values()), sorted(by))
        for g, r in pairs.items():
            self.assertNotEqual(g, r)
            if not by[g].get("pinnedTo"):
                self.assertNotEqual(by[g]["family"], by[r]["family"])

    def test_families_respected_many_times(self):
        group = people([("a", "x"), ("b", "x"), ("c", "y"), ("d", "y"), ("e", "z"), ("f", "z"), ("g", "")])
        for seed in range(200):
            self.check(group, generate_pairings(group, rng=random.Random(seed)))

    def test_impossible(self):
        group = people([("a", "x"), ("b", "x"), ("c", "x"), ("d", "y")])
        with self.assertRaises(PairingError):
            generate_pairings(group)

    def test_pins_honoured(self):
        group = people([("a", "x"), ("b", "x"), ("c", "y"), ("d", "y"), ("e", "z")])
        group[0]["pinnedTo"] = "b"  # same family, admin override
        for seed in range(50):
            pairs = generate_pairings(group, rng=random.Random(seed))
            self.assertEqual(pairs["a"], "b")
            self.check(group, pairs)

    def test_avoids_mutual_pairs(self):
        group = people([(c, "") for c in "abcde"])
        for seed in range(50):
            pairs = generate_pairings(group, rng=random.Random(seed))
            self.assertFalse(any(pairs[pairs[g]] == g for g in pairs))

    def test_non_participants_excluded(self):
        group = people([("a", ""), ("b", ""), ("c", "")])
        group[2]["participating"] = False
        self.assertEqual(generate_pairings(group), {"a": "b", "b": "a"})


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.store, self.mail = MemoryStore(), LogMailer()
        self.app = App(self.store, self.mail, "https://example.test/gifts/", "s3cret", rng=random.Random(1))
        res = self.call("init", password="s3cret", exchangeName="Smith Xmas", name="Ann", email="ann@x.com",
                        family="Smith", ok=200)
        self.admin = res["adminKey"]

    def call(self, op, key=None, ok=None, **args):
        st, res = self.app.handle(json.dumps({"op": op, "k": key, **args}))
        if ok is not None:
            self.assertEqual(st, ok, res)
        return res if ok is not None else (st, res)

    def add(self, name, family, **kw):
        res = self.call("people", self.admin, people=[{"name": name, "email": f"{name.lower()}@x.com",
                                                       "family": family, **kw}], ok=200)
        return res["people"][0]

    def admin_state(self):
        return self.call("load", self.admin, ok=200)

    def test_init_password(self):
        st, _ = self.call("init", password="nope", exchangeName="x", name="a", email="a@b.co")
        self.assertEqual(st, 403)
        self.assertIn("organizer link", self.mail.sent[0]["subject"])

    def test_member_key_cannot_use_admin_ops(self):
        bob = self.add("Bob", "Jones")
        self.assertEqual(self.call("draw", bob["pk"])[0], 400)
        page = json.dumps(self.call("load", bob["pk"], ok=200))
        self.assertNotIn("email", page.replace(bob["pk"], ""))  # no one's email...
        self.assertNotIn("Jones", page)  # ...and no families: they're only for drawing names
        self.assertNotIn("family", page)
        self.assertEqual(self.call("load", "bogus")[0], 401)

    def test_full_paired_flow(self):
        bob, cat, dan = self.add("Bob", "Jones"), self.add("Cat", "Lee"), self.add("Dan", "Lee")
        self.call("gifts", cat["pk"], gifts=[{"text": "Socks", "link": "example.com"}], ok=200)
        self.assertIsNone(self.call("load", bob["pk"], ok=200)["giveTo"])  # nothing before launch
        self.mail.sent.clear()
        res = self.call("launch", self.admin, message="Have fun!", ok=200)
        self.assertEqual(len(res["invited"]), 4)
        invite = next(m for m in self.mail.sent if m["to"] == ["bob@x.com"])
        self.assertEqual(invite["cc"], ["ann@x.com"])
        self.assertIn("Have fun!", invite["text"])
        self.assertIn(bob["pk"], invite["text"])
        pairs = res["ex"]["pairings"]
        page = self.call("load", bob["pk"], ok=200)
        self.assertEqual(page["giveTo"], pairs[bob["id"]])
        self.assertNotIn("pairings", json.dumps(page))
        socks = next(p for p in page["people"] if p["name"] == "Cat")["gifts"][0]
        self.assertEqual(socks["link"], "https://example.com")

    def test_unpaired_mode_and_buying_for(self):
        bob, cat = self.add("Bob", "Jones"), self.add("Cat", "Lee")
        self.call("settings", self.admin, mode="unpaired", ok=200)
        res = self.call("launch", self.admin, ok=200)
        self.assertEqual(res["ex"]["pairings"], {})
        page = self.call("load", bob["pk"], ok=200)
        self.assertIsNone(page["giveTo"])
        self.assertEqual(page["me"]["buyingFor"], [])
        self.assertEqual(self.call("draw", self.admin)[0], 400)
        # Bob chooses Cat (only one person allowed) and gets her list the morning after she changes it
        self.assertEqual(self.call("buyingFor", bob["pk"], ids=[cat["id"], bob["id"]])[0], 400)
        self.assertEqual(self.call("buyingFor", bob["pk"], ids=[bob["id"]], ok=200)["buyingFor"], [])  # not himself
        res = self.call("buyingFor", bob["pk"], ids=[cat["id"]], ok=200)
        self.assertEqual(res["buyingFor"], [cat["id"]])
        # organizers can see who chose whom
        people = {p["name"]: p for p in self.admin_state()["people"]}
        self.assertEqual(people["Bob"]["buyingFor"], [cat["id"]])
        self.assertEqual(people["Cat"]["buyingFor"], [])
        self.mail.sent.clear()
        with Clock() as clock:
            self.app.nightly_checks()
            clock.tick()
            self.call("gifts", cat["pk"], gifts=[{"text": "Book"}], ok=200)
            self.assertEqual(self.mail.sent, [])  # nothing sent at save time
            clock.tick()
            self.assertEqual(self.app.nightly_checks(), 1)
        self.assertEqual([m["to"] for m in self.mail.sent], [["bob@x.com"]])
        self.assertIn("Book", self.mail.sent[0]["text"])
        self.assertIn(bob["pk"], self.mail.sent[0]["text"])
        # switching to paired mode hides and disables it
        self.call("settings", self.admin, mode="paired", ok=200)
        self.assertEqual(self.call("load", bob["pk"], ok=200)["me"]["buyingFor"], [])
        self.assertEqual(self.call("buyingFor", bob["pk"], ids=[])[0], 400)

    def test_bulk_import_skips_duplicates(self):
        rows = [{"name": "Bob", "email": "bob@x.com", "family": "Jones"}, {"name": "Cat", "email": "cat@x.com"}]
        self.assertEqual(len(self.call("people", self.admin, people=rows, ok=200)["people"]), 2)
        res = self.call("people", self.admin, people=rows + [{"name": "Dan", "email": "dan@x.com"}], ok=200)
        self.assertEqual([p["name"] for p in res["people"]], ["Dan"])
        self.assertIn("Bob", res["warnings"][0])
        # one bad row rejects the whole batch and leaves no stray keys
        keys_before = len(self.store.keys)
        st, _ = self.call("people", self.admin, people=[{"name": "Eve", "email": "eve@x.com"}, {"name": "Fay", "email": "nope"}])
        self.assertEqual(st, 400)
        self.assertEqual(len(self.store.keys), keys_before)
        self.assertEqual(len(self.admin_state()["people"]), 4)

    def test_new_link_invalidates_old_key(self):
        bob = self.add("Bob", "Jones")
        self.mail.sent.clear()
        quiet = self.call("link", self.admin, id=bob["id"], kind="member", action="new", ok=200)["person"]["pk"]
        self.assertEqual(self.mail.sent, [])  # making a new link emails nobody unless asked
        self.assertEqual(self.call("load", bob["pk"])[0], 401)
        bob["pk"] = quiet
        res = self.call("link", self.admin, id=bob["id"], kind="member", action="new", send=True, ok=200)
        new = res["person"]["pk"]
        self.assertNotEqual(bob["pk"], new)
        self.assertEqual(self.call("load", bob["pk"])[0], 401)
        self.call("load", new, ok=200)
        self.assertIn(new, self.mail.sent[-1]["text"])

    def test_make_admin_sends_link_and_demote_revokes(self):
        bob = self.add("Bob", "Jones")
        self.mail.sent.clear()
        bob = self.call("people", self.admin, people=[{"id": bob["id"], "isAdmin": True}], ok=200)["people"][0]
        self.assertIn(bob["ak"], self.mail.sent[0]["text"])
        self.call("load", bob["ak"], ok=200)
        self.call("people", self.admin, people=[{"id": bob["id"], "isAdmin": False}], ok=200)
        self.assertEqual(self.call("load", bob["ak"])[0], 401)

    def test_organizer_can_demote_others_but_not_themselves(self):
        me = self.admin_state()["meId"]
        bob = self.add("Bob", "Jones")
        bob = self.call("people", self.admin, people=[{"id": bob["id"], "isAdmin": True}], ok=200)["people"][0]
        # Even with another organizer around, nobody can demote or remove themselves...
        status, res = self.call("people", self.admin, people=[{"id": me, "isAdmin": False}])
        self.assertEqual(status, 400)
        self.assertIn("your own organizer access", res["error"])
        self.assertEqual(self.call("remove", self.admin, id=me)[0], 400)
        self.assertEqual(self.call("people", bob["ak"], people=[{"id": bob["id"], "isAdmin": False}])[0], 400)
        # ...but either can demote the other, which ends the other's organizer link.
        self.call("people", bob["ak"], people=[{"id": me, "isAdmin": False}], ok=200)
        self.assertEqual(self.call("load", self.admin)[0], 401)
        demoted = self.call("people", bob["ak"], people=[{"id": me, "isAdmin": True}], ok=200)["people"][0]
        self.assertTrue(demoted["isAdmin"])
        # Editing your own details without touching isAdmin still works.
        self.call("people", bob["ak"], people=[{"id": bob["id"], "name": "Robert"}], ok=200)

    def test_last_admin_protected(self):
        me = self.admin_state()["meId"]
        self.assertEqual(self.call("remove", self.admin, id=me)[0], 400)
        self.assertEqual(self.call("people", self.admin, people=[{"id": me, "isAdmin": False}])[0], 400)

    def test_daily_digest_for_opted_in_organizers(self):
        me = self.admin_state()["meId"]
        self.call("people", self.admin, people=[{"id": me, "notifyOnChanges": True}], ok=200)
        bob, cat, dan = self.add("Bob", "Jones"), self.add("Cat", "Lee"), self.add("Dan", "Kim")
        self.call("people", self.admin, people=[{"id": dan["id"], "isAdmin": True}], ok=200)  # organizer, not opted in
        with Clock() as clock:
            self.app.nightly_checks()  # first run: nothing has changed yet
            self.mail.sent.clear()
            clock.tick()
            self.call("gifts", bob["pk"], gifts=[{"text": "Lego", "notes": "Star set"}], ok=200)
            self.call("gifts", bob["pk"], gifts=[{"text": "Lego", "notes": "Star set"}, {"text": "Kite"}], ok=200)
            self.call("gifts", cat["pk"], gifts=[{"text": "Scarf"}], ok=200)
            self.call("gifts", self.call("load", self.admin, ok=200)["people"][0]["pk"], gifts=[{"text": "Mine"}], ok=200)
            self.assertEqual(self.mail.sent, [])  # saving never emails straight away
            clock.tick()
            self.assertEqual(self.app.nightly_checks(), 1)  # ONE email, to the opted-in organizer only
            msg = self.mail.sent[0]
            self.assertEqual(msg["to"], ["ann@x.com"])
            for text in ("=== Bob ===", "Kite", "=== Cat ===", "Scarf"):
                self.assertIn(text, msg["text"])
            self.assertNotIn("Mine", msg["text"])  # not her own changes
            clock.tick()
            self.call("gifts", cat["pk"], gifts=[{"text": "Scarf"}], ok=200)  # same list: not a change
            self.assertEqual(self.app.nightly_checks(), 0)
            clock.tick()
            self.call("gifts", cat["pk"], gifts=[{"text": "Hat"}], ok=200)
            clock.tick()
            self.assertEqual(self.app.nightly_checks(), 1)
            self.assertIn("Hat", self.mail.sent[-1]["text"])
            self.assertNotIn("Bob", self.mail.sent[-1]["text"])  # only changes since the last summary

    def test_pins_and_redraw(self):
        bob, cat = self.add("Bob", "Jones"), self.add("Cat", "Lee")
        self.call("draw", self.admin, ok=200)
        self.call("people", self.admin, people=[{"id": bob["id"], "pinnedTo": cat["id"]}], ok=200)
        self.assertEqual(self.call("draw", self.admin, ok=200)["pairings"][bob["id"]], cat["id"])
        me = self.admin_state()["meId"]
        self.assertEqual(self.call("people", self.admin, people=[{"id": me, "pinnedTo": cat["id"]}])[0], 400)

    def test_reminders(self):
        bob, cat = self.add("Bob", "Jones"), self.add("Cat", "Lee")
        self.call("gifts", cat["pk"], gifts=[{"text": "a"}, {"text": "b"}, {"text": "c"}], ok=200)
        self.assertEqual(self.call("remind", self.admin)[0], 400)  # not launched yet
        self.call("launch", self.admin, ok=200)
        self.call("settings", self.admin, reminders=True, ok=200)
        self.mail.sent.clear()
        from datetime import date
        with mock.patch("app.local_today", return_value=date(2026, 12, 5)):
            self.assertEqual(self.app.weekly_reminders(), 2)  # Ann (0 ideas) and Bob, not Cat
        self.assertEqual(sorted(m["to"][0] for m in self.mail.sent), ["ann@x.com", "bob@x.com"])
        self.assertTrue(any(q in self.mail.sent[0]["text"] for q in QUIPS))
        self.assertIn("19 days until Christmas Eve", self.mail.sent[0]["text"])
        self.assertIn("(19 days until Christmas Eve)", self.mail.sent[0]["subject"])
        self.call("settings", self.admin, reminders=False, ok=200)
        self.assertEqual(self.app.weekly_reminders(), 0)
        self.assertEqual(self.store.get_ids("REMINDERS"), set())
        self.assertEqual(len(self.call("remind", self.admin, ok=200)["reminded"]), 2)  # manual still works

    def test_no_emails_after_christmas_eve(self):
        from datetime import date
        from app import emails_closed
        bob = self.add("Bob", "Jones")
        self.call("people", self.admin, people=[{"id": bob["id"], "isAdmin": True, "notifyOnChanges": True}], ok=200)
        self.call("settings", self.admin, mode="unpaired", reminders=True, ok=200)
        self.call("launch", self.admin, ok=200)
        ex_id = next(iter(self.store.get_ids("EXCHANGES")))
        ex = self.store.get_exchange(ex_id)
        year = int(ex["createdAt"][:4])
        if ex["createdAt"][5:10] > "12-24":
            year += 1
        self.assertFalse(emails_closed(ex, date(year, 12, 24)))
        self.assertTrue(emails_closed(ex, date(year, 12, 25)))
        self.assertTrue(emails_closed(ex, date(year + 1, 3, 1)))
        self.call("gifts", bob["pk"], gifts=[{"text": "socks"}], ok=200)
        self.mail.sent.clear()
        with mock.patch("app.local_today", return_value=date(year, 12, 25)):
            self.assertEqual(self.app.weekly_reminders(), 0)
            self.assertEqual(self.app.nightly_checks(), 0)
            for op, extra in (("launch", {}), ("remind", {}), ("link", {"id": bob["id"], "action": "send"})):
                st, res = self.call(op, self.admin, **extra)
                self.assertEqual(st, 400)
                self.assertIn("Christmas Eve has passed", res["error"])
            res = self.call("people", self.admin, people=[{"name": "Dan", "email": "dan@x.com"}], ok=200)
            self.assertTrue(any("Christmas Eve" in w for w in res["warnings"]))
            self.assertTrue(self.call("load", self.admin, ok=200)["ex"]["emailsClosed"])
        self.assertEqual(self.mail.sent, [])
        self.assertEqual(self.store.get_ids("REMINDERS"), set())  # season over: off the schedules for good
        self.assertEqual(self.store.get_ids("EXCHANGES"), set())

    def test_christmas_eve_countdown(self):
        from datetime import date
        from emails import christmas_eve_countdown
        self.assertEqual(christmas_eve_countdown(date(2026, 12, 5)), "19 days until Christmas Eve")
        self.assertEqual(christmas_eve_countdown(date(2026, 12, 23)), "Christmas Eve is tomorrow!")
        self.assertEqual(christmas_eve_countdown(date(2026, 12, 24)), "It's Christmas Eve!")
        self.assertIsNone(christmas_eve_countdown(date(2026, 12, 26)))

    def test_nightly_claim_conflicts(self):
        bob, cat, dan = self.add("Bob", "Jones"), self.add("Cat", "Lee"), self.add("Dan", "Kim")
        self.call("people", self.admin, people=[{"id": bob["id"], "isAdmin": True}], ok=200)  # 2 organizers
        self.call("settings", self.admin, mode="unpaired", ok=200)
        self.call("launch", self.admin, ok=200)
        self.call("buyingFor", bob["pk"], ids=[cat["id"]], ok=200)
        self.mail.sent.clear()
        self.assertEqual(self.app.nightly_checks(), 0)  # one claim each: fine
        # Dan also claims Cat: both organizers are told, once
        self.call("buyingFor", dan["pk"], ids=[cat["id"]], ok=200)
        self.assertEqual(self.app.nightly_checks(), 2)
        self.assertEqual(sorted(m["to"][0] for m in self.mail.sent), ["ann@x.com", "bob@x.com"])
        self.assertIn("Cat is claimed by Bob and Dan", self.mail.sent[0]["text"])
        self.assertNotIn("buyingFor", json.dumps(self.call("load", dan["pk"], ok=200)["people"]))  # members can't see claims
        self.assertEqual(self.app.nightly_checks(), 0)  # unchanged: no repeat email
        # a change in the clash is reported again; resolving it resets, so a new clash is reported too
        self.call("people", self.admin, people=[{"name": "Eve", "email": "eve@x.com"}], ok=200)
        eve = next(p for p in self.admin_state()["people"] if p["name"] == "Eve")
        self.call("buyingFor", eve["pk"], ids=[cat["id"]], ok=200)
        self.assertEqual(self.app.nightly_checks(), 2)
        for k in (dan["pk"], eve["pk"]):
            self.call("buyingFor", k, ids=[], ok=200)
        self.assertEqual(self.app.nightly_checks(), 0)
        self.call("buyingFor", dan["pk"], ids=[cat["id"]], ok=200)
        self.assertEqual(self.app.nightly_checks(), 2)
        # drawn-names exchanges are never checked
        self.call("settings", self.admin, mode="paired", ok=200)
        self.call("buyingFor", eve["pk"], ids=[cat["id"]])
        self.assertEqual(self.app.nightly_checks(), 0)

    def test_claim_alert_preferences(self):
        bob, cat, dan, eve = (self.add(n, "X") for n in ("Bob", "Cat", "Dan", "Eve"))
        me = self.admin_state()["meId"]
        organizers = [{"id": bob["id"], "isAdmin": True}, {"id": cat["id"], "isAdmin": True},
                      {"id": dan["id"], "isAdmin": True}]
        self.call("people", self.admin, people=organizers, ok=200)
        st = {p["name"]: p for p in self.admin_state()["people"]}
        self.assertTrue(st["Bob"]["notifyOnClaims"] and st["Bob"]["claimsShowName"])  # on by default
        # Ann: alerts without names. Bob: no alerts. Cat: alerts with names (but is herself claimed). Dan: default.
        self.call("people", self.admin, people=[{"id": me, "claimsShowName": False},
                                                {"id": bob["id"], "notifyOnClaims": False}], ok=200)
        self.call("settings", self.admin, mode="unpaired", ok=200)
        self.call("launch", self.admin, ok=200)
        for k in (dan["pk"], eve["pk"]):
            self.call("buyingFor", k, ids=[cat["id"]], ok=200)
        self.mail.sent.clear()
        self.assertEqual(self.app.nightly_checks(), 3)
        got = {m["to"][0]: m["text"] for m in self.mail.sent}
        self.assertEqual(sorted(got), ["ann@x.com", "cat@x.com", "dan@x.com"])
        self.assertIn("Dan and Eve are both buying for the same person", got["ann@x.com"])
        self.assertIn("Dan and Eve are both buying for the same person", got["cat@x.com"])  # never her own name
        self.assertIn("Cat is claimed by Dan and Eve", got["dan@x.com"])
        for text in (got["ann@x.com"], got["cat@x.com"]):
            self.assertNotIn("Cat", text.split("Members can't")[0].replace("Christmas", ""))


class HandlerTests(unittest.TestCase):
    def test_gzip_and_schedule(self):
        import app as app_module

        store, mail = MemoryStore(), LogMailer()
        app_module._app = App(store, mail, "https://x/", "pw")
        key = app_module._app.handle(json.dumps({"op": "init", "password": "pw", "exchangeName": "X", "name": "A",
                                                 "email": "a@b.co"}))[1]["adminKey"]
        big = [{"text": f"idea {i} " + "x" * 50} for i in range(30)]
        member = app_module._app.handle(json.dumps({"op": "load", "k": key}))[1]["people"][0]["pk"]
        app_module._app.handle(json.dumps({"op": "gifts", "k": member, "gifts": big}))
        ev = {"requestContext": {"http": {"method": "POST"}}, "headers": {"Accept-Encoding": "gzip, br"},
              "body": json.dumps({"op": "load", "k": key})}
        res = app_module.handler(ev, None)
        self.assertEqual(res["headers"]["content-encoding"], "gzip")
        import base64
        import gzip
        self.assertEqual(len(json.loads(gzip.decompress(base64.b64decode(res["body"])))["people"][0]["gifts"]), 30)
        self.assertEqual(app_module.handler({"op": "weeklyReminders"}, None), {"reminded": 0})
        self.assertEqual(app_module.handler({"op": "nightlyChecks"}, None), {"emailed": 0})
        os.environ["SENDER_EMAIL"] = "santa@gmail.com"
        try:
            self.assertEqual(app_module.handler({"op": "testEmail"}, None), {"sent": "santa@gmail.com"})
        finally:
            del os.environ["SENDER_EMAIL"]
        self.assertEqual(mail.sent[-1]["to"], ["santa@gmail.com"])


class Clock:
    """Freezes app.now(), one day further on at each tick(), so nightly runs and saves happen in a known order."""

    def __enter__(self):
        import app as app_module
        from datetime import datetime
        self.module, self.real, self.day, year = app_module, app_module.now, 1, datetime.now().year
        app_module.now = lambda: f"{year}-12-{self.day:02d}T12:00:00+00:00"  # early December, before Christmas Eve
        return self

    def tick(self):
        self.day += 1

    def __exit__(self, *exc):
        self.module.now = self.real


class FakeSmtp:
    """Stands in for smtplib.SMTP_SSL: records logins and messages; can drop the connection once."""

    instances = []
    drop_next = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.login_args, self.sent = host, port, None, []
        FakeSmtp.instances.append(self)

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, msg):
        if FakeSmtp.drop_next:
            FakeSmtp.drop_next = False
            import smtplib
            raise smtplib.SMTPServerDisconnected("gone")
        self.sent.append(msg)

    def quit(self):
        pass


class SmtpMailerTests(unittest.TestCase):
    def setUp(self):
        FakeSmtp.instances, FakeSmtp.drop_next = [], False

    def test_gmail_message_and_connection_reuse(self):
        m = SmtpMailer(sender="santa@gmail.com", password="abcd efgh ijkl mnop", name="North Pole", smtp=FakeSmtp)
        m.send(["ivy@example.com"], "Hello", "<p>Hi <b>Ivy</b></p>", "Hi Ivy",
               cc=["holly@example.com", "IVY@example.com"])
        m.send(["jack@example.com"], "Hello again", "<p>Hi</p>", "Hi")
        self.assertEqual(len(FakeSmtp.instances), 1)  # one sign-in for the whole batch
        conn = FakeSmtp.instances[0]
        self.assertEqual((conn.host, conn.port), ("smtp.gmail.com", 465))
        self.assertEqual(conn.login_args, ("santa@gmail.com", "abcdefghijklmnop"))  # spaces dropped
        msg = conn.sent[0]
        self.assertEqual(msg["From"], "North Pole <santa@gmail.com>")
        self.assertEqual(msg["To"], "ivy@example.com")
        self.assertEqual(msg["Cc"], "holly@example.com")  # the recipient isn't CC'd to themselves
        self.assertEqual(msg["Subject"], "Hello")
        self.assertEqual(msg.get_body(("plain",)).get_content().strip(), "Hi Ivy")
        self.assertIn("<b>Ivy</b>", msg.get_body(("html",)).get_content())
        self.assertIsNone(conn.sent[1]["Cc"])

    def test_reconnects_once_when_connection_went_stale(self):
        m = SmtpMailer(sender="santa@gmail.com", password="x" * 16, smtp=FakeSmtp)
        m.send(["a@example.com"], "One", "<p>1</p>", "1")
        FakeSmtp.drop_next = True
        m.send(["b@example.com"], "Two", "<p>2</p>", "2")
        self.assertEqual(len(FakeSmtp.instances), 2)
        self.assertEqual(FakeSmtp.instances[1].sent[0]["Subject"], "Two")

    def test_email_mode_selects_mailer(self):
        import emails
        old = dict(os.environ)
        try:
            os.environ.update(EMAIL_MODE="gmail", SENDER_EMAIL="santa@gmail.com", SMTP_PASSWORD="p" * 16)
            self.assertIsInstance(emails.make_mailer(), SmtpMailer)
            os.environ["EMAIL_MODE"] = "log"
            self.assertIsInstance(emails.make_mailer(), LogMailer)
        finally:
            os.environ.clear()
            os.environ.update(old)


if __name__ == "__main__":
    unittest.main()
