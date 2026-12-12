"""Offline Piggy calculations and versioned, atomic JSON storage."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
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


def calculate(weights_kg, rates):
    if len(rates) != len(SPICES):
        raise ValueError("Recept nije ispravan.")
    weights = [number(x) for x in weights_kg if str(x).strip()]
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


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {"version": 1, "recipes": [], "events": []}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if loaded["version"] != 1 or not all(isinstance(loaded[k], list) for k in ("recipes", "events")):
                    raise ValueError("Nepodržan format.")
                for rec in loaded["recipes"]:
                    recipe(rec["name"], rec["rates"], rec["id"])
                for event in loaded["events"]:
                    name(event["name"])
                    for batch in event["batches"]:
                        recipe(batch["recipe"]["name"], batch["recipe"]["rates"], batch["recipe"]["id"])
                        number(batch["meat_g"], 20000000000)
                        if len(batch["spices_g"]) != 5:
                            raise ValueError("Neispravno vaganje.")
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
