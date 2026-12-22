# Roadmap

## Milestone 1: useful CLI (done)

- [x] Rule-pack format: cite-only, validated with Pydantic
- [x] Detector engine and CLI with exit codes and JSON output
- [x] First detectors: representative example (with a separate check for 0% offers), benefits without risks, absolute safety claims, crypto risk warning
- [x] Check every rule reference and Handbook link by hand, then set `verified: true` (see [RULE-SOURCES.md](RULE-SOURCES.md))
- [x] Read the FCA Handbook Terms and Conditions and record what they allow (Open Government Licence; no scraping except through the API)
- [x] About 15 rules across credit, investments and crypto, each with passing and failing examples (15)
- [x] Check the MiFID parallel to COBS 4.5.2R(2) (COBS 4.5A)
- [x] A corpus of sample promotions written by us for tests, not copied from real firms (27)
- [x] Choose a licence (MIT)
- [x] Publish v0.1.0 to PyPI as an early alpha

## Rule coverage

fairclear does not aim to cover every FCA rule. Some rules can't be checked from the text of a promotion alone (they depend on the firm, the audience or the customer journey), and the rules change often. The goal is to cover the most common promotion problems in credit, investment and crypto ads well, with few false alarms, and to make adding a rule easy.

### Rule backlog

Candidates for later releases. None of these are checked against the Handbook yet: each needs its reference verified by hand before it is added (see [RULE-SOURCES.md](RULE-SOURCES.md)).

- Credit: risk warning and debt-advice signpost for high-cost short-term credit
- Credit: secured credit must say security is required and what it is (CONC 3.5.11R)
- Credit: credit brokers must say they are a broker, not a lender, and disclose fees
- Credit: debt solution promotions
- Credit: buy now, pay later promotions
- Investments: the other past performance conditions (period shown, source, prominence)
- Investments: future and simulated past performance
- Investments: risk warnings for other high-risk investments (peer-to-peer lending, mini-bonds, some crowdfunding)
- Investments: tax treatment depends on personal circumstances and may change
- Investments: no use of the FCA's or PRA's name in a way that suggests endorsement
- Investments: risk warning for funds investing in inherently illiquid assets
- New regimes: mortgages (MCOB 3A), banking and savings (BCOBS), insurance (ICOBS)

## Milestone 2: LLM judgement rules (done)

- [x] Run `judgement` rules through an LLM with structured output (Pydantic)
- [x] Each finding cites a rule and quotes the exact span. Suggested rewrites are optional.
- [x] Provider-agnostic, through LangChain, with fakes and recorded answers for tests
- [x] `--llm provider:model` in the CLI (OpenAI, Anthropic, Google, Groq, Mistral, Ollama)
- [x] Providers other than OpenAI work through LangChain; only OpenAI has been tried with real calls
- [x] Measure the judge against the labelled corpus ([results](EVAL.md))
- [x] Cut false alarms from the consumer-understanding rule (precision 50% to 84%; see [results](EVAL.md))

Follow-ups, not blocking:

- [ ] Stop consumer understanding calling required wording ("APR", "Capital at risk") jargon
- [ ] A held-out set of labelled promotions, to measure prompt changes fairly
- [ ] Real calls to Anthropic, Google, Groq, Mistral and Ollama

## Milestone 3: where people write copy (current)

- [ ] MCP server: `check_promotion` and `list_rules` tools for Claude, Cursor and others
- [ ] GitHub Action: check copy files in pull requests
- [ ] Next.js playground: paste copy, see findings highlighted inline

## Milestone 4: publish

- [ ] Publish 1.0.0 to PyPI, once milestones 1 to 3 are done
- [ ] Publish to the MCP Registry
- [ ] Docs site, and a contributing guide for adding rules
