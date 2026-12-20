# fairclear

Check UK financial promotions against FCA rules before they go live.

fairclear reads marketing copy, such as an ad, an app screen, an email or a landing page, and flags likely problems with the FCA's financial promotion rules. Each finding names the rule, quotes the words that triggered it, and links to the official FCA Handbook.

> **Not legal advice.** fairclear is a first-pass check to help people who write and review financial promotions. It does not replace a compliance review, and passing its checks does not mean a promotion is compliant. It is not affiliated with or endorsed by the Financial Conduct Authority. The FCA Handbook is the definitive source for the rules.

## Status

Work in progress. The rule checks exist as a Python library, but there is no command-line tool yet. Usage instructions will follow once there is.

Rules cite the FCA Handbook by reference and link to it. They never copy Handbook text.
