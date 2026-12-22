---
name: scnd-function
description: Add a function or a variant to an SCND library, with its card, its Python, and a twin written blind in C or JavaScript. Use when the library lacks a calculation, or an industry, region or product needs its own version of one.
---

# Add a function

Read `docs/functions.md` first, or the same page at https://github.com/heygaria/blockwork-scnd/blob/main/docs/functions.md.

1. Check the library for a function that already does it. When the formula is the same and only the numbers differ, no function is needed: add a number to the brief.
2. Write the rule down in words and symbols first, in the library's spec: inputs with units, the formula, the edge cases, one worked example done by hand. Show the person and wait for a yes. Everything after this follows that page.
3. A new calculation gets a new ID. A different version for an industry, region or product is a variant: `DEMO-08@cold-chain`, with `core`, the same outputs, and `tags` that say which briefs it fits.
4. Write `card.json` with the worked example, then `python.py`.
5. Hand the twin to a fresh agent. Give it only the spec text, the card without its example's answers, and the twin rules from `docs/functions.md`. Tell it to stay out of the library folder. C suits heavy loops, JavaScript suits the rest. A variant with the same formula shares its core's twin.
6. Run `uv run scnd check`. When the twin and the Python differ, find out which one misread the spec, and fix that one. Never copy one into the other.
7. Add the function's facts to a brief and build engines, to see it chosen when it should be and left out when it should not.
