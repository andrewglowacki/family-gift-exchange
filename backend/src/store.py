"""Persistence layer.

Single DynamoDB table, keyed by PK/SK strings:

    PK = EX#<exchangeId>   SK = META               -> the exchange (settings, status, pairings)
    PK = EX#<exchangeId>   SK = PERSON#<personId>  -> one member (details + gift list + keys)
    PK = KEY#<token>       SK = KEY                -> access key lookup (token -> exchange/person/role)
    PK = INDEX             SK = REMINDERS          -> ids of exchanges with weekly reminders turned on
    PK = INDEX             SK = EXCHANGES          -> ids of all exchanges (for the nightly checks)

Deleting a KEY# item invalidates that URL immediately. The INDEX items let the scheduled jobs find
their exchanges with one read instead of scanning the table.
"""

import copy
import os


class MemoryStore:
    """In-memory store used by tests and the local dev server."""

    def __init__(self):
        self.exchanges = {}
        self.people = {}  # (exchangeId, personId) -> person
        self.keys = {}
        self.indexes = {}

    def get_exchange(self, ex_id):
        return copy.deepcopy(self.exchanges.get(ex_id))

    def put_exchange(self, ex):
        self.exchanges[ex["id"]] = copy.deepcopy(ex)

    def list_people(self, ex_id):
        people = [copy.deepcopy(p) for (e, _), p in self.people.items() if e == ex_id]
        return sorted(people, key=lambda p: p.get("createdAt", ""))

    def get_person(self, ex_id, person_id):
        return copy.deepcopy(self.people.get((ex_id, person_id)))

    def put_person(self, person):
        self.people[(person["exchangeId"], person["id"])] = copy.deepcopy(person)

    def delete_person(self, ex_id, person_id):
        self.people.pop((ex_id, person_id), None)

    def get_key(self, token):
        return copy.deepcopy(self.keys.get(token))

    def put_key(self, rec):
        self.keys[rec["token"]] = copy.deepcopy(rec)

    def delete_key(self, token):
        self.keys.pop(token, None)

    def get_ids(self, name):
        return set(self.indexes.get(name, set()))

    def set_ids(self, name, ids):
        self.indexes[name] = set(ids)


class DynamoStore:
    def __init__(self, table_name=None):
        import boto3  # available in the Lambda runtime

        self.table = boto3.resource("dynamodb").Table(table_name or os.environ["TABLE_NAME"])

    @staticmethod
    def _strip(item):
        if item is None:
            return None
        item = dict(item)
        item.pop("PK", None)
        item.pop("SK", None)
        return item

    def get_exchange(self, ex_id):
        r = self.table.get_item(Key={"PK": f"EX#{ex_id}", "SK": "META"})
        return self._strip(r.get("Item"))

    def put_exchange(self, ex):
        self.table.put_item(Item={"PK": f"EX#{ex['id']}", "SK": "META", **ex})

    def list_people(self, ex_id):
        from boto3.dynamodb.conditions import Key

        items, kwargs = [], {
            "KeyConditionExpression": Key("PK").eq(f"EX#{ex_id}") & Key("SK").begins_with("PERSON#")
        }
        while True:
            r = self.table.query(**kwargs)
            items.extend(r.get("Items", []))
            if "LastEvaluatedKey" not in r:
                break
            kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        people = [self._strip(i) for i in items]
        return sorted(people, key=lambda p: p.get("createdAt", ""))

    def get_person(self, ex_id, person_id):
        r = self.table.get_item(Key={"PK": f"EX#{ex_id}", "SK": f"PERSON#{person_id}"})
        return self._strip(r.get("Item"))

    def put_person(self, person):
        self.table.put_item(
            Item={"PK": f"EX#{person['exchangeId']}", "SK": f"PERSON#{person['id']}", **person}
        )

    def delete_person(self, ex_id, person_id):
        self.table.delete_item(Key={"PK": f"EX#{ex_id}", "SK": f"PERSON#{person_id}"})

    def get_key(self, token):
        r = self.table.get_item(Key={"PK": f"KEY#{token}", "SK": "KEY"})
        return self._strip(r.get("Item"))

    def put_key(self, rec):
        self.table.put_item(Item={"PK": f"KEY#{rec['token']}", "SK": "KEY", **rec})

    def delete_key(self, token):
        self.table.delete_item(Key={"PK": f"KEY#{token}", "SK": "KEY"})

    def get_ids(self, name):
        r = self.table.get_item(Key={"PK": "INDEX", "SK": name})
        return set((r.get("Item") or {}).get("ids") or [])

    def set_ids(self, name, ids):
        self.table.put_item(Item={"PK": "INDEX", "SK": name, "ids": sorted(ids)})
