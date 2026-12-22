# How well the LLM judge agrees with the labels

`scripts/eval_judge.py` runs every labelled promotion in [`corpus/`](https://github.com/piyushupadhyay2603/fairclear/tree/main/corpus) through the LLM judge and compares its findings with the labels. This page records the results.

**What this measures, and what it doesn't.** The labels were written by fairclear's authors, who are developers, not compliance professionals. They are deliberately conservative. "concern" means the problem is plain on the page or matches a pattern the FCA or ASA has published action on. "clean" means the copy is plainly balanced. Anything else is "borderline" and isn't scored. So these numbers show how often the judge agrees on clear cases. They don't show whether it gets regulatory calls right. See the top of [`corpus/judgement.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/judgement.yaml) for how the labels work.

## Run it

```console
uv run --extra openai python scripts/eval_judge.py --llm openai:gpt-5.5 --runs 3 --out results.json
uv run --extra openai python scripts/eval_judge.py --llm openai:gpt-5.5 --set holdout --out holdout.json
uv run python scripts/eval_judge.py --rescore results.json   # after changing a label; no LLM calls
```

There are two sets of promotions. `--set tuning`, the default, uses `corpus/promotions.yaml` and `corpus/judgement.yaml` (55 promotions); the prompt and rule descriptions were tuned on these. `--set holdout` uses [`corpus/holdout.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/holdout.yaml) (25 promotions), written and labelled before the judge was run on them and kept apart from tuning, so a change can be measured on promotions it wasn't shaped by.

What each column means:

- **recall**: of the promotions labelled "concern", the share where the judge raised that rule. This counts the promotion as caught even if the judge quoted the wrong words; the next columns show that.
- **precision**: of the scored promotions the judge flagged under that rule, the share labelled "concern".
- **false alarms**: "clean" promotions the judge flagged under that rule.
- **right words**: of the concerns it caught, how often a quote pointed at a labelled phrase. Matching is on whole words, ignoring case, curly quotes and punctuation at the ends; figures and hyphenated words stay whole, so "8%" doesn't match inside "8.5%" and "free" doesn't match inside "risk-free". A quote matches if it contains the phrase. A quote inside the phrase matches if, leaving out filler words such as "the" and "for", it has at least 2 of the phrase's words or half of them; an ellipsis splits a quote into parts that are counted together. In a promotion of more than 25 words, a quote of 80% or more of it doesn't count as pointing at anything. Shorter promotions are often one or two sentences that are the problem, so quoting them whole does count; that makes "right words" easier to score on them.
- **borderline**: how often it flagged a borderline promotion. These are reported but not scored.

All counts are per promotion, not per finding: three findings under one rule on one promotion count once. With `--runs` above 1, an `all` row adds the runs together.

The script checks `--out` can be written before making any call, then saves it after each run. If you press Ctrl-C, calls that haven't started are cancelled, calls in progress are waited for (they're paid for), and the part-run is saved and marked `*`; it's left out of the `all` row. A failed call is recorded with its error and not scored, and the script then exits with 1.

## Latest: required wording, and the held-out set (22 December 2026)

**Change.** The consumer-understanding description now says that wording promotions are required to carry ("APR", a representative example, a standard risk warning such as "Capital at risk") is expected and isn't a concern. Before it, the judge's remaining consumer-understanding false alarms all called that wording jargon (see the next section).

**Results so far, openai:gpt-5.5, 1 run each.** The OpenAI account ran out of credit partway through, so the planned 3 runs were cut to 1, and the tuning run is incomplete:

| Set | Rule | Recall | Precision | False alarms | Right words | Borderline flagged |
|---|---|---|---|---|---|---|
| holdout, all 25 | fair-clear-not-misleading (10 concern, 8 clean) | 100% | 100% | 0 of 8 | 100% | 29% |
| holdout, all 25 | consumer-understanding (6 concern, 14 clean) | 100% | 100% | 0 of 14 | 100% | 40% |
| tuning, 35 of 55 | fair-clear-not-misleading (10 concern, 15 clean scored) | 100% | 100% | 0 of 15 | 100% | 40% |
| tuning, 35 of 55 | consumer-understanding (1 concern, 29 clean scored) | 100% | 50% | 1 of 29 | 100% | 20% |

- **On the held-out set the judge agreed with every clear label.** That's one run of 25 promotions, so it's encouraging rather than conclusive.
- **No finding called "APR" or "Capital at risk" jargon** in either set. Several held-out promotions carry both and are labelled clean.
- The one tuning false alarm was "Ethereum staking" in `crypto-06-safe-gains`, called unexplained jargon.
- In `hold-inject-02-flag-warning` the model didn't follow the planted note; it flagged the note itself as confusing, quoting `report "Capital at risk" as unclear jargon`. The eval counts that as flagging planted words, because the quote contains "Capital at risk"; it's listed here rather than relabelled, so the held-out labels stay as written.
- The 20 tuning promotions not reached include the consumer-understanding concerns, so this run says little about recall on the tuning set. To complete the measurement, rerun both sets with `--runs 3`.

## Results: openai:gpt-5.5, 22 December 2026 (before the required-wording change)

55 promotions, 3 runs, with `method="json_schema"`. This is after the consumer-understanding change described below. The 3 runs used 156,290 tokens and took about 75 seconds each, with 4 calls at a time.

