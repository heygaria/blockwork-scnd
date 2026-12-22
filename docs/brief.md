# The brief

One `.json` file per study. `/scnd-brief` in Claude Code writes it with you, and `uv run scnd brief <name> <file>` checks and files it. `library/sample/cases/kettles.json` is a full example.

| Field | Means |
| --- | --- |
| `title` | What people call this study |
| `goal` | `cheapest`, `reach` (most orders inside the promise), `fastest` or `shortest` (least distance) |
| `promise` | `{"hours": 48, "share": 0.9}`: 90% of orders inside 48 hours. Leave out when there is none |
| `budget` | Rupees a year, or leave out |
| `counts` | `{"min": 1, "max": 4}` warehouses, up to 8 |
| `must_keep` | Hub IDs that stay whatever happens |
| `exclude` | Belts or hub IDs that are off limits |
| `rules` | Extra hard limits on any value the engine gives: `{"name": "No more than 60 people", "value": "people", "at_most": 60}`. `at_least` works too |
| `categories` | Goods: `id`, `name`, and the numbers that differ by goods. `slow: true` marks slow movers |
| `nodes` | Customers and sources: `id`, `name`, `kind` (`customer`, `plant` or `port`), `lat`, `lon`, `trips` a year, `volume` in tonnes a year by category, `orders` for customers |
| `hubs` | Places a warehouse could go: `id`, `belt`, `sub_belt`, `lat`, `lon`, `region`. One sub-belt per belt enters a network |
| `trucks` | `id`, `name`, `job` (`in` or `out`) |
| `today` | `{"cost": 520000000}`: what the client spends now, in rupees a year |
| `facts` | Extra facts that rules and variant tags may read, such as `{"industry": "telecom", "region": "south india"}` |
| `disruptions` | IDs from the World Model to test. Leave out to test every one in use |
| `numbers` | Known figures for the whole network: `{"growth": [0.03, 0.06, 0.1]}` as low, expected, high, or one figure when it is certain |

Hubs, trucks, categories and nodes each take their own `numbers` in the same form. A number can also carry its origin: `{"band": [22, 26, 31], "source": "11 listings, June", "grade": "B"}`.

Grades: **A** measured or contracted, **B** a trusted source, **C** a fair estimate, **D** a guess.
