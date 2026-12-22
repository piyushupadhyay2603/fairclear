# Scope and accuracy

fairclear checks a promotion in two layers. The automatic checks look for specific wording, the same way every time. The LLM judgement (`--llm`) reads the promotion as a whole. Some things still need a person, and this page says which.

## What the automatic checks cover

They run on every check, in milliseconds, and each finding quotes the words that caused it. See the [rules](rules.md) for every check, its severity and its Handbook reference.

- **Credit:** a rate or cost of credit without a representative example, an APR not labelled "representative" or "variable" when it should be, an APR missing where one is required (including next to speed or ease claims), and offers implying anyone will be accepted.
- **Investments:** benefits shown without the risks, past performance without the warning that it doesn't predict future results, and claims that an investment is guaranteed or risk-free.
- **Crypto:** the prescribed risk warning, incentives to invest, benefits shown without the risks, and guaranteed or risk-free claims.

They handle the usual ways copy is written: capitals, curly quotes, dashes, line breaks, invisible characters from a paste, and simple denials such as "not a risk-free investment".

## What the LLM judgement adds

With `--llm`, a model you choose also checks whether the promotion is fair, clear and not misleading overall, and whether a consumer could understand it. It can pick up what fixed wording checks can't, such as unrealistic promises ("turn £100 into £10k"), an unbalanced tone or jargon. Its findings quote the promotion's exact words, are at most a warning, and never fail a build on their own. How often it agrees with labelled examples is recorded in [How well the LLM judge agrees](EVAL.md).

## What needs a person

- Anything that depends on layout, images or how prominent something is.
- Whether a representative example is complete and prominent, beyond its main parts being present.
- For past performance, the period shown, the source and prominence (only the warning is checked).
- Whether the promotion has been approved by an authorised firm, and anything else that depends on the firm or the audience rather than the text.

## Reading the findings

- A finding is something to look at, not a verdict. The quoted words show why it was raised, so a false alarm is quick to dismiss.
- The automatic checks match wording rather than meaning. Copy that warns about other people's claims ("don't fall for ads promising guaranteed approval") or uses a keyword in another sense ("return policy") can be flagged even though it's fine.
- Crypto promotions are recognised by common coin names. Tickers that are also English words (SOL, ADA, DOT) are left out on purpose, so name the coin.
- Keep the copy as plain as the format allows. Markup inside a phrase, such as an HTML tag or Markdown emphasis, can hide it from the checks.

## What's planned

A dedicated check for unrealistic promises, the other past-performance conditions, and more rules for credit, investments and new regimes. See the [roadmap](ROADMAP.md#rule-backlog).

## Licence

--8<-- "README.md:licence"
