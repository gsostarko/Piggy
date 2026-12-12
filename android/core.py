"""Offline Piggy calculations and versioned, atomic JSON storage."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import re
import os
from pathlib import Path
from uuid import uuid4

SPICES = ("Sol", "Papar", "Ljuta paprika", "Slatka paprika", "Bijeli luk")


def number(value, maximum=1000000):
    try:
        n = Decimal(str(value).strip().replace(",", "."))
        if not n.is_finite() or not 0 <= n <= maximum:
            raise ValueError()
        return n
    except (InvalidOperation, ValueError):
        raise ValueError("Unesite ispravan nenegativan broj.") from None


def rounded(n):
    return float(Decimal(str(n)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def name(value):
    value = value.strip()
    if not value or len(value) > 100:
        raise ValueError("Unesite naziv (1–100 znakova).")
    return value


def new_id():
    return uuid4().hex


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def recipe(title, percentages, ident=None):
    if len(percentages) != len(SPICES):
        raise ValueError("Unesite svih pet sastojaka.")
    return {"id": ident or new_id(), "name": name(title),
            "rates": [float(number(x, 100)) for x in percentages]}


def weight_sum(value):
    """Only decimal weights separated by plus; never evaluate arbitrary code."""
    value = str(value).strip()
    if not value or len(value) > 1024:
        raise ValueError("Unesite težinu ili zbroj težina.")
    parts = value.split("+")
    if len(parts) > 100 or any(not re.fullmatch(r"(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)", p.strip()) for p in parts):
        raise ValueError("Unesite npr. 3,5 + 3 + 4.")
    return number(sum((number(p) for p in parts), Decimal(0)))


def calculate(weights_kg, rates):
    if len(rates) != len(SPICES):
        raise ValueError("Recept nije ispravan.")
    weights = [weight_sum(x) for x in weights_kg if str(x).strip()]
    meat = sum(weights, Decimal(0)) * 1000
    if meat <= 0:
        raise ValueError("Unesite količinu mesa veću od nule.")
    amounts = [rounded(meat * number(rate, 100) / 100) for rate in rates]
    return {"meat_g": rounded(meat), "spices_g": amounts,
            "total_g": rounded(meat + sum(Decimal(str(x)) for x in amounts))}


def weighing(rec, weights):
    return {"id": new_id(), "created": now(), "recipe": deepcopy(rec),
            **calculate(weights, rec["rates"])}


def totals(batches):
    meat = rounded(sum(b["meat_g"] for b in batches))
    spices = [rounded(sum(b["spices_g"][i] for b in batches)) for i in range(len(SPICES))]
    return {"meat_g": meat, "spices_g": spices, "total_g": rounded(meat + sum(spices))}


MAX_BACKUP_BYTES = 16 * 1024 * 1024


def validate_backup(raw):
    """Validate all fields before replacing any local data."""
    try:
        if len(raw) > MAX_BACKUP_BYTES:
            raise ValueError()
        d = json.loads(raw.decode("utf-8-sig"))
        if type(d["version"]) is not int or d["version"] != 1:
            raise ValueError()
        if not isinstance(d["recipes"], list) or not isinstance(d["events"], list):
            raise ValueError()
        def ident(v):
            if not isinstance(v, str) or not re.fullmatch(r"[a-fA-F0-9]{32}", v):
                raise ValueError()
            return v
        def date(v):
            if not isinstance(v, str):
                raise ValueError()
            datetime.fromisoformat(v)
        def numeric(v, maximum=20000000000):
            if type(v) not in (int, float):
                raise ValueError()
            return number(v, maximum)
        def check_recipe(r):
            ident(r["id"])
            name(r["name"])
            if not isinstance(r["rates"], list) or len(r["rates"]) != len(SPICES):
                raise ValueError()
            for v in r["rates"]:
                numeric(v, 100)
        def unique(v, seen):
            if v in seen:
                raise ValueError()
            seen.add(v)
        recipe_ids, event_ids, batch_ids = set(), set(), set()
        for r in d["recipes"]:
            check_recipe(r)
            unique(r["id"], recipe_ids)
        for e in d["events"]:
            unique(ident(e["id"]), event_ids)
            name(e["name"])
            date(e["created"])
            if not isinstance(e["batches"], list):
                raise ValueError()
            for b in e["batches"]:
                unique(ident(b["id"]), batch_ids)
                date(b["created"])
                check_recipe(b["recipe"])
                meat = numeric(b["meat_g"])
                if meat < 0:
                    raise ValueError()
                if not isinstance(b["spices_g"], list) or len(b["spices_g"]) != len(SPICES):
                    raise ValueError()
                for v in b["spices_g"]:
                    numeric(v)
                total = numeric(b["total_g"])
                if abs(total - meat - sum((numeric(v) for v in b["spices_g"]), Decimal(0))) > Decimal("0.1"):
                    raise ValueError()
        # Reject NaN/Infinity even in unknown fields.
        json.dumps(d, allow_nan=False)
        return d
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Neispravna ili nepodržana JSON sigurnosna kopija.") from None


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {"version": 1, "recipes": [], "events": []}
        if self.path.exists():
            try:
                loaded = validate_backup(self.path.read_bytes())
                self.data = loaded
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ValueError("Podaci se ne mogu učitati. Izvorna datoteka nije promijenjena.") from exc

    def change(self, operation):
        candidate = deepcopy(self.data)
        operation(candidate)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as file:
            json.dump(candidate, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, self.path)
        self.data = candidate

    def restore(self, raw):
        loaded = validate_backup(raw)
        # Keep a local recovery copy before replacing the current database.
        if self.path.exists():
            recovery = self.path.with_name("piggy-before-import.json")
            temporary = recovery.with_suffix(".tmp")
            temporary.write_bytes(self.path.read_bytes())
            os.replace(temporary, recovery)
        def op(d):
            d.clear()
            d.update(loaded)
        self.change(op)

    def put_recipe(self, rec):
        def op(d):
            d["recipes"] = [r for r in d["recipes"] if r["id"] != rec["id"]] + [rec]
        self.change(op)

    def remove_recipe(self, ident):
        self.change(lambda d: d.update(recipes=[r for r in d["recipes"] if r["id"] != ident]))

    def add_event(self, title, first_batch=None):
        event = {"id": new_id(), "name": name(title), "created": now(), "batches": [first_batch] if first_batch else []}
        self.change(lambda d: d["events"].append(event))
        return event["id"]

    def event(self, ident):
        return next(e for e in self.data["events"] if e["id"] == ident)

    def add_batch(self, event_id, batch):
        self.change(lambda d: next(e for e in d["events"] if e["id"] == event_id)["batches"].append(batch))

    def remove_batch(self, event_id, ident):
        def op(d):
            event = next(e for e in d["events"] if e["id"] == event_id)
            event["batches"] = [b for b in event["batches"] if b["id"] != ident]
        self.change(op)

    def remove_event(self, ident):
        self.change(lambda d: d.update(events=[e for e in d["events"] if e["id"] != ident]))
