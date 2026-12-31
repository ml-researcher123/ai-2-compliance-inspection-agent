# Review desk
Source: AI-2 brief, steps 1–5. A local inspection of one document, not a shared approval service.
English controls; original text is never translated. Page title stays independent of filenames.

| Capability | Canonical owner | Source of truth | Allowed variants | Verification |
| --- | --- | --- | --- | --- |
| Form | web/app.js | Document schema | paste or local UTF-8 file | browser tests |
| Scrollbar | web/style.css | DESIGN.md | global | computed styles |
| Feedback | web/app.js | Report | loading, retry, empty, partial, success | browser tests |
| Review | web/app.js | reviewer action only | approve or reject, session only | browser tests |

Cancel keeps the existing review. A new inspection replaces the old source and decision.
A retry keeps the same source and decision. Keep text available when analysis fails.
No final decision field or mutation route exists on the agent. A human explicitly
confirms a local decision; no external dispatch, persistence or account system.
Findings and review state never enter the URL. Dialogs use Escape and restore focus.
