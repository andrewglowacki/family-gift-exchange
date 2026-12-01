"""Run with:  python3 -m unittest discover -s backend/tests -v   (stdlib only, no AWS needed)"""

import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import App  # noqa: E402
from emails import QUIPS, LogMailer  # noqa: E402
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
        # Bob chooses Cat (only one person allowed) and is emailed when Cat changes her list
        self.assertEqual(self.call("buyingFor", bob["pk"], ids=[cat["id"], bob["id"]])[0], 400)
        self.assertEqual(self.call("buyingFor", bob["pk"], ids=[bob["id"]], ok=200)["buyingFor"], [])  # not himself
        res = self.call("buyingFor", bob["pk"], ids=[cat["id"]], ok=200)
        self.assertEqual(res["buyingFor"], [cat["id"]])
        # organizers can see who chose whom
        people = {p["name"]: p for p in self.admin_state()["people"]}
        self.assertEqual(people["Bob"]["buyingFor"], [cat["id"]])
        self.assertEqual(people["Cat"]["buyingFor"], [])
        self.mail.sent.clear()
        self.call("gifts", cat["pk"], gifts=[{"text": "Book"}], ok=200)
        self.assertEqual([m["to"] for m in self.mail.sent], [["bob@x.com"]])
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
        res = self.call("link", self.admin, id=bob["id"], kind="member", action="new", ok=200)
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

    def test_last_admin_protected(self):
        me = self.admin_state()["meId"]
        self.assertEqual(self.call("remove", self.admin, id=me)[0], 400)
        self.assertEqual(self.call("people", self.admin, people=[{"id": me, "isAdmin": False}])[0], 400)

    def test_gift_change_notifies_opted_in_admins(self):
        me = self.admin_state()["meId"]
        self.call("people", self.admin, people=[{"id": me, "notifyOnChanges": True}], ok=200)
        bob = self.add("Bob", "Jones")
        self.mail.sent.clear()
        self.call("gifts", bob["pk"], gifts=[{"text": "Lego", "notes": "Star set"}], ok=200)
        self.assertEqual(len(self.mail.sent), 1)
        self.assertEqual(self.mail.sent[0]["to"], ["ann@x.com"])
        self.assertIn("Lego", self.mail.sent[0]["text"])
        self.call("gifts", bob["pk"], gifts=[{"text": "Lego", "notes": "Star set"}], ok=200)
        self.assertEqual(len(self.mail.sent), 1)  # unchanged list: no email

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
        self.assertEqual(self.app.weekly_reminders(), 2)  # Ann (0 ideas) and Bob, not Cat
        self.assertEqual(sorted(m["to"][0] for m in self.mail.sent), ["ann@x.com", "bob@x.com"])
        self.assertTrue(any(q in self.mail.sent[0]["text"] for q in QUIPS))
        self.call("settings", self.admin, reminders=False, ok=200)
        self.assertEqual(self.app.weekly_reminders(), 0)
        self.assertEqual(self.store.get_ids("REMINDERS"), set())
        self.assertEqual(len(self.call("remind", self.admin, ok=200)["reminded"]), 2)  # manual still works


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


if __name__ == "__main__":
    unittest.main()
