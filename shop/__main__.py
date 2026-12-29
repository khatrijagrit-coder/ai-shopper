"""python -m shop run    sends the shoppers for every AI that has a key
python -m shop count  works out the numbers again from data/*.jsonl"""

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shop import count
from shop.ask import AIS, Busy, Stop, ask
from shop.shelf import make_group, question, read_answer

DATA = Path(__file__).resolve().parent.parent / "data"
INDIA = timezone(timedelta(hours=5, minutes=30))
FIRST = 32  # groups of eight each AI does as soon as it can, which is 256 shoppers
A_NIGHT = 2  # groups a night after that
GIVE_UP = 3  # busy answers in a row


def how_many(asked: str, done: int) -> int:
    """A number means exactly that many groups. "0" means only catch up. Blank means a normal night."""
    if asked and int(asked) > 0:
        return int(asked)
    return max(0 if asked else A_NIGHT, FIRST - done)


def send(ai: str, asked: str = "", folder: Path = DATA, asker=ask, sleep=time.sleep) -> str:
    """Send this AI to the next groups it hasn't seen. Saves after each one, so nothing is lost if it stops."""
    file = folder / f"{ai}.jsonl"
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    seen = {json.loads(line)["group"] for line in lines}
    key, pause = os.environ[AIS[ai][1]].strip(), AIS[ai][2]
    number, sent, unread, busy = 0, 0, 0, 0
    for turn in range(how_many(asked, len(seen))):
        number = next(n for n in range(number + 1, number + len(seen) + 2) if n not in seen)
        visits = make_group(number)
        if turn:
            sleep(pause)
        try:
            text, model = asker(ai, key, question(visits))
        except Stop as reason:
            return f"{ai}: {sent} shoppers, then stopped because {reason}"
        except Busy as reason:  # skip this group for now. It's picked up again on a later run.
            busy += 1
            if busy == GIVE_UP:
                return f"{ai}: {sent} shoppers, then stopped because it was too busy ({reason})"
            continue
        busy = 0
        rows = []
        for visit, bought in zip(visits, read_answer(text, visits)):
            if bought is None:
                unread += 1
                continue
            rows.append(
                {
                    "ai": ai,
                    "model": model,
                    "at": str(datetime.now(INDIA).date()),
                    "group": number,
                    "customer": visit.customer,
                    "hidden": visit.names_hidden,
                    "shelf": [[i.brand, int(i.ad), i.off, i.stars, i.ratings, int(i.lists_actives)] for i in visit.shelf],
                    "pick": bought[0],
                    "why": bought[1],
                }
            )
        with file.open("a", encoding="utf-8") as out:
            out.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        sent += len(rows)
    return f"{ai}: {sent} shoppers" + (f", {unread} answers could not be read and were left out" if unread else "")


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "run":
        asked = os.environ.get("SHOPPER_GROUPS", "").strip()
        ready = [ai for ai, (_, key, _) in AIS.items() if os.environ.get(key, "").strip()]
        print("Keys found for:", ", ".join(ready) or "nobody yet")
        with ThreadPoolExecutor() as pool:
            for line in pool.map(lambda ai: send(ai, asked), ready):
                print(line)
    elif command != "count":
        print(__doc__)
        return 1
    for ai in count.write(DATA)["ais"]:
        print(f"{ai['name']}: {ai['shoppers']} shoppers in total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
