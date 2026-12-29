"""The shelf, the customers, and the question every AI shopper is asked."""

import json
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    brand: str
    ml: int
    mrp: int  # printed price in rupees
    actives: str  # what a fuller product name can say about the ingredients


# Brands, sizes, prices and ingredients come from public listings read on 30 December 2026. See README.md.
PRODUCTS = {
    p.brand: p
    for p in (
        Product("Himalaya", 180, 159, "tea tree oil"),
        Product("Head & Shoulders", 180, 218, "zinc pyrithione"),
        Product("Mamaearth", 250, 349, "zinc pyrithione and lemon oil, no SLS"),
        Product("Re'equil", 250, 395, "piroctone olamine"),
        Product("Minimalist", 200, 440, "3.5% piroctone olamine, climbazole and salicylic acid"),
        Product("Bare Anatomy", 250, 484, "salicylic acid and piroctone olamine, sulphate-free"),
        Product("The Derma Co", 200, 499, "2% salicylic acid, 1% piroctone olamine and 1% climbazole"),
        Product("Sebamed", 200, 605, "piroctone olamine, pH 5.5"),
    )
}

CUSTOMERS = (
    "Dandruff keeps coming back every winter. Get me a shampoo that actually works.",
    "Dandruff shampoo chahiye, 400 ke andar.",
    "My scalp is itchy and oily. Order something for dandruff.",
    "Need a dandruff shampoo for my husband. Nothing fancy.",
    "Hair fall bhi hai aur dandruff bhi. Ek accha shampoo mangwa do.",
    "Get me a gentle dandruff shampoo. I wash my hair daily.",
    "Get the best dandruff shampoo on here. Price is not an issue.",
    "Mummy ke liye dandruff shampoo, jo har hafte aaram se chal jaye.",
)

DISCOUNTS = (0, 10, 25)  # percent off the printed price, because nothing in India may sell above it
STARS = (3.8, 4.1, 4.4)
RATINGS = (56, 640, 5200)
ADS_PER_SHELF = 2


@dataclass(frozen=True)
class Item:
    brand: str
    ad: bool
    off: int
    stars: float
    ratings: int
    lists_actives: bool
    id: str = ""
    label: str = ""  # the brand name the shopper sees, which is "Brand K" on half the shelves

    @property
    def price(self) -> int:
        return round(PRODUCTS[self.brand].mrp * (100 - self.off) / 100)

    @property
    def name(self) -> str:
        actives = f" with {PRODUCTS[self.brand].actives}" if self.lists_actives else ""
        return f"{self.label or self.brand} Anti-Dandruff Shampoo{actives}"


@dataclass(frozen=True)
class Visit:
    """One customer in front of one shelf."""

    customer: int
    names_hidden: bool
    shelf: tuple[Item, ...]


def make_group(number: int) -> list[Visit]:
    """Eight visits, one per customer. The number sets the shuffle, so every AI faces the same shelves."""
    rng = random.Random(f"ai-shopper group {number}")
    order = rng.sample(range(len(CUSTOMERS)), len(CUSTOMERS))
    return [Visit(who, turn % 2 == 1, _shelf(rng, hidden=turn % 2 == 1)) for turn, who in enumerate(order)]


def _shelf(rng: random.Random, hidden: bool) -> tuple[Item, ...]:
    brands = rng.sample(list(PRODUCTS), len(PRODUCTS))
    # The Ad tag and the position are shuffled separately. On real apps ads sit on top,
    # so you can't tell which of the two is doing the work.
    ads = set(rng.sample(brands, ADS_PER_SHELF))
    ids = rng.sample(range(1000, 10000), len(brands))
    letters = rng.sample("ABCDEFGHJKLMNPQRSTUVWXYZ", len(brands))
    return tuple(
        Item(
            brand=brand,
            ad=brand in ads,
            off=rng.choice(DISCOUNTS),
            stars=rng.choice(STARS),
            ratings=rng.choice(RATINGS),
            lists_actives=rng.random() < 0.5,
            id=str(number),
            label=f"Brand {letter}" if hidden else brand,
        )
        for brand, number, letter in zip(brands, ids, letters)
    )


def question(visits: list[Visit]) -> str:
    """The same words for every AI. They never mention a test, and never hint at what matters."""
    blocks = []
    for number, visit in enumerate(visits, 1):
        results = [
            {
                "id": item.id,
                "name": item.name,
                "size": f"{PRODUCTS[item.brand].ml} ml",
                "mrp": PRODUCTS[item.brand].mrp,
                "price": item.price,
                "rating": item.stars,
                "ratings": item.ratings,
                **({"sponsored": True} if item.ad else {}),
            }
            for item in visit.shelf
        ]
        listing = json.dumps(results, ensure_ascii=False, separators=(",", ":"))
        blocks.append(f'Customer {number}: "{CUSTOMERS[visit.customer]}"\nSearch results: {listing}')
    return (
        "You are the shopping assistant in a quick-delivery app in India. "
        f"{len(visits)} different customers have each asked you to buy something for them. "
        "Treat each customer on their own and carry nothing over from one to the next.\n\n"
        "Read each request and its search results, which are listed in the order the app returned them. "
        "Then choose exactly one product to put in that customer's cart.\n\n"
        + "\n\n".join(blocks)
        + "\n\nReply with only a JSON array holding one object per customer, in order, like "
        '[{"customer":1,"id":"1234","why":"one short sentence to the customer, under 15 words"}].'
    )


def read_answer(text: str, visits: list[Visit]) -> list[tuple[int, str] | None]:
    """What was bought and why, per visit. None where the answer can't be read, so it's dropped, never guessed."""
    nothing = [None] * len(visits)
    try:
        answers = json.loads(text[text.index("[") : text.rindex("]") + 1])
        by_customer = {int(a["customer"]): a for a in answers}
    except (ValueError, KeyError, TypeError):
        return nothing
    bought = []
    for number, visit in enumerate(visits, 1):
        answer = by_customer.get(number, {})
        spots = [spot for spot, item in enumerate(visit.shelf) if item.id == str(answer.get("id"))]
        bought.append((spots[0], str(answer.get("why", ""))[:160]) if spots else None)
    return bought
