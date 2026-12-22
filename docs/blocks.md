# The blocks on a result page

A block is a row in `viewer/panels.json` and a file in `viewer/panels/`. The row says where the block sits and which parts of the result it needs. The file draws it. The page works nothing out: every figure was run by the engine before the page opened.

Two invented studies show all of them. **Festival lanterns in the west** has a network that runs today, a calendar, mixed trucks and a rule with a test. **Kettles across India** has none of those, so its page is shorter.

## The thirteen blocks

| Block | File | Shows | Appears when |
| --- | --- | --- | --- |
| Result bar | `result-bar` | The answer, price, distance and service for the switches as they stand. Stays in view | Always |
| Headline cards | `headline` | The new warehouse, distance cut, space, price, share of sales against the target | Always. The target needs `sales.target` in the brief |
| Case | `cases` | Best, expected and worst in one press | There are switches |
| Switches | `switches` | Up to eight inputs that move the answer most, each with its source | There are switches |
| Network | `network` | The map, and each town's kilometres before and after | There are switches |
| Before and after | `periods` | Today, the planned year as you are, and the planned year with the answer | The brief has `today.hubs` |
| Calendar | `calendar` | Each kind of month: what changes, volume, space, price | The brief has a `calendar` |
| Margin | `margin` | Cost, price and what is left, for each part and for a good and a bad year | The engine gives a price and its costs |
| Rules | `rules` | How each network does on the rule's test, and what every other rule would choose | Always |
| Steps | `chain` | Every step behind the price, with the numbers that went in and came out | Always |
| Market check | `market` | Numbers whose second source sits more than 15% away | Market rates are filed with `scnd rates` |
| Saved cases | `saved` | Switch settings kept by name, side by side, ready to print | There are switches |
| View switch | `view-switch` | Hides margins, sources and steps while a screen is shared | There are switches |

**Client view is for sharing a screen.** The file still holds everything, so give it only to people who may see it all.

## A row in panels.json

```json
{ "id": "calendar", "title": "Calendar", "spot": "tab", "bare": true, "needs": ["calendar"], "optional": true }
```

| Field | Means |
| --- | --- |
| `spot` | `top` (the header), `bar` (stays in view), `cards`, `side`, `tab`, or left out for the long page under **Behind the answer** |
| `needs` | Paths in the result. When one is missing, an `optional` block stays away. Any other block stops the file from being locked |
| `unless` | A path. The block stays away when the result has it |
| `private` | Client view hides it |
| `bare` | The block writes its own heading |
| `lead` | One sentence under the heading |

## The file

```js
export default function fill(box, result, view) {
  view.watch((now) => { /* draw again: a switch moved */ });
}
```

`now` is the answer at the switches as they stand: `price`, `sales`, `km`, `coverage`, `space`, `costs`, `prices`, `meets`, `net` (its warehouses and who serves whom) and `stay`, the same figures for today's network. `view.set(k, level)` moves one switch and `view.all(levels)` moves them all. `view.client` says whether Client view is on. `viewer/kit.js` has tables, money and percent, `viewer/charts.js` has columns and gauges, and `viewer/map.js` has the map.

## Which value names feed them

The blocks read these names when an engine gives them, whatever library it comes from.

| Name | Feeds |
| --- | --- |
| `price`, `cost_freight`, `cost_rent`, `cost_handling`, `cost_fixed`, `cost_entry` | Cards, charts, margin |
| `price_freight`, `price_rent`, `price_handling`, `price_fixed`, `price_entry` | What the client pays for each part. With these, Client view shows the parts too |
| `customer_km`, `freight_out`, `new_share` | Distance, freight saved, volume through a new warehouse |
| `test_value`, `test_need`, `qualifies`, `budget_line` | The rule's test |
| `area_site`, `coverage` | Space and service |

## Switches

The frame tries every input at both ends, keeps the ones that change the network or move the price most, and runs every combination of up to eight. To choose them yourself, list their names in the brief: `"switches": ["rent_rate", "fuel-jump"]`. The rest stay at their expected level.

A row in `variables.json` may carry `"shelf"`, the heading its switch sits under, and `"private": true`, which hides it in Client view.

## A library's own look and words

Two optional files in a library folder:

- `look.json`: `name`, `logo` (an image written into the file as `data:image/…`), `area` (`m2` or `sqft`), and the colours `accent`, `on_accent`, `new`, `mark`, `ink`, `two` and `three`, each like `#1d5f8a`.
- `words.json`: plain words for the values that pass between functions, such as `"serve_km": "Km from each place to its warehouse"`. The Steps block uses them.
