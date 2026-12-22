# Roadmap

## Milestone 1: useful CLI (current)

- [x] Rule-pack format: cite-only, validated with Pydantic
- [x] Detector engine and CLI with exit codes and JSON output
- [x] First detectors: representative example (with a separate check for 0% offers), benefits without risks, absolute safety claims, crypto risk warning
- [x] Check every rule reference and Handbook link by hand, then set `verified: true` (see [RULE-SOURCES.md](RULE-SOURCES.md))
- [x] Read the FCA Handbook Terms and Conditions and record what they allow (Open Government Licence; no scraping except through the API)
- [ ] About 15 rules across credit, investments and crypto, each with passing and failing examples (12 so far). Next candidates are listed in [RULE-SOURCES.md](RULE-SOURCES.md).
- [ ] Check the MiFID parallel to COBS 4.5.2R(2) (COBS 4.5A)
- [x] A corpus of sample promotions written by us for tests, not copied from real firms (24 to start)
- [x] Choose a licence (MIT)
- [ ] Publish v0.1.0 to PyPI (package built in `dist/`)

## Milestone 2: LLM judgement rules

- [ ] Run `judgement` rules through an LLM with structured output (Pydantic)
- [ ] Each finding cites a rule and quotes the exact span. Suggested rewrites are optional.
- [ ] Provider-agnostic, with a mock provider for tests
- [ ] Measure the judge against the labelled corpus

## Milestone 3: where people write copy

- [ ] MCP server: `check_promotion` and `list_rules` tools for Claude, Cursor and others
- [ ] GitHub Action: check copy files in pull requests
- [ ] Next.js playground: paste copy, see findings highlighted inline

## Milestone 4: publish

- [ ] Publish to the MCP Registry
- [ ] Docs site, and a contributing guide for adding rules
