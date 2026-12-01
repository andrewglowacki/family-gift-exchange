"""Secret-Santa style pairing.

Rules:
  * nobody gives to themselves
  * nobody gives to someone in their own family (blank family = no restriction)
  * administrator-specified pins (giver -> receiver) are always honoured, even across the family rule
  * prefer avoiding mutual pairs (A->B and B->A) when the group allows it

Finding a valid assignment is a bipartite perfect matching problem; we use Kuhn's augmenting-path
algorithm over randomly shuffled candidates, so a valid result is found whenever one exists.
"""

import random


class PairingError(Exception):
    pass


def _family(p):
    return (p.get("family") or "").strip().lower()


def _allowed(giver, receiver):
    if giver["id"] == receiver["id"]:
        return False
    fg, fr = _family(giver), _family(receiver)
    return not (fg and fg == fr)


def _match(givers, receivers, rng):
    """Return {giverId: receiverId} covering every giver, or None."""
    adj = {}
    for g in givers:
        options = [r["id"] for r in receivers if _allowed(g, r)]
        rng.shuffle(options)
        adj[g["id"]] = options
    owner = {}  # receiverId -> giverId

    def augment(gid, seen):
        for rid in adj[gid]:
            if rid in seen:
                continue
            seen.add(rid)
            if rid not in owner or augment(owner[rid], seen):
                owner[rid] = gid
                return True
        return False

    order = [g["id"] for g in givers]
    rng.shuffle(order)
    for gid in order:
        if not augment(gid, set()):
            return None
    return {gid: rid for rid, gid in owner.items()}


def _mutual_count(pairs):
    return sum(1 for g, r in pairs.items() if pairs.get(r) == g) // 2


def generate_pairings(people, rng=None, attempts=60):
    rng = rng or random.SystemRandom()
    members = [p for p in people if p.get("participating", True)]
    if len(members) < 2:
        raise PairingError("At least two participating people are needed to make pairings.")
    by_id = {p["id"]: p for p in members}

    pins = {}
    for p in members:
        target = p.get("pinnedTo")
        if not target:
            continue
        if target == p["id"]:
            raise PairingError(f"{p['name']} is pinned to themselves.")
        if target not in by_id:
            raise PairingError(f"{p['name']} is pinned to someone who is not participating.")
        if target in pins.values():
            raise PairingError(f"More than one person is pinned to {by_id[target]['name']}.")
        pins[p["id"]] = target

    givers = [p for p in members if p["id"] not in pins]
    receivers = [p for p in members if p["id"] not in pins.values()]

    best = None
    for _ in range(attempts):
        free = _match(givers, receivers, rng)
        if free is None:
            break  # matching is exact: if one attempt fails, none can succeed
        result = {**pins, **free}
        if best is None or _mutual_count(result) < _mutual_count(best):
            best = result
        if _mutual_count(best) == 0:
            break

    if best is None:
        raise PairingError(
            "No valid pairing exists with these families and pins. Usually one family is more "
            "than half the group: split it into smaller families or add a pin."
        )
    return best
