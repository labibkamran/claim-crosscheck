# claim-crosscheck

Reads an invented insurance claim file and shows where its documents contradict each other, with both sources side by side.

**Live page:** https://labibkamran.github.io/claim-crosscheck/

![Claim A with the photo-date flag selected and both lines highlighted](docs/claim-a.jpg)

## Score

Read by `claude-sonnet-5-6` on December 29, 2026, from `results/score.json`:

| Planted problems | Caught | Missed | False alarms |
| --- | --- | --- | --- |
| 7 | 6 | 1 (A7) | 0 |

Claims B and C have nothing planted and raised no flags. Claim C looks odd on purpose: the invoice bills an extra room, and a signed change order covers it.

## What it misses

- **A7, different fittings.** The estimate says "standard fittings" and the invoice says "premium fittings". No rule compares wording, so this is listed on the page as missed.
- If the model skips a whole invoice line, the room rule cannot see it. The invoice total then stops adding up, so the gap shows there.
- It does not detect edited photos, read PDFs or images, or compare prices between the estimate and the invoice.
- It never decides anything about a claim. It points to a mismatch and the adjuster decides.

## How it works

1. The model reads one document at a time and returns facts, each with its line number and the full text of that line.
2. Code drops any fact whose quote is not on its line, or whose value is not in its quote.
3. Six plain-code rules compare the facts: photo date, invoice total, rooms, invoice date, license number and coverage dates.
4. A rule that lacks a fact says "not checked" instead of passing. Every priced invoice line needs both a room and an amount, or the room and total rules are not checked.
5. Results are saved as JSON, and the page only reads them, so nothing calls the model while you read.

## How to run it

Needs Python 3.12 or later. Reading the documents needs the `claude` command from Claude Code, signed in.

```bash
pip install -e ".[dev]"
claim-crosscheck extract claims/a
claim-crosscheck check claims/a
claim-crosscheck score
claim-crosscheck build
pytest
```

`extract` calls the model; the other commands use the saved files. To view the page, serve the `site` folder, for example with `python -m http.server --directory site`.

## Data

All names, documents and numbers here are invented. There is no real claim data in this repository.
