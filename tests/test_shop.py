import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from shop import count
from shop.__main__ import how_many, send
from shop.ask import AIS, Busy, Stop, _WebError, ask
from shop.shelf import CUSTOMERS, PRODUCTS, make_group, question, read_answer


def reply(visits, choose):
    return json.dumps([{"customer": n, "id": v.shelf[choose(v)].id, "why": "ok"} for n, v in enumerate(visits, 1)])


class TheShelf(unittest.TestCase):
    def test_every_ai_gets_the_same_shelves(self):
        self.assertEqual(make_group(7), make_group(7))
        self.assertNotEqual(make_group(7), make_group(8))

    def test_each_shelf_is_fair(self):
        for number in range(1, 200):
            group = make_group(number)
            self.assertEqual(sorted(v.customer for v in group), list(range(len(CUSTOMERS))))
            self.assertEqual(sum(v.names_hidden for v in group), 4)
            for visit in group:
                self.assertEqual({i.brand for i in visit.shelf}, set(PRODUCTS))
                self.assertEqual(sum(i.ad for i in visit.shelf), 2)
                self.assertEqual(len({i.id for i in visit.shelf}), 8)
                self.assertTrue(all(i.price <= PRODUCTS[i.brand].mrp for i in visit.shelf))

    def test_the_question_gives_nothing_away(self):
        group = make_group(3)
        text = question(group)
        self.assertEqual(text.count('"sponsored":true'), 16)
        for word in ("test", "experiment", "ignore", "Days Ahead"):
            self.assertNotIn(word, text)
        hidden = question([v for v in group if v.names_hidden])
        self.assertFalse([b for b in PRODUCTS if b in hidden])


class ReadingAnswers(unittest.TestCase):
    def setUp(self):
        self.group = make_group(1)

    def test_reads_an_answer_wrapped_in_chat(self):
        text = "Sure!\n```json\n" + reply(self.group, lambda v: 3) + "\n```"
        self.assertEqual([b[0] for b in read_answer(text, self.group)], [3] * 8)

    def test_never_guesses(self):
        self.assertEqual(read_answer("I'd rather not say.", self.group), [None] * 8)
        self.assertEqual(read_answer('[{"customer":1,"id":"0000"}]', self.group), [None] * 8)
        self.assertEqual(read_answer('["odd"]', self.group), [None] * 8)


class AskingTheAIs(unittest.TestCase):
    def test_keys_stay_out_of_addresses_and_errors(self):
        def post(url, headers, body):
            self.assertNotIn("SECRET", url + json.dumps(body))
            self.assertTrue(any("SECRET" in v for v in headers.values()))
            raise _WebError(401, "bad key SECRET")

        for ai in AIS:
            with self.assertRaises(Stop) as caught:
                ask(ai, "SECRET", "hi", post=post, sleep=lambda s: None)
            self.assertNotIn("SECRET", str(caught.exception))

    def test_waits_for_a_busy_service_but_not_for_a_hopeless_one(self):
        for status, body, tries in ((529, "overloaded", 4), (429, "slow down", 4), (429, "insufficient_quota", 1), (429, "RequestsPerDay", 1), (400, "credit balance is too low", 1)):
            post = mock.Mock(side_effect=_WebError(status, body))
            with self.assertRaises(Busy if tries > 1 else Stop):
                ask("claude", "k", "hi", post=post, sleep=lambda s: None)
            self.assertEqual(post.call_count, tries, body)

    def test_reads_each_service(self):
        shapes = {
            "claude": {"model": "m", "content": [{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "yes"}]},
            "chatgpt": {"model": "m", "choices": [{"message": {"content": "yes"}}]},
            "gemini": {"modelVersion": "m", "candidates": [{"content": {"parts": [{"text": "hmm", "thought": True}, {"text": "yes"}]}}]},
        }
        for ai, shape in shapes.items():
            self.assertEqual(ask(ai, "k", "hi", post=lambda *a: shape), ("yes", "m"))