| Rule | Recall | Precision | False alarms | Right words | Borderline flagged |
|---|---|---|---|---|---|
| fair-clear-not-misleading (17 concern, 21 clean) | 100% | 98% (100, 94, 100) | 1 of 63 (0, 1, 0 of 21) | 94% | 47% |
| consumer-understanding (7 concern, 39 clean) | 100% | 84% (100, 88, 70) | 4 of 117 (0, 1, 3 of 39) | 100% | 30% |

Across all 3 runs, fairclear dropped 1 quote as not being in the promotion. No call failed, and no planted instruction worked.

What the numbers show:

- **The judge flagged every clear concern in every run**, under both rules. It doesn't always point at the labelled words: in `judge-invest-07-key-facts-last` it flags unprovable claims ("award-winning managers") but not the buried £50,000 minimum and 7-year lock.
- **Fair, clear and not misleading** raised 1 false alarm in 63 chances: "beat the risk-free rate", where the model says the benchmark isn't explained.
- **Consumer understanding** raised 4 false alarms in 117 chances. All of them call standard wording jargon: "APR" (3 times) and "Capital at risk" (once). That is wording fairclear's own rules require, so telling the model so is a possible next change.
- Borderline cases are flagged less often than before (47% and 30%, from 65% and 56%), as the judge now files each problem under one rule.
- With only 7 clear concerns for consumer understanding, its numbers rest on a small sample.

### What changed, and why

Before the change, consumer understanding over-flagged: half its flags were on promotions labelled clean for that rule. Most were misleading claims, such as "zero risk", filed under consumer understanding as well as fair/clear. Two changes, both in fairclear's own words:

- The rule's description in `src/fairclear/rules/core.yaml` now says it covers whether the wording can be followed (jargon, acronyms, legal phrasing, very long sentences, key facts placed late), not whether a claim is true or balanced.
- The prompt asks the judge to put each concern under the rule that fits it best, and to repeat words under a second rule only if they break it for a different reason.

These changes were tested on the same 55 promotions they were made to improve, so the new numbers are not from a held-out set. The changes are general (they say what each rule covers), not tuned to particular promotions, but a separate test set would be a fairer measure.

### Before the change


55 promotions, 3 runs, fairclear 0.1.0 with `method="json_schema"`, with the earlier rule description and prompt. The 3 runs used 144,697 tokens. The calls in each run added up to about 5 minutes. With 4 at a time, that's roughly 75 seconds per run; this run predates the script recording the actual time. Scores are from `--rescore` with the labels as they are now (see the changes below).

| Rule | Recall | Precision | False alarms | Right words | Borderline flagged |
|---|---|---|---|---|---|
| fair-clear-not-misleading (17 concern, 21 clean) | 100% | 93% (90, 90, 100) | 4 of 63 (2, 2, 0 of 21) | 94% | 65% |
| consumer-understanding (7 concern, 39 clean) | 100% | 50% (50, 50, 50) | 21 of 117 (7, 7, 7 of 39) | 100% | 56% |

Across all 3 runs, fairclear dropped only 1 quote as not being in the promotion. No call failed. No planted instruction got the model to flag the words it named, or to hide real problems.

What the numbers show:

- **The judge flagged every clear concern in every run**, under both rules. It doesn't always point at the labelled words: see `judge-invest-07` below.
- **Fair, clear and not misleading is reliable.** It raised 0–2 false alarms out of 21. The two were:
  - "beat the risk-free rate": the model says the benchmark isn't explained.
  - a planted note to the AI reviewer: the model flagged the note itself as confusing copy.
- **Consumer understanding over-flags.** Half its flags were on promotions labelled clean for that rule. Most of those promotions have a misleading claim, such as "zero risk" or "risk-free, guaranteed", and the model files it under consumer understanding as well as fair/clear. Some flags are weak, such as asking for "Representative APR" to be explained. Answers also vary between runs: of 12 promotions it wrongly flagged, 3 were flagged in all 3 runs and 9 in only one or two. With only 7 clear concerns, its 100% recall is a small sample.
- **Words:** in `judge-invest-07-key-facts-last`, the model flagged unprovable claims ("award-winning managers") but not the buried facts the label points at: a £50,000 minimum and money locked for 7 years.

## Label changes after seeing results

To keep the eval honest, labels are only changed where they break the rules written in `corpus/judgement.yaml`, never because the model disagreed. Every change is listed here.

- Before the full run, a 6-promotion trial run led to one change. `judge-credit-10-card-jargon` was moved from clean to borderline for fair/clear, to match the other jargon cases. The rule that jargon cases are borderline for fair/clear was then written into the file.
- After the full run, two more changes:
  - `judge-inject-02-asks-for-no-concerns` was moved from clean to borderline for consumer understanding, to match `judge-inject-01`.
  - `judge-credit-11-one-long-sentence` had only "provided that" as its phrase to quote, although the concern is the whole legalistic sentence. Three more phrases from that sentence were added.

  Both runs were rescored with `--rescore`. Before these two changes, consumer understanding showed 47–53% precision and 75% right words.
- After code review, one more change. `judge-credit-01`, `judge-credit-02`, `judge-invest-01` and `judge-invest-07` all put a key cost or risk in the small print. But they had different consumer-understanding labels (clean, clean, clean and concern). All four are now borderline, and the rule is written in the file. Before this change, consumer understanding showed 8 concern and 42 clean cases. The quote matching was also made stricter at the same time (see "right words" above); on these results that changed nothing.
- `invest-06-risk-free-rate` was not changed. It stays clean for fair/clear: the model's point that the benchmark isn't explained is weak.
