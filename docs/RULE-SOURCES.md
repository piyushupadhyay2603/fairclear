# Rule sources

Every rule in `src/fairclear/rules/` cites the FCA Handbook by reference and links to it. This file records when each reference was checked by hand against the live Handbook, and what the check found. It summarises in our own words, because the Handbook's reuse terms restrict copying.

Handbook links use the current format, `https://handbook.fca.org.uk/handbook/<sourcebook><chapter>/<sourcebook><chapter>s<section>`. Lettered sections don't follow the obvious pattern: COBS 4.12A is at `cobs4s17`. Old `www.handbook.fca.org.uk/handbook/CONC/3/5.html` links redirect to the new format.

## Checked on 20 December 2026

| Rule | Reference | What the Handbook says (our summary) |
|---|---|---|
| `rate-without-representative-example` | CONC 3.5.3R(1)(a), CONC 3.5.5R | 3.5.3R(1) is the trigger: an interest rate or any amount relating to the cost of credit. 3.5.5R lists the items the example must contain. 3.5.5R(5)(b) requires the words "representative example". 3.5.4G(1) says fees and charges count as cost of credit. |
| `zero-rate-without-representative-example` | CONC 3.5.3R(2A) | No representative example is needed if the promotion relates only to credit at 0% APR. 3.5.4G(1) says 0% credit still counts as a rate of interest. |
| `benefit-without-risk` | COBS 4.5.2R(2) | Information must give a fair and prominent indication of relevant risks when it mentions potential benefits. This covers non-MiFID business only. The MiFID parallel (COBS 4.5A) was not checked. |
| `absolute-safety-claim` | COBS 4.2.1R | The fair, clear and not misleading rule. COBS 4.2.4G(1) adds that a promotion putting capital at risk should make this clear. |
| `crypto-missing-risk-warning` | COBS 4.12A.10R, 4.12A.11R(1)(d) and (2)(a) | Qualifying cryptoasset promotions must contain a prescribed risk warning, word for word. A shorter prescribed version is allowed where a platform limits characters. |
| `guaranteed-credit` | CONC 3.3.3R(1) | A credit promotion must not state or imply that credit is available regardless of the customer's financial circumstances or status. (Read on 20 December, added 21 December.) |
| `crypto-incentive` | COBS 4.12A.7R(1), 4.12A.8G, 4.12A.9G | No monetary or non-monetary incentives in promotions of restricted mass market investments, which include qualifying cryptoassets. 4.12A.8G lists examples (bonuses, referral bonuses, cashback, volume-linked fee discounts, free gifts, free investments). 4.12A.9G says research tools and fees lowered for all clients are not incentives. 4.12A.7R(4) allows incentives only for transferring existing holdings. (Read on 20 December, added 21 December.) |
| `fair-clear-not-misleading` | COBS 4.2.1R, CONC 3.3.1R | The same principle for investments and for credit. CONC 3.3.1R(1A)(c) also requires credit promotions to balance benefits with risks. |
| `consumer-understanding` | PRIN 2A.5.3R | The Consumer Duty outcome on consumer understanding. |

## Not yet verified

| Rule | Reference | Why not verified |
|---|---|---|
| `past-performance-without-warning` | COBS 4.6.2R | Added on 21 December 2026, when the browser wasn't available, and the Handbook only renders with JavaScript. Built from what was visible on the COBS 4.6 page on 20 December: the section ("Past, simulated past and future performance (non-MiFID provisions)") and fragments requiring a prominent warning that the figures refer to the past, and that past performance should not be the most prominent feature. To do: confirm the rule and paragraph numbers, and find the MiFID equivalent. |

## Changes to watch

- **FCA PS26/24 (November 2026)** simplified the credit promotion rules in CONC 3, in force from 23 November 2026, with one part from 23 February 2027. It **kept** the representative example requirement (CONC 3.5.3R and 3.5.5R). Its feedback says many respondents want representative examples reformed or removed, so expect future consultation.
- CONC 3.5 shows a future version dated 23 February 2027. Per PS26/24, this rewords the security rule (CONC 3.5.11R) and doesn't affect our rules.

## Rules found while checking, not yet implemented

- **CONC 3.5.9R(3):** a representative APR must be accompanied by the word "representative" (with an exception).
- **CONC 3.5.7R:** some promotions (incentives, favourable comparisons, credit for people with poor credit) must show the representative APR even without a rate.
