"""Sample data for the local dev server (`python3 backend/dev_server.py --demo`).

Creates two exchanges through the real API operations and returns the links to try:
  * "Hollyberry Family Christmas": names drawn (Secret Santa), invitations sent, weekly reminders on.
  * "Cousins' Wish Lists": no drawing; Max and Carol have both picked Gran Noelle (a clash for the
    nightly check to report), Jack has picked Holly, and Rudy hasn't picked anyone.
"""

import json

FAMILIES = {
    "Hollyberry": [
        ("Holly", [("Cozy wool socks", "", "Size M, anything with reindeer"), ("Cinnamon candle", "", ""),
                   ("A good mystery novel", "https://www.goodreads.com/genres/mystery", "Agatha Christie style")]),
        ("Nick", [("Coffee grinder", "", "Burr grinder please"), ("Flannel shirt", "", "Size L, red plaid")]),
    ],
    "Frost": [
        ("Jack", [("Board game: Ticket to Ride", "https://www.daysofwonder.com/ticket-to-ride/", ""),
                  ("Hot sauce sampler", "", "The spicier the better"), ("Fleece blanket", "", "")]),
        ("Ivy", []),
        ("Max", [("LEGO set", "", "Anything with trains"), ("Glow-in-the-dark stars", "", "")]),
    ],
    "Snowden": [
        ("Gran Noelle", [("Jigsaw puzzle", "", "1000 pieces, landscapes"), ("Tea sampler", "", ""),
                         ("Photo frame", "", "For the new grandbaby pictures!")]),
        ("Carol", [("Yoga mat", "", "")]),
        ("Rudy", []),
    ],
}


def _call(app, op, key=None, **args):
    status, res = app.handle(json.dumps({"op": op, "k": key, **args}))
    if status != 200:
        raise RuntimeError(f"{op} failed: {res}")
    return res


def _create(app, password, name, mode, launch, message):
    admin = _call(app, "init", password=password, exchangeName=name, name="Holly", email="holly@example.com",
                  family="Hollyberry")["adminKey"]
    me = _call(app, "load", admin)["people"][0]
    rows = [{"name": n, "email": f"{n.split()[-1].lower()}@example.com", "family": fam}
            for fam, people in FAMILIES.items() for n, _ in people if n != "Holly"]
    people = {p["name"]: p for p in _call(app, "people", admin, people=rows)["people"]}
    people["Holly"] = me
    # Nick is a second organizer who gets an email whenever someone changes their list.
    _call(app, "people", admin, people=[{"id": people["Nick"]["id"], "isAdmin": True, "notifyOnChanges": True}])
    for fam in FAMILIES.values():
        for n, gifts in fam:
            if gifts:
                _call(app, "gifts", people[n]["pk"],
                      gifts=[{"text": t, "link": link, "notes": notes} for t, link, notes in gifts])
    _call(app, "settings", admin, mode=mode, budget="$40", eventDate="Christmas Eve, 6pm at Gran's",
          message=message, reminders=launch)
    if launch:
        _call(app, "launch", admin, message=message)
    return admin, people


def seed(app, password):
    """Returns a list of (label, path) links to print."""
    links = []
    admin, people = _create(app, password, "Hollyberry Family Christmas", "paired", True,
                            "Dinner is at 6 on Christmas Eve. Bring your appetite and your ugliest sweater!")
    links += [("Secret Santa: organizer (Holly)", f"#/admin/{admin}"),
              ("Secret Santa: member Jack (full list, sees his person)", f"#/p/{people['Jack']['pk']}"),
              ("Secret Santa: member Ivy (empty list)", f"#/p/{people['Ivy']['pk']}?tab=mine")]

    admin2, people2 = _create(app, password, "Cousins' Wish Lists", "unpaired", True,
                              "No names drawn this year: just share your ideas!")
    for giver, receiver in (("Max", "Gran Noelle"), ("Carol", "Gran Noelle"), ("Jack", "Holly")):
        _call(app, "buyingFor", people2[giver]["pk"], ids=[people2[receiver]["id"]])
    links += [("Wish lists only: organizer", f"#/admin/{admin2}"),
              ("Wish lists only: organizer, who's buying for whom", f"#/admin/{admin2}?tab=pairs"),
              ("Wish lists only: member Max (buying for Gran Noelle)", f"#/p/{people2['Max']['pk']}?tab=giving"),
              ("Wish lists only: member Rudy (hasn't picked anyone)", f"#/p/{people2['Rudy']['pk']}?tab=all")]
    return links
