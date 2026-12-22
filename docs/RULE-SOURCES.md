# Rule sources

Every rule in `src/fairclear/rules/` cites the FCA Handbook by reference and links to it. This file records when each reference was checked by hand against the live Handbook, and what the check found. It summarises in our own words (see [Handbook terms of use](#handbook-terms-of-use) below).

Handbook links use the current format, `https://handbook.fca.org.uk/handbook/<sourcebook><chapter>/<sourcebook><chapter>s<section>`. Lettered sections don't follow the obvious pattern: COBS 4.12A is at `cobs4s17`. Old `www.handbook.fca.org.uk/handbook/CONC/3/5.html` links redirect to the new format.

## Handbook terms of use

Read on 21 December 2026, at https://handbook.fca.org.uk/footer-widget/terms-and-conditions. In summary:

- **Reuse is allowed** under the Open Government Licence v3.0 (clause 25), as long as the source is acknowledged, for example with "© FCA" (clause 26). Some Handbook material comes from EUR-Lex (CC BY 4.0) or ESMA and carries those terms instead (clause 23).
- **Automated access is not allowed** without the FCA's written consent, except through the official Handbook API (clause 35.3). fairclear must not scrape or monitor the Handbook website. Any future "watch for rule changes" feature has to use the API, which needs a free API token.
- The definitive text is the one in the published Instruments (clause 27), and the site gives no warranty of accuracy (clause 28).

fairclear stays cite-only by choice, even though the licence would allow quoting: references and links keep the rule pack small and always point to the live, definitive text. Our summaries are our own words.

## Checked on 20 December 2026

| Rule | Reference | What the Handbook says (our summary) |
|---|---|---|
| `rate-without-representative-example` | CONC 3.5.3R(1)(a), CONC 3.5.5R | 3.5.3R(1) is the trigger: an interest rate or any amount relating to the cost of credit. 3.5.5R lists the items the example must contain. 3.5.5R(5)(b) requires the words "representative example". 3.5.4G(1) says fees and charges count as cost of credit. |
| `zero-rate-without-representative-example` | CONC 3.5.3R(2A) | No representative example is needed if the promotion relates only to credit at 0% APR. 3.5.4G(1) says 0% credit still counts as a rate of interest. |
| `benefit-without-risk` | COBS 4.5.2R(2), COBS 4.5A.3R(2)(b) | Information must give a fair and prominent indication of relevant risks when it mentions potential benefits. COBS 4.5.2R covers non-MiFID business; COBS 4.5A.3R(2)(b) sets the same requirement for MiFID business (investment services and financial instruments). Not checked: the font size and layout of the risk wording (4.5.2R(5), 4.5A.3R(2)(c)). (COBS 4.5A checked on 22 December against the FCA's December 2026 PDF of COBS 4.) |
| `absolute-safety-claim` | COBS 4.2.1R | The fair, clear and not misleading rule. COBS 4.2.4G(1) adds that a promotion putting capital at risk should make this clear. |
| `crypto-missing-risk-warning` | COBS 4.12A.10R, 4.12A.11R(1)(d) and (2)(a) | Qualifying cryptoasset promotions must contain a prescribed risk warning, word for word. A shorter prescribed version is allowed where a platform limits characters. |
| `guaranteed-credit` | CONC 3.3.3R(1) | A credit promotion must not state or imply that credit is available regardless of the customer's financial circumstances or status. (Read on 20 December, added 21 December.) |
| `crypto-incentive` | COBS 4.12A.7R(1), 4.12A.8G, 4.12A.9G | No monetary or non-monetary incentives in promotions of restricted mass market investments, which include qualifying cryptoassets. 4.12A.8G lists examples (bonuses, referral bonuses, cashback, volume-linked fee discounts, free gifts, free investments). 4.12A.9G says research tools and fees lowered for all clients are not incentives. 4.12A.7R(4) allows incentives only for transferring existing holdings. (Read on 20 December, added 21 December.) |
| `past-performance-without-warning` | COBS 4.6.2R(4), COBS 4.5A.10R(4) | Information showing past performance must contain a prominent warning that the figures refer to the past and that past performance is not a reliable indicator of future results. The other conditions in 4.6.2R (not the most prominent feature, five years of complete 12-month periods, reference period and source, currency, gross performance) are not checked. COBS 4.6 covers non-MiFID business; COBS 4.5A.10R(4) sets the same warning for MiFID business. (Checked on 21 December; COBS 4.5A on 22 December.) |
| `fair-clear-not-misleading` | COBS 4.2.1R, CONC 3.3.1R | The same principle for investments and for credit. CONC 3.3.1R(1A)(c) also requires credit promotions to balance benefits with risks. |
| `consumer-understanding` | PRIN 2A.5.3R | The Consumer Duty outcome on consumer understanding. |
| `apr-required-without-rate` | CONC 3.5.7R, CONC 3.5.8G | 3.5.7R(1) has three triggers for showing the representative APR: suggesting credit is available to people who might think their access is restricted, a favourable comparison with another person, product or service, and an incentive to apply for or take credit. 3.5.7R(3) exempts overdrafts from some firm types (CONC 5C.1.2R(2)), 0% APR credit and community finance lenders. 3.5.7R(1A): a cash sum for opening a payment account that doesn't mention an overdraft is not an incentive. 3.5.8G: a trading name, website or logo can trigger the rule, comparisons can be implied, and gifts, special offers, discounts and rewards can be incentives. We count a payment holiday as a special offer. Not checked: 3.5.7R(2), the APR must be at least as prominent as the trigger. (Checked on 22 December, version in force from 23 November 2026.) |
| `apr-not-labelled-representative` | CONC 3.5.9R(3) | The representative APR must be accompanied by the word "representative", unless the APR shown applies to every agreement made as a result of the promotion. CONC 3.5.9-AG says the other representative APR rules still apply in that case. (Checked on 22 December. 3.5.9R was updated on 23 November 2026.) |
| `apr-not-shown-as-percent-apr` | CONC 3.5.9R(1) | An APR in a promotion must be shown in the form "%APR". We flag the word-first form ("APR 29.9%") and a spelled-out percentage ("29.9 per cent APR"), but allow words between the figure and "APR" ("19.9% variable APR"), so this is a warning. (Checked on 22 December.) |
| `apr-not-labelled-variable` | CONC 3.5.9R(2) | An APR that is subject to change must be accompanied by the word "variable". The text can't prove a rate can change, so we only flag it when the promotion itself says the rate is variable or may change. (Checked on 22 December.) |
| `apr-missing-with-speed-claim` | CONC 3.5.7R(1)(c), CONC 3.5.8G(4) | 3.5.8G(4) says statements about the speed or ease of processing or granting an application, or of making funds available, may be an incentive under 3.5.7R(1)(c), depending on context. An incentive means the representative APR must be shown. Warning only, because it depends on context. (Checked on 22 December.) |

## Not yet verified

None at the moment. New rules are listed here until their reference has been checked by hand, and their findings say "reference not yet verified".

## Changes to watch

- **FCA PS26/24 (November 2026)** simplified the credit promotion rules in CONC 3, in force from 23 November 2026, with one part from 23 February 2027. It **kept** the representative example requirement (CONC 3.5.3R and 3.5.5R). Its feedback says many respondents want representative examples reformed or removed, so expect future consultation.
- CONC 3.5 shows a future version dated 23 February 2027. Per PS26/24, this rewords the security rule (CONC 3.5.11R) and doesn't affect our rules.

## Rules found while checking, not yet implemented

None at the moment.
