# Writing a function

One folder per function, named by its ID, inside `functions/` of a library.

```
library/mine/
  library.json          {"name": "...", "about": "...", "private": true}
  variables.json        every number the functions may ask for
  events.json           starting disruptions (optional)
  cases/                sample studies (optional)
  functions/DEMO-08/
    card.json           the contract
    python.py           run(xp, ...) returning {name: array}
    twin.js             or twin.c
```

## The card

```json
{
 "id": "DEMO-08",
 "name": "Festive peak",
 "does": "Raises stock to the busiest weeks of the year, so the hub is sized for its fullest day.",
 "family": "sample", "group": "STOCK", "stage": "network", "version": "1.0.0",
 "needs": [{ "name": "stock", "axes": "sojm", "unit": "tonnes" }, { "name": "peak_factor", "axes": "sm" }],
 "gives": [{ "name": "stock_peak", "axes": "sojm", "unit": "tonnes" }],
 "always": false,
 "if_left_out": "Space then follows the average week and runs out in the peak.",
 "when_off": { "stock_peak": "stock" },
 "points": [["has_season == True", 2, "demand has a busy season"]],
 "twin": "js",
 "dims": { "j": 2, "m": 2 },
 "draw": { "stock": { "range": [0, 900] }, "peak_factor": { "range": [1, 2] } },
 "example": { "in": { "stock": [[40, 10]], "peak_factor": [1.5, 1] }, "out": { "stock_peak": [[60, 10]] } }
}
```

| Field | Means |
| --- | --- |
| `needs`, `gives` | Values by name. Another function, the sheet or the frame feeds each need of the same name |
| `axes` | What a value varies by: `s` scenario, `o` network, `j` warehouse slot, `i` place, `m` category |
| `stage` | When it runs: `place`, `refine`, `network`, `answer`, `report`, or `tool` for one that others call |
| `slot` | Functions sharing a slot are alternatives. An engine carries exactly one |
| `always: false` | An engine may leave it out. `when_off` names what stands in for each output |
| `when` | A rule over the facts of the brief, such as `has_promise == True` |
| `points` | `[rule, points, reason]`, which score it when there is a choice |
| `says` | `[rule, sentence]`, which the viewer shows when the rule holds. `{name:money}`, `{name:percent}` and `{name:whole}` put a value in the sentence |
| `core`, `tags` | A variant: its ID is `DEMO-08@cold-chain`, it names its core, gives the same outputs, and its tags say which briefs it fits |

## The code

```python
def run(xp, stock, peak_factor):
    return {"stock_peak": stock * peak_factor}
```

- `xp` is the array toolkit. Use `xp.where`, `xp.sum` and friends.
- In the `network` stage every array has five axes in the order `s o j i m`. An axis a value does not vary by has size 1, so arrays multiply without reshaping. Sum with `keepdims=True`.
- A function computes and does nothing else: no files, no network, no imports beyond `math` and `numpy`.

## The twin

Write it from the spec, without looking at the Python. In Claude Code, `/scnd-function` hands it to a fresh session for you. A variant reuses its core's twin while the formula is the same, so `twin` may be `null` on a variant.

- **JavaScript:** `export function run(v, dims)` returns `{ name: value }`. One trial is one scenario and one network, so `s` and `o` fall away.
- **C:** `void run(const double *const *in, double *const *out, const int *dims)`. Inputs and outputs follow the card's order, flat, first axis slowest. `dims` holds `j i m n z a r`. An absent optional input is `NULL`.

Then `uv run scnd check`.

## What an engine must give

Whatever the library, an engine ends with these names: `price`, `objective` (lowest is best), `hard_ok`, `area_site`, `n_star` and `tie`. The viewer also reads `cost_freight`, `cost_rent`, `cost_handling`, `cost_fixed` and `coverage` when they exist.
