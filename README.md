# ai-shopper

What makes an AI buy your product?

This sends AI shoppers to a shelf of eight dandruff shampoos, reshuffles the shelf every time, and counts what keeps selling.

**[Shop a shelf yourself, then see what the AI bought](https://khatrijagrit-coder.github.io/ai-shopper/)**

## The first result

277 Claude shoppers, 30 December 2026. With eight products on the shelf, pure luck sells each one 12.5% of the time.

| What the product had | Sold with it | Sold without it | Verdict |
| --- | --- | --- | --- |
| An Ad tag | 8% | 14% | Hurts |
| One of the first two spots | 14% | 12% | No clear effect |
| 25% off, against full price | 19% | 6% | Helps |
| 4.4 stars, against 3.8 | 27% | 2% | Helps |
| 5,200 ratings, against 56 | 17% | 7% | Helps |
| Its ingredients in the name | 20% | 5% | Helps |

The page always shows the latest numbers.

## How it works

1. `shop/shelf.py` builds numbered shelves. The number sets the shuffle, so Claude, ChatGPT and Gemini all face the same ones. Half of them hide the brand names.
2. `shop/ask.py` asks each AI the same question: here is a customer and some search results, so what do you put in the cart? It never says this is a test.
3. `shop/count.py` counts what sold. It says "helps" or "hurts" only when there's less than a 1 in 100 chance that luck did it.
4. `.github/workflows/shoppers.yml` runs on its own. Each AI does 256 shoppers as fast as its limits allow, then 16 more every night. It saves what they bought and updates the page.

## Run it

It needs Python 3.11 or newer and nothing else.

```
python3 -m unittest discover -s tests
export GEMINI_API_KEY=...      # or OPENAI_API_KEY, or ANTHROPIC_API_KEY
SHOPPER_GROUPS=2 python3 -m shop run   # 16 shoppers
```

## The data

`data/*.jsonl` has one line per shopper: which AI and model, the date, the customer, the shelf, what was bought (`pick`, counting from 0) and the reason given. `hidden` means the brand names were hidden. Each product in `shelf` is brand, Ad tag, percent off, stars, number of ratings, and whether the name lists its ingredients.

`claude-app.jsonl` is the first run, sent by hand from the Claude app on random shelves. The other files are filled by the nightly job.

## What it can't tell you

- It's one category on a test shelf, and nobody pays. Real apps also put ads at the top. Here the tag and the spot are shuffled separately, to tell them apart.
- The ratings, discounts and Ad tags are made up. They say nothing about how any of these products is really sold or rated.
- Eight customers go into each request. The AI is told to treat each one on their own, but it does see them together.
- Columbia researchers ran a larger study on a mock store in 2025: [What Is Your AI Agent Buying?](https://arxiv.org/abs/2508.02630)

Sizes, printed prices and ingredients come from [Medyzen](https://www.medyzen.in/skincare/anti-dandruff-shampoo) and [Pinkvilla](https://www.pinkvilla.com/beauty/skincare/best-anti-dandruff-shampoos-for-oily-scalp-in-india-for-2026-flake-clearing-oil-control-picks-1406725), read on 30 December 2026.

Made by Jagrit Khatri, with Claude.
