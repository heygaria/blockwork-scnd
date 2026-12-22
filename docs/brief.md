# The brief

One `.json` file per study. `/scnd-brief` in Claude Code writes it with you, and `uv run scnd brief <name> <file>` checks and files it. `library/sample/cases/kettles.json` is a full example, and `lanterns.json` beside it shows a network that runs today, a calendar and mixed trucks.

| Field | Means |
| --- | --- |
| `title` | What people call this study |
| `goal` | The rule that picks the best network. See **Goals** below |
| `promise` | `{"hours": 48, "share": 0.9}`: 90% of orders inside 48 hours. Leave out when there is none |
| `budget` | Rupees a year, or leave out |
| `counts` | `{"min": 1, "max": 4}` warehouses, up to 8 |
| `must_keep` | Hub IDs that stay whatever happens |
| `exclude` | Belts or hub IDs that are off limits |
| `rules` | Extra hard limits on any value the engine gives: `{"name": "No more than 60 people", "value": "people", "at_most": 60}`. `at_least` works too |
| `categories` | Goods: `id`, `name`, and the numbers that differ by goods. `slow: true` marks slow movers |
| `nodes` | Customers and sources: `id`, `name`, `kind` (`customer`, `plant` or `port`), `lat`, `lon`, `trips` a year, `volume` in tonnes a year by category, `orders` for customers |
| `hubs` | Places a warehouse could go: `id`, `belt`, `sub_belt`, `lat`, `lon`, `region`. One sub-belt per belt enters a network |
| `roads` | Road distances already measured, by warehouse and then by place: `{"aslali": {"surat": 255}}`. The rest are estimated |
| `trucks` | `id`, `name`, `job` (`in` or `out`) |
| `today` | What runs now: `{"cost": 520000000}` in rupees a year. Add `"hubs": ["aslali"]` to compare every answer with staying as you are, and `"rates": {"freight": 0.9, "rent": 0.88, "wage": 0.85}` for today's rates as a share of the planned year's |
| `sales` | `{"per_tonne": 150000, "target": 0.03}`: sales in one tonne, and the share of sales logistics should stay under. `today.per_tonne` holds today's sales in one tonne |
| `years` | Names for the two years: `{"now": "Today", "then": "Year 3"}` |
| `calendar` | Kinds of month that add to 12. See **Calendar** below |
| `space_paid` | `peak`: rent all year for the space the busiest month needs. `used`: rent for what each month uses |
| `mix_trucks` | `true` lets every route fill the cheapest mix of truck sizes. Each truck then carries its own prices and load |
| `switches` | Which inputs get a switch on the result page. Leave out, and the ones that move the answer most are chosen |
| `facts` | Extra facts that rules and variant tags may read, such as `{"industry": "telecom", "region": "south india"}` |
| `disruptions` | IDs from the World Model to test. Leave out to test every one in use |
| `numbers` | Known figures for the whole network: `{"growth": [0.03, 0.06, 0.1]}` as low, expected, high, or one figure when it is certain |

A node also takes `volume_today`, in the same form as `volume`, when the planned year is larger than this one.

Hubs, trucks, categories and nodes each take their own `numbers` in the same form. A number can also carry its origin: `{"band": [22, 26, 31], "source": "11 listings, June", "grade": "B"}`.

Grades: **A** measured or contracted, **B** a trusted source, **C** a fair estimate, **D** a guess.

## Goals

| `goal` | Picks | Needs |
| --- | --- | --- |
| `cheapest` | The lowest yearly cost | |
| `reach` | Most orders inside the promise | `promise` |
| `fastest` | The shortest time to customers | |
| `shortest` | The least distance in all | |
| `closest` | The shortest average distance to a customer | |
| `closest-in-budget` | Among networks that pass the test, the largest cut in distance the budget line allows. Staying as you are wins when none passes | `today.hubs` |
| `freight-cut` | A new warehouse only when it cuts the freight to customers by at least the asked share. Staying as you are wins when none does | `today.hubs` |

The result page also shows what the other rules would choose, so pick the one the client would defend.

## Calendar

```json
"calendar": [
 { "id": "plain", "name": "Plain months", "months": 9, "in": [1, 2, 3, 4, 5, 6, 7, 8, 9], "story": "Steady orders.", "effects": { "demand": 0.92 }, "source": "Two years of orders" },
 { "id": "festive", "name": "Festival rush", "months": 3, "in": [10, 11, 12], "story": "Scarce trucks.", "effects": { "demand": 1.24, "freight": 1.1 }, "source": "Two years of orders" }
]
```

The months add to 12. `effects` may hold `demand`, `freight`, `rent`, `wage`, `speed` and `detour` as multipliers, and `delay_days` as extra days of stock. Demand should average 1 over the year, so the yearly tonnes stay what the brief says. A disruption in the World Model can be tied to one kind of month with `"applies": { "months": ["festive"] }`.
