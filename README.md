# fairclear

Check UK financial promotions against FCA rules before they go live.

<!-- --8<-- [start:intro] -->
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
<!-- --8<-- [end:intro] -->

## Why not just ask an LLM?

<!-- --8<-- [start:why] -->
fairclear combines an LLM's judgement with fixed, tested rules, to give you what an LLM call alone can't:

- **The same answer every time.** The same copy always gets the same findings, so "did this pass?" has one answer. Ask an LLM twice and the list can change.
- **It can stop a bad promotion going live.** It fails a build or a pull request automatically, on every change, without anyone remembering to ask.
- **Easy to add to any CI.** It's one command with standard exit codes and JSON output, so it fits GitHub Actions, GitLab CI, Jenkins or any other pipeline. On GitHub, a ready-made [Action](https://piyushupadhyay2603.github.io/fairclear/github-action/) also marks each problem on its line in the pull request.
- **References you can trust.** Every rule cites the FCA Handbook, and each reference was checked by hand against the live text. LLMs can misremember or invent rule numbers.
- **Tested, with known limits.** The automatic checks are tested against cases written to break them, and the LLM judgement rules are measured against labelled promotions, so you can see where fairclear is right and where it falls short.
- **Private, fast and free.** The automatic checks run on your own machine in milliseconds, at no cost per check. No copy is sent anywhere unless you choose an LLM with `--llm`.

