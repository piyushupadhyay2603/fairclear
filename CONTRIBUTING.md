# Contributing

Thanks for helping. fairclear is small, and the most useful contributions are new rules, fixes for false alarms and missed problems, and better sample promotions.

## Ground rules

- **Cite, don't copy.** fairclear never contains FCA Handbook text. A rule gives a Handbook reference and a link, and its summary is written in your own words. The Handbook can be reused under the Open Government Licence, but staying cite-only keeps the rule pack small and pointing at the live, definitive text. See [Handbook terms of use](https://piyushupadhyay2603.github.io/fairclear/RULE-SOURCES/#handbook-terms-of-use).
- **Don't scrape the Handbook.** Its terms don't allow automated access except through the official API. Read it in a browser.
- **No real firms' copy.** Sample promotions and test cases are written for fairclear. Where one is based on a published FCA or ASA case, name the source and use your own wording.
- **Not legal advice.** fairclear is a first-pass check. Rules should flag likely problems for a person to look at, not make compliance decisions. When a rule has exceptions the text can't settle, make it a `warning`, not a `breach`.
- **Every change goes through a pull request**, and CI must pass before it's merged.

## Set up

You need [uv](https://docs.astral.sh/uv/).

```console
git clone https://github.com/piyushupadhyay2603/fairclear
cd fairclear
uv sync
```

Before opening a pull request, run what CI runs:

```console
uv run pytest -q
uv run ruff check .                # lint; lines can be up to 100 characters
uv run ruff format --check .       # `uv run ruff format .` fixes formatting
uv run --group docs zensical build --strict   # the documentation site
```

To preview the documentation site at http://localhost:8000:

```console
uv run --group docs zensical serve
```

## Add a rule

1. **Pick a rule.** The [roadmap](https://piyushupadhyay2603.github.io/fairclear/ROADMAP/#rule-backlog) lists candidates. Open an issue first if it's a new kind of check, so we can agree whether it can be checked from the text alone.
2. **Read the Handbook section yourself**, at [handbook.fca.org.uk](https://handbook.fca.org.uk). Note the exact reference, for example `CONC 3.5.7R`, and any exceptions.
3. **Add the rule to the rule pack**, [`src/fairclear/rules/core.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/src/fairclear/rules/core.yaml):

    | Field | What to put |
    |---|---|
    | `id` | Lowercase words joined by hyphens, such as `apr-not-labelled-variable` |
    | `title` | What's wrong, in plain words, such as `Changeable APR without the word "variable"` |
    | `handbook_ref` | The reference, such as `CONC 3.5.9R(2)` |
    | `handbook_url` | The Handbook section page, such as `https://handbook.fca.org.uk/handbook/conc3/conc3s5` |
    | `regimes` | Any of `credit`, `investment`, `crypto` |
    | `severity` | `breach` when the text alone shows a requirement is missing; `warning` when a person must check, often because an exception may apply; `info` for awareness |
    | `kind` | `detector` for a check in code, `judgement` for one that needs reading in context |
    | `detector` | Only if the detector's name differs from the `id` |
    | `summary` | Your own words: what the rule requires and, for a warning, what to check. It's shown with every finding |
    | `verified` | `true` only once the reference has been checked by hand against the live Handbook (step 6); otherwise `false` |

4. **Write the check.**
    - A `detector` rule needs a function in [`src/fairclear/detectors.py`](https://github.com/piyushupadhyay2603/fairclear/blob/main/src/fairclear/detectors.py), registered with `@detector("your-rule-id")`. It gets the promotion text, already normalised (curly quotes, dashes and invisible characters made plain), and returns `_quote(text, match)` when the rule looks breached, or `None`; `_quote` records the matched words, so findings point at the right line. To find a match, use `_first_unnegated(pattern, text)` with a regular expression string, so that denials such as "not risk-free" don't count. Keep patterns simple: no nested repeats like `(\w+\s*)*`, which can make long input hang.
    - A `judgement` rule needs no code. The LLM judge reads the rule's id, title and summary, so write the summary precisely. Label it on the sample promotions: add the rule's id, as `concern`, `clean` or `borderline`, to the `judgement:` map of every promotion in [`corpus/`](https://github.com/piyushupadhyay2603/fairclear/tree/main/corpus) (the top of `corpus/judgement.yaml` explains the labels). Then measure it: see [How well the LLM judge agrees](https://piyushupadhyay2603.github.io/fairclear/EVAL/), which needs an API key of your own.
5. **Add test cases** for a `detector` rule to [`tests/data/stress.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/tests/data/stress.yaml), one line each:

    ```yaml
    - {id: sec-01, rule: your-rule-id, expect: fire, cat: canonical, text: "Copy that breaks the rule."}
    ```

    You need at least 5 cases that must `fire` and 4 that must stay `clear`. `id` must be unique. `cat` is one of `canonical` (standard wording), `web` (a pattern from a published FCA or ASA case; name it in `src`), `negation`, `homonym` (the keyword in another sense), `boundary` (numbers), `hygiene` (case, quotes, spacing), `adversarial` or `crossrule`; the top of the file explains each. The tests also run each case through rewordings (capitals, curly quotes, line breaks) and check that long inputs stay fast. If a full promotion shows the rule well, add it to [`corpus/promotions.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/promotions.yaml) too. A `judgement` rule is tested through its corpus labels instead (step 4).

6. **Record the reference check.** In [`docs/RULE-SOURCES.md`](https://github.com/piyushupadhyay2603/fairclear/blob/main/docs/RULE-SOURCES.md), add a section headed `## Checked on <the date you read it>`, with a table like the one under "Checked on 20 December 2026": the rule's id, its reference, and what the Handbook says, in your own words. Then set `verified: true`. If you couldn't check it, leave `verified: false` and list the rule under "Not yet verified" in that file instead; its findings then say "reference not yet verified".
7. **Update the rules page** of the documentation site, `docs/rules.md`, which is generated from the rule pack:

    ```console
    uv run python scripts/rules_page.py
    ```

    A test fails if you forget.

## Fix a false alarm or a missed problem

Add the promotion that went wrong to `tests/data/stress.yaml` as a case that fails, then fix the detector. Fix the family of wordings, not only the example: add a few variants that must fire and a near miss that must not. If it can't be fixed yet, keep the case with `gap:` and a short reason; the test then expects it to fail, so a later fix shows up.

## Pull requests

- Keep each pull request to one change, and say what you checked.
- Don't commit API keys or `.env` files.
- By contributing, you agree that your contribution is licensed under the [MIT licence](https://github.com/piyushupadhyay2603/fairclear/blob/main/LICENSE).
