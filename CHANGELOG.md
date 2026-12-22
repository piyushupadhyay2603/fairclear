# Changelog

fairclear follows [semantic versioning](https://semver.org). New rules come in minor releases, so copy that passes today may get a new finding in a later release.

## 1.0.0

The first stable release: everything from the alpha, plus an LLM judge, an MCP server, a GitHub Action and a Claude Desktop bundle.

### Added

- **LLM judgement** (`--llm provider:model`): the judgement rules (fair, clear and not misleading; consumer understanding) run through a model you choose: OpenAI, Anthropic, Google, Groq, Mistral or Ollama, through LangChain. Findings quote the promotion's exact words, are at most a warning, and quotes that aren't in the promotion are rejected.
- **MCP server** (`fairclear mcp`, or `fairclear-mcp` with the `mcp` extra): `check_promotion` and `list_rules` tools for Claude, Cursor and other AI assistants. Listed in the MCP Registry as `io.github.piyushupadhyay2603/fairclear`.
- **Claude Desktop bundle**: a one-click `.mcpb` file attached to each GitHub release.
- **GitHub Action**: checks copy files in pull requests and marks each finding on its line.
- **CLI**: `--format github` for GitHub Actions annotations, and `--fail-on breach|warning|info|never`. `--json` still works.
- Findings carry the line numbers of the words that caused them (`line`, `end_line` in JSON).
- A documentation site, with a rules reference generated from the rule pack, and a contributing guide.
- An evaluation of the LLM judge against labelled promotions, including a held-out set.

### Fixed

- Very long runs of digits could make the checks take minutes.

## 0.1.0

The first alpha: 13 automatic checks across credit, investment and crypto promotions, each citing a hand-checked FCA Handbook reference, with a command-line tool and JSON output.