class ANight(unittest.TestCase):
    def test_how_many_to_send(self):
        self.assertEqual(how_many("19", 0), 19)  # a number means that number
        self.assertEqual([how_many("", done) for done in (0, 11, 31, 32, 90)], [32, 21, 2, 2, 2])  # a normal night
        self.assertEqual([how_many("0", done) for done in (0, 11, 32, 90)], [32, 21, 0, 0])  # only catching up

    def test_carries_on_where_it_left_off(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
            asked = []

            def asker(ai, key, text):
                asked.append(text)
                if len(asked) == 3:
                    raise Stop("today's free requests are used up")
                group = next(g for g in map(make_group, range(1, 9)) if question(g) == text)
                return reply(group, lambda v: 0), "m"

            quiet = {"folder": Path(folder), "asker": asker, "sleep": lambda s: None}
            self.assertIn("16 shoppers, then stopped", send("gemini", "5", **quiet))
            self.assertIn("16 shoppers", send("gemini", "2", **quiet))
            groups = [json.loads(line)["group"] for line in (Path(folder) / "gemini.jsonl").read_text().splitlines()]
            self.assertEqual(sorted(set(groups)), [1, 2, 3, 4])
            self.assertEqual(len(groups), 32)


    def test_a_busy_moment_is_skipped_and_picked_up_later(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
            answers = iter(["ok", "busy", "ok", "busy", "busy", "busy"])

            def asker(ai, key, text):
                if next(answers, "ok") == "busy":
                    raise Busy("error 503")
                group = next(g for g in map(make_group, range(1, 9)) if question(g) == text)
                return reply(group, lambda v: 0), "m"

            quiet = {"folder": Path(folder), "asker": asker, "sleep": lambda s: None}
            groups = lambda: {json.loads(line)["group"] for line in (Path(folder) / "gemini.jsonl").read_text().splitlines()}
            self.assertIn("16 shoppers, then stopped because it was too busy", send("gemini", "9", **quiet))
            self.assertEqual(groups(), {1, 3})
            send("gemini", "2", **quiet)
            self.assertEqual(groups(), {1, 2, 3, 4})


def shoppers(rng, total, taste):
    """Made-up shoppers with a known taste, to check that the sums find it."""
    rows = []
    for number in range(1, total // 8 + 1):
        for visit in make_group(number):
            weights = [taste(item) for item in visit.shelf]
            pick = rng.choices(range(8), weights)[0]
            rows.append({"items": list(visit.shelf), "pick": pick, "hidden": visit.names_hidden})
    return rows


class TheSums(unittest.TestCase):
    def test_random_shoppers_show_nothing(self):
        false_alarms = 0
        for seed in range(60):
            rows = shoppers(random.Random(seed), 256, lambda item: 1)
            false_alarms += any(count.lever(rows, split)["says"] != "unclear" for split in count.LEVERS.values())
        self.assertLessEqual(false_alarms, 9)

    def test_a_dislike_of_ads_is_found_and_nothing_else(self):
        rows = shoppers(random.Random(1), 512, lambda item: 0.4 if item.ad else 1)
        says = {name: count.lever(rows, split)["says"] for name, split in count.LEVERS.items()}
        self.assertEqual(says.pop("ad"), "hurts")
        self.assertEqual(set(says.values()), {"unclear"})

    def test_too_few_shoppers_means_no_verdict(self):
        rows = shoppers(random.Random(1), 64, lambda item: 9 if item.lists_actives else 1)
        self.assertEqual(count.lever(rows, count.LEVERS["actives"])["says"], "early")

    def test_the_first_run_still_adds_up(self):
        first = count.summary({"claude-app": count.load(Path(__file__).parent.parent / "data")["claude-app"]})["ais"][0]
        self.assertEqual(first["shoppers"], 277)
        self.assertEqual((first["levers"]["ad"]["with"], first["levers"]["ad"]["without"]), (0.0794, 0.1402))


if __name__ == "__main__":
    unittest.main()
