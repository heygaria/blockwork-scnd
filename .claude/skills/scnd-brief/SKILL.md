---
name: scnd-brief
description: Interview a supply chain expert and turn what they say into a checked study brief for the SCND desk. Use when starting a new network design study, or when an existing brief needs changing.
---

# Brief a study

The expert knows the client. You know the shape a brief needs. Your job is to get from one to the other without guessing.

1. Read `docs/brief.md` if this folder has it. Otherwise look at any `cases/*/case.json`, or at the sample case in the `library`.
2. Ask in rounds of up to five questions, each with the answer you would recommend. Cover, in this order: the goal, the hard limits (promise, budget, sites that must stay, places that are off limits, any other rule), what is moved and where, what runs today (warehouses, yearly cost, today's volumes), sales and the share of them logistics may cost, the busy and slow months, and which disruptions worry them.
3. Have the expert choose the rule that picks the best network, from **Goals** in `docs/brief.md`. Explain each in one line with this client's own places. The result shows what the other rules would choose, so this is a choice to defend.
4. Ask for a file when there is one: customers with orders and tonnes, current sites, rate cards. Read it with a short script, never by eye.
5. Look up coordinates for places. Propose 8 to 20 belts and sub-belts a warehouse could go, spread across the demand, and let the expert strike or add.
6. Put every figure the expert gives into `numbers` with its source and a grade. Leave out what nobody knows: the library's estimate fills it, and the sheet shows it later.
7. Write the brief to a `.json` file and run `uv run scnd brief <short-name> <file>`. Fix what it lists.
8. Show the brief back in ten plain lines: goal, limits, today, calendar, places, goods, hubs, disruptions. Wait for a yes.
9. Say what to open: `uv run scnd desk`, then the study, then **Build 20 engines**.

Keep real client names out of `id`, `facts` and any search you run. The title may hold one, because it stays in this folder. Numbers you invent for a demo carry grade D and a source that says so.
