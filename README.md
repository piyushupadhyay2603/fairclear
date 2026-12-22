# fairclear

Check UK financial promotions against FCA rules before they go live.

fairclear reads marketing copy, such as an ad, an app screen, an email or a landing page, and flags likely problems with the FCA's financial promotion rules. Each finding names the rule, quotes the words that triggered it, and links to the official FCA Handbook.

```console
$ echo "Borrow up to £5,000 at 9.9% APR representative." | fairclear check - --regime credit
[breach] Interest rate or cost of credit shown without a representative example (CONC 3.5.3R(1)(a), CONC 3.5.5R)
    "Borrow up to £5,000 at 9.9% APR representative."
    A credit promotion that mentions an interest rate or any amount relating to the cost of credit (including fees) must include a representative example. The example is labelled with the words "representative example" and sets out its required items together, such as the rate, the representative APR, the amount of credit, the duration, the total amount payable and the repayments.
    https://handbook.fca.org.uk/handbook/conc3/conc3s5
Not checked yet (needs an LLM): fair-clear-not-misleading, consumer-understanding
```

> **Not legal advice.** fairclear is a first-pass check to help people who write and review financial promotions. It does not replace a compliance review, and passing its checks does not mean a promotion is compliant. It is not affiliated with or endorsed by the Financial Conduct Authority. The FCA Handbook is the definitive source for the rules.

## Install

fairclear is an early alpha (v0.1.0). Expect the rules and output to change before 1.0 (see the [roadmap](https://github.com/piyushupadhyay2603/fairclear/blob/main/docs/ROADMAP.md)).

```console
pip install fairclear
```

or, with [uv](https://docs.astral.sh/uv/):

```console
uv tool install fairclear
```

## Usage

```console
fairclear check FILE --regime credit|investment|crypto [--regime ...] [--json]
```

- Pass `-` as the file to read from stdin.
- `--json` prints a machine-readable report.
- Exit codes: `0` means no breach was found, `1` means at least one finding has severity `breach` (so you can fail a CI build), and `2` means fairclear couldn't run, for example because the file is missing or isn't UTF-8 text.

## How rules work

Rules live in [`src/fairclear/rules/`](https://github.com/piyushupadhyay2603/fairclear/tree/main/src/fairclear/rules) as YAML. There are two kinds:

- **detector**: a deterministic check in Python, for mechanical requirements. Example: "an interest rate is shown, so is there a representative example?"
- **judgement**: a check that needs reading in context, such as overall balance or whether the language is plain. An LLM will run these. They are listed as "not checked" until it does.

Each rule cites the Handbook by reference and links to it. **The rule pack does not contain FCA Handbook text.** Summaries are written in our own words, and links always point to the live, definitive text. (The Handbook can be reused under the Open Government Licence; see [docs/RULE-SOURCES.md](https://github.com/piyushupadhyay2603/fairclear/blob/main/docs/RULE-SOURCES.md#handbook-terms-of-use).) `verified: true` means the reference and link were checked by hand against the live Handbook. [docs/RULE-SOURCES.md](https://github.com/piyushupadhyay2603/fairclear/blob/main/docs/RULE-SOURCES.md) records when, and what each rule is based on. Findings from a rule that isn't verified yet say "reference not yet verified".

## Sample promotions

[`corpus/promotions.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/promotions.yaml) holds 27 made-up promotions across credit, investments and crypto, written for fairclear (no real firm's copy). Each is labelled with the rules a careful reviewer would expect to fire, and the test suite checks fairclear against them. Today fairclear agrees on 25 of 27. The 2 known gaps are both false alarms: a warning about other firms' "guaranteed approval" ads, and the finance term "risk-free rate".

[`tests/data/stress.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/tests/data/stress.yaml) is a larger stress set: over 200 cases written to break the rules (standard wording, patterns from published FCA and ASA cases, denials, keywords used in another sense, numbers, formatting), checked in both directions for every automatic rule. The tests also run each case through rewordings that must not change the answer (capitals, curly quotes, non-breaking spaces, line endings), try odd inputs, and check that long inputs can't make the patterns hang. Known gaps are marked in the file.

## Known limitations

The automatic checks match patterns in text. They don't understand it. They will miss some problems and flag some copy that is fine, for example:

- Rhetoric and warnings about other people's claims ("don't fall for ads promising guaranteed approval", "don't believe anyone who says it's risk-free"). Simple denials such as "not a risk-free investment" or "we don't offer sign-up bonuses or cashback" are handled.
- Keywords used in another sense ("return policy", "profits of the company")
- Crypto promotions that only name a less common coin, or use a ticker that is also an English word (SOL, ADA, DOT), which the keyword list leaves out on purpose
- Rules not implemented yet, such as unrealistic promises ("turn £100 into £10k")
- Past performance: only the warning is checked, not the period covered, the source or prominence
- Unusual look-alike characters beyond the common ones (curly quotes, unicode dashes, non-breaking and zero-width spaces, soft hyphens are handled)
- Whether a representative example is complete and prominent, beyond its main parts being present
- Anything that depends on layout, images or prominence

The LLM judgement rules (see the roadmap) are meant to cover these. Treat every finding as something to look at, not a verdict.

## Licence

MIT. See [LICENSE](https://github.com/piyushupadhyay2603/fairclear/blob/main/LICENSE). This covers fairclear's own code and text. The FCA Handbook is not included. Handbook references are © FCA.

## Status

Early. See [docs/ROADMAP.md](https://github.com/piyushupadhyay2603/fairclear/blob/main/docs/ROADMAP.md).