The two work best together: fairclear is a dependable floor of checks that must never be missed, and an LLM adds judgement on top. fairclear supports both ways round. `--llm` adds an LLM's judgement to fairclear's checks, and the [MCP server](https://piyushupadhyay2603.github.io/fairclear/mcp/) lets an assistant such as Claude call fairclear, so its answer rests on verified rules rather than memory.
<!-- --8<-- [end:why] -->

## Install

<!-- --8<-- [start:install] -->
fairclear is an early alpha (v0.1.0). Expect the rules and output to change before 1.0 (see the [roadmap](https://piyushupadhyay2603.github.io/fairclear/ROADMAP/)).

```console
pip install fairclear
```

or, with [uv](https://docs.astral.sh/uv/):

```console
uv tool install fairclear
```

**Not yet on PyPI:** the release there (0.1.0) has the automatic checks only. The LLM judge (`--llm`) and the MCP server come in the next release. Until then, install from GitHub, naming the extras you need:

```console
pip install "fairclear[openai,mcp] @ git+https://github.com/piyushupadhyay2603/fairclear"
```
<!-- --8<-- [end:install] -->

## Usage

<!-- --8<-- [start:usage] -->
```console
fairclear check FILE --regime credit|investment|crypto [--regime ...] [--format text|json|github] [--fail-on breach|warning|info|never] [--llm PROVIDER:MODEL]
```

- Pass `-` as the file to read from stdin.
- `--format json` (or `--json`) prints a machine-readable report; `--format github` prints GitHub Actions annotations.
- `--fail-on` sets which findings make the exit code `1`: `breach` (the default), `warning`, `info` (any finding) or `never`.
- `--llm` also runs the judgement rules through an LLM (see "Checking the judgement rules with an LLM").
- Exit codes: `0` means nothing failed, `1` means at least one finding is as severe as `--fail-on` (by default, a `breach`; so you can fail a CI build), and `2` means fairclear couldn't run, for example because the file is missing or isn't UTF-8 text, or the LLM check failed.
<!-- --8<-- [end:usage] -->

## Use it from Claude, Cursor and other AI assistants (MCP)

<!-- --8<-- [start:mcp] -->
fairclear includes an [MCP](https://modelcontextprotocol.io) server, so an AI assistant can check copy for you: ask "is this ad OK to publish?" and it calls fairclear. Your assistant's app starts the server on your own machine; nothing is hosted, and the promotion text isn't sent anywhere by fairclear. It isn't on PyPI yet (see Install); until it is, use `"fairclear[mcp] @ git+https://github.com/piyushupadhyay2603/fairclear"` in place of `"fairclear[mcp]"` below.

It has two tools:

- `check_promotion(text, regimes)`: runs the automatic checks, with each finding's severity, the words that caused it and the Handbook reference. The judgement rules aren't run, and are listed under `not_checked` for the assistant or a human reviewer to weigh.
- `list_rules(regime)`: lists what fairclear checks.

The commands below use [uv](https://docs.astral.sh/uv/)'s `uvx`, which downloads fairclear the first time and reuses that copy; to move to a newer release, run `uv cache clean fairclear`. With pip instead, run `pip install "fairclear[mcp]"` and use `fairclear-mcp` as the command.

**Claude Code:**

```console
claude mcp add fairclear -- uvx --from "fairclear[mcp]" fairclear-mcp
```

**Claude Desktop, one click:** download `fairclear-<version>.mcpb` from the [latest release](https://github.com/piyushupadhyay2603/fairclear/releases/latest) and open it, or drag it into Claude Desktop's Settings > Extensions. Claude Desktop installs Python and fairclear's dependencies itself, so the first start needs an internet connection. The first release with a bundle is the next one (1.0.0); until then, use the settings file below.

**Claude Desktop, Cursor and others** that use an `mcpServers` settings file (for Claude Desktop, Settings > Developer > Edit Config; for Cursor, `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "fairclear": {
      "command": "uvx",
      "args": ["--from", "fairclear[mcp]", "fairclear-mcp"]
    }
  }
}
```
<!-- --8<-- [end:mcp] -->

## Check copy in pull requests (GitHub Action)

<!-- --8<-- [start:action] -->
If your website or app copy lives in a GitHub repository, fairclear can check it in every pull request. Findings appear as annotations on the lines that caused them, and a summary table lists each file:

```yaml
# .github/workflows/fairclear.yml
name: fairclear
on: pull_request
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: piyushupadhyay2603/fairclear@main
        with:
          files: |
            content/**/*.md
            src/copy/*.txt
          regimes: credit
```

- `files`: glob patterns, one per line, relative to the repository root. `**` matches any folders, so `content/**/*.md` finds Markdown files at any depth; a folder name on its own matches nothing. Patterns follow Python's glob rules and are case-sensitive. Symlinked folders inside the repository are followed; anything outside it (through a symlink or `..`), link loops and `.git` are skipped, with a warning.
- `regimes`: `credit`, `investment` and/or `crypto`.
- `fail-on`: fail the check on a `breach` (the default), a `warning`, any finding (`info`) or `never`.
- `llm`: also run the judgement rules, as `provider:model`. Pass the key from a repository secret, for example `env: OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}` on the same step. Each file is then sent to that provider. Use it with `on: pull_request`, not `pull_request_target`, so copy from other people's forks never runs with your key.

The action checks each file's whole text, as written. Markup inside a phrase (an HTML tag or entity, Markdown emphasis, a JSON escape) can hide the phrase from the checks, so keep copy as plain as the format allows. It installs fairclear from the action's own copy, so pin a release tag or commit instead of `@main` once one exists.

The CLI can do the same anywhere: `--format github` prints findings as GitHub annotations, and `--fail-on` sets which severity fails the run.
<!-- --8<-- [end:action] -->

## Checking the judgement rules with an LLM

<!-- --8<-- [start:llm] -->
Some rules need reading in context, such as whether the overall impression is fair or the language is plain. With `--llm`, fairclear sends the promotion to a model you choose, using your own account:

```console
pip install "fairclear[openai]"
export OPENAI_API_KEY=...
fairclear check promo.txt --regime credit --llm openai:gpt-5.5
```

| Provider | Install | Credentials | Example |
|---|---|---|---|
| OpenAI | `fairclear[openai]` | `OPENAI_API_KEY` | `openai:gpt-5.5` |
| Anthropic | `fairclear[anthropic]` | `ANTHROPIC_API_KEY` | `anthropic:claude-opus-5-5` |
| Google | `fairclear[google]` | `GOOGLE_API_KEY` | `google:gemini-pro-latest` |
| Groq | `fairclear[groq]` | `GROQ_API_KEY` | `groq:openai/gpt-oss-120b` |
| Mistral | `fairclear[mistral]` | `MISTRAL_API_KEY` | `mistral:mistral-large-latest` |
| Ollama (local) | `fairclear[ollama]` | none | `ollama:llama3.2` |

Each provider is a [LangChain](https://python.langchain.com/) chat model, asked for structured output. Choose a model that supports structured output (JSON schema); with some providers, Groq for one, other models fail. fairclear never stores keys, and sends nothing anywhere unless you pass `--llm`.

What to expect:

- LLM findings are marked `[LLM]`, are at most a `warning`, and never fail a build on their own. They quote the promotion's exact words, and may suggest a rewrite.
- fairclear checks every quote against the promotion. If the model quotes words that aren't there, or names a rule it wasn't asked about, the finding is dropped and the report says so.
- Text inside the promotion that tries to give the model instructions is treated as part of the promotion. It can't hide real problems, but the model may report it, or something it says, as a concern of its own.
- If the LLM call fails, fairclear still prints the automatic checks, then reports the error and exits with `2`.
- How often it agrees with labelled examples is measured in [How well the LLM judge agrees](https://piyushupadhyay2603.github.io/fairclear/EVAL/). In short: with `openai:gpt-5.5` it flagged every clearly labelled problem (though not always quoting the key words), with 1 false alarm in 63 for fair/clear and 4 in 117 for consumer understanding. On a separate held-out set of 25 promotions it agreed with every clear label. The labels are by developers, not compliance professionals, and the sample is small.

In Python, pass any LangChain chat model:

```python
from langchain_openai import ChatOpenAI
from fairclear import LangChainJudge, check

report = check(text, ["credit"], judge=LangChainJudge(ChatOpenAI(model="gpt-5.5")))
```

In `--json` output, LLM findings have `"source": "llm"`, an `explanation` and an optional `suggested_rewrite`. `judged` lists the rules the LLM checked, and `rejected` lists the findings fairclear dropped, with the reason.
<!-- --8<-- [end:llm] -->

## How rules work

<!-- --8<-- [start:rules] -->
Rules live in [`src/fairclear/rules/`](https://github.com/piyushupadhyay2603/fairclear/tree/main/src/fairclear/rules) as YAML. There are two kinds:

- **detector**: a deterministic check in Python, for mechanical requirements. Example: "an interest rate is shown, so is there a representative example?"
- **judgement**: a check that needs reading in context, such as overall balance or whether the language is plain. An LLM runs these when you pass `--llm`. Otherwise they are listed as "not checked".

Each rule cites the Handbook by reference and links to it. **The rule pack does not contain FCA Handbook text.** Summaries are written in our own words, and links always point to the live, definitive text. (The Handbook can be reused under the Open Government Licence; see [Rule sources](https://piyushupadhyay2603.github.io/fairclear/RULE-SOURCES/#handbook-terms-of-use).) `verified: true` means the reference and link were checked by hand against the live Handbook. [Rule sources](https://piyushupadhyay2603.github.io/fairclear/RULE-SOURCES/) records when, and what each rule is based on. Findings from a rule that isn't verified yet say "reference not yet verified".
<!-- --8<-- [end:rules] -->

## Sample promotions

<!-- --8<-- [start:samples] -->
[`corpus/promotions.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/promotions.yaml) holds 27 made-up promotions across credit, investments and crypto, written for fairclear (no real firm's copy). Each is labelled with the rules a careful reviewer would expect to fire, and the test suite checks fairclear against them. [`corpus/judgement.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/judgement.yaml) adds 28 more for the LLM judgement rules; all 55 carry judgement labels, and [`corpus/holdout.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/corpus/holdout.yaml) keeps 25 apart for measuring changes fairly (see [How well the LLM judge agrees](https://piyushupadhyay2603.github.io/fairclear/EVAL/)). Today fairclear agrees on 25 of 27. The 2 known gaps are both false alarms: a warning about other firms' "guaranteed approval" ads, and the finance term "risk-free rate".

[`tests/data/stress.yaml`](https://github.com/piyushupadhyay2603/fairclear/blob/main/tests/data/stress.yaml) is a larger stress set: over 200 cases written to break the rules (standard wording, patterns from published FCA and ASA cases, denials, keywords used in another sense, numbers, formatting), checked in both directions for every automatic rule. The tests also run each case through rewordings that must not change the answer (capitals, curly quotes, non-breaking spaces, line endings), try odd inputs, and check that long inputs can't make the patterns hang. Known gaps are marked in the file.
<!-- --8<-- [end:samples] -->

## Known limitations

<!-- --8<-- [start:limitations] -->
The automatic checks match patterns in text. They don't understand it. They will miss some problems and flag some copy that is fine, for example:

- Rhetoric and warnings about other people's claims ("don't fall for ads promising guaranteed approval", "don't believe anyone who says it's risk-free"). Simple denials such as "not a risk-free investment" or "we don't offer sign-up bonuses or cashback" are handled.
- Keywords used in another sense ("return policy", "profits of the company")
- Crypto promotions that only name a less common coin, or use a ticker that is also an English word (SOL, ADA, DOT), which the keyword list leaves out on purpose
- Rules not implemented yet, such as unrealistic promises ("turn £100 into £10k")
- Past performance: only the warning is checked, not the period covered, the source or prominence
- Unusual look-alike characters beyond the common ones (curly quotes, unicode dashes, non-breaking and zero-width spaces, soft hyphens are handled)
- Whether a representative example is complete and prominent, beyond its main parts being present
- Anything that depends on layout, images or prominence

The LLM judgement rules (`--llm`) catch some of these, but they make mistakes too. Treat every finding as something to look at, not a verdict.
<!-- --8<-- [end:limitations] -->

## Licence

<!-- --8<-- [start:licence] -->
MIT. See [LICENSE](https://github.com/piyushupadhyay2603/fairclear/blob/main/LICENSE). This covers fairclear's own code and text. The FCA Handbook is not included. Handbook references are © FCA.
<!-- --8<-- [end:licence] -->

## Documentation and contributing

Full documentation, including every rule fairclear checks: https://piyushupadhyay2603.github.io/fairclear/

To add a rule or fix one, see [Contributing](https://piyushupadhyay2603.github.io/fairclear/contributing/). What's planned is in the [roadmap](https://piyushupadhyay2603.github.io/fairclear/ROADMAP/).
