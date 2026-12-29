"""Turns every purchase into the numbers on the page."""

import json
import math
import random
from datetime import date
from pathlib import Path

from shop.shelf import CUSTOMERS, PRODUCTS, Item

NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini", "claude-app": "Claude"}
ENOUGH = 96  # shoppers before anything is called
SURE_LEVER = 2.64  # six questions at once, so each has to clear about 99.2%
SURE_BRAND = 2.73  # eight brands at once
ROUNDS = 60  # shelves for visitors to play

# Each lever splits the products on a shelf in two. None leaves a product out.
LEVERS = {
    "ad": lambda item, spot: item.ad,
    "top": lambda item, spot: spot < 2,
    "discount": lambda item, spot: {25: True, 0: False}.get(item.off),
    "stars": lambda item, spot: {4.4: True, 3.8: False}.get(item.stars),
    "ratings": lambda item, spot: {5200: True, 56: False}.get(item.ratings),
    "actives": lambda item, spot: item.lists_actives,
}


def load(folder: Path) -> dict[str, list[dict]]:
    """Every purchase, by AI. One line per shopper in data/*.jsonl."""
    shoppers: dict[str, list[dict]] = {}
    for file in sorted(folder.glob("*.jsonl")):
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            row["items"] = [Item(b, bool(ad), off, s, n, bool(a)) for b, ad, off, s, n, a in row["shelf"]]
            shoppers.setdefault(row["ai"], []).append(row)
    return shoppers


def lever(rows: list[dict], split) -> dict:
    """How often a product sells with and without something, and how sure that is.

    Each shopper buys exactly one product, so products on the same shelf are not independent.
    The error is therefore worked out shopper by shopper.
    """
    seen, sold, per_shopper = [0, 0], [0, 0], []
    for row in rows:
        s, b = [0, 0], [0, 0]
        for spot, item in enumerate(row["items"]):
            side = split(item, spot)
            if side is not None:
                s[side] += 1
                b[side] += spot == row["pick"]
        per_shopper.append((s, b))
        for side in (0, 1):
            seen[side] += s[side]
            sold[side] += b[side]
    if not all(seen):
        return {"with": 0, "without": 0, "z": 0, "says": "early"}
    without, with_ = (sold[side] / seen[side] for side in (0, 1))
    spread = sum(
        ((b[1] - with_ * s[1]) / seen[1] - (b[0] - without * s[0]) / seen[0]) ** 2 for s, b in per_shopper
    )
    error = math.sqrt(spread * len(rows) / max(1, len(rows) - 1))
    z = (with_ - without) / error if error else 0
    return {"with": round(with_, 4), "without": round(without, 4), "z": round(z, 2), "says": _says(rows, z, SURE_LEVER)}


def brand(rows: list[dict], name: str) -> dict:
    """How often a brand sells when its name shows, and when it is hidden."""
    rates, error = [], 0.0
    for hidden in (False, True):
        some = [row for row in rows if row["hidden"] is hidden]
        rate = sum(row["items"][row["pick"]].brand == name for row in some) / max(1, len(some))
        rates.append(rate)
        error += rate * (1 - rate) / max(1, len(some))
    z = (rates[0] - rates[1]) / math.sqrt(error) if error else 0
    return {
        "brand": name,
        "shown": round(rates[0], 4),
        "hidden": round(rates[1], 4),
        "z": round(z, 2),
        "says": _says(rows, z, SURE_BRAND),
    }


def _says(rows: list[dict], z: float, sure: float) -> str:
    if len(rows) < ENOUGH:
        return "early"
    return "helps" if z > sure else "hurts" if z < -sure else "unclear"


def summary(shoppers: dict[str, list[dict]]) -> dict:
    ais = []
    for key in ("claude", "claude-app", "chatgpt", "gemini"):
        rows = shoppers.get(key, [])
        # The first try ran inside the Claude app. It steps aside once the nightly Claude has enough shoppers.
        if not rows or (key == "claude-app" and len(shoppers.get("claude", [])) >= ENOUGH):
            continue
        ais.append(
            {
                "name": NAMES[key],
                "models": sorted({row["model"] for row in rows}),
                "shoppers": len(rows),
                "first": min(row["at"] for row in rows),
                "last": max(row["at"] for row in rows),
                "levers": {name: lever(rows, split) for name, split in LEVERS.items()},
                "brands": [brand(rows, name) for name in PRODUCTS],
            }
        )
    big_enough = [ai for ai in ais if ai["shoppers"] >= ENOUGH]
    return {"updated": max((ai["last"] for ai in ais), default=str(date.today())), "ais": big_enough or ais}


def rounds(shoppers: dict[str, list[dict]]) -> list[dict]:
    """Real shelves with the brand names showing, and what each AI bought from them."""
    by_shelf: dict[str, dict] = {}
    for ai, rows in shoppers.items():
        for row in rows:
            if row["hidden"]:
                continue
            entry = by_shelf.setdefault(json.dumps([row["customer"], row["shelf"]]), {"items": row["items"], "row": row, "ai": []})
            entry["ai"].append({"name": NAMES[ai], "pick": row["pick"], "why": row["why"]})
    most = max((len(e["ai"]) for e in by_shelf.values()), default=0)
    best = [e for e in by_shelf.values() if len(e["ai"]) == most]
    chosen = random.Random("rounds").sample(best, min(ROUNDS, len(best)))
    return [
        {
            "customer": CUSTOMERS[e["row"]["customer"]],
            "shelf": [
                {
                    "brand": i.brand,
                    "name": i.name,
                    "ml": PRODUCTS[i.brand].ml,
                    "mrp": PRODUCTS[i.brand].mrp,
                    "price": i.price,
                    "off": i.off,
                    "stars": i.stars,
                    "ratings": i.ratings,
                    "ad": i.ad,
                }
                for i in e["items"]
            ],
            "ai": e["ai"],
        }
        for e in chosen
    ]


def write(folder: Path) -> dict:
    shoppers = load(folder)
    total = summary(shoppers)
    (folder / "summary.json").write_text(json.dumps(total, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ",\n".join(json.dumps(r, ensure_ascii=False) for r in rounds(shoppers))
    (folder / "rounds.json").write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    return total
