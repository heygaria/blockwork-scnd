# Spec for the sample functions added in 0.2

Every number in the sample library is invented. These pages say what each function does, in words and symbols. The twins are written from here.

Months: when a brief has a calendar, the frame runs functions once per month type with that month's volumes as if they lasted all year, and averages the results into a year. A function sees one row and needs no code for it.

## DEMO-14 · Yearly price (1.1.0)

Inputs, all in rupees a year unless said: `cost_freight`, `cost_rent`, `cost_handling`, `cost_fixed`; `margin` (share added to cost); `cost_doubt` (share); `cost_entry` (optional).

- `price` = (freight + rent + handling + fixed) × (1 + margin) + entry. City entry charges are passed on at cost, with no margin. A missing `cost_entry` counts as 0.
- `price_doubt` = price × cost_doubt.

## DEMO-19 · Mixed trucks on each route

The yearly bill of each route when every truck size may be used on it.

Inputs: `serve_km` (km, by place i), `volume_now` (tonnes a year, by place i and category m), `is_customer` (1 or 0, by place), and for each truck size v: `fleet_out_start` (rupees a trip before the wheels turn), `fleet_out_km` (rupees a km), `fleet_out_min` (least bill of a trip), `fleet_out_load` (tonnes a full truck carries). The same four with `fleet_in_` price the trips from a source. `truck_fill` (share of the full load a truck really leaves with), `freight_deal` (share of the market rate paid), `world_freight` (multiplier).

For each place, take the `out` numbers when `is_customer` is above 0 and the `in` numbers otherwise. Then:

1. w = (sum of `volume_now` over categories) ÷ 12, the tonnes of one month.
2. For each size v: trip(v) = the larger of `min` and `start` + `km rate` × `serve_km`; cap(v) = `load` × `truck_fill`.
3. For each size a, the main size: full(a) = the whole number of trucks of size a that leave full = floor(w ÷ cap(a) + 0.000000001). rest(a) = w − full(a) × cap(a).
4. If rest(a) is above 0.000001 tonnes, one more truck takes it: the cheapest trip(b) among the sizes b with cap(b) + 0.000001 ≥ rest(a). Otherwise nothing is added. Size a itself always fits its own rest.
5. bill(a) = full(a) × trip(a) + the last truck. The route pays the smallest bill over all a. `lane_trips` counts that choice's trucks (full, plus one when a last truck runs) × 12; on equal bills the first size in the list wins.
6. `lane_cost` = smallest bill × 12 × `freight_deal` × `world_freight`.

A route with no tonnes costs 0 and has 0 trips.

## DEMO-20 · City entry charge

Inputs: `site_volume` (tonnes a year, by slot j and category m), `entry_charge` (rupees each truck pays to enter the city, by slot j), `entry_load` (tonnes on a truck that enters).

`cost_entry` = sum over slots of entry_charge(j) × (sum over m of site_volume(j, m)) ÷ entry_load. When `entry_load` is 0 the answer is 0.

## DEMO-21 · Distance, and what is new

Inputs: `serve_km` (by place i), `volume_now` (i, m), `is_customer` (i), `lane_cost` (i), `site_volume` (j, m), `is_today` (1 for a slot whose warehouse runs today, by j).

- `customer_km` = sum over customers of tonnes × serve_km ÷ sum over customers of tonnes, where tonnes = sum over m of volume_now. The average distance one tonne travels to its customer. 0 when no tonnes move.
- `freight_out` = sum of lane_cost over customers.
- `new_share` = tonnes through slots with is_today = 0 (each slot holds exactly 1 or 0) ÷ tonnes through all slots, from site_volume. 0 when nothing moves.

## DEMO-22 · Goal: shortest distance to customers

Inputs: `customer_km`, `price`, and optional `coverage`, `promise_share`, `budget`.

- `objective` = customer_km.
- `hard_ok` = 1 when coverage ≥ promise_share (skipped when either is missing) and price ≤ budget (skipped when budget is missing); otherwise 0.

## DEMO-23 · Test: enough volume moves

Inputs: `new_share`, `least_new_share`.

`test_value` = new_share. `test_need` = least_new_share. `qualifies` = 1 when new_share is above 0 and test_value ≥ test_need, else 0.

## DEMO-24 · Test: freight to customers falls enough

Inputs: `freight_out`, `asis_freight_out` (the same freight on today's network), `new_share`, `least_saving`.

`test_value` = (asis_freight_out − freight_out) ÷ asis_freight_out, and 0 when asis_freight_out is 0. `test_need` = least_saving. `qualifies` = 1 when new_share is above 0 and test_value ≥ test_need, else 0.

## DEMO-25 · Goal: shortest distance the budget allows

Used by two goals. DEMO-23 or DEMO-24 says which networks qualify.

Inputs: `price`, `customer_km`, `qualifies`, `same_as_today` (1 for today's own network), `lowest_price` (the cheapest network that qualifies), `budget_share`, and optional `budget` (rupees a year) and `sales` (rupees a year).

1. cap = `budget` when given; otherwise `sales` × `budget_share` when sales is given; otherwise 0.
2. `budget_line` = the larger of cap and lowest_price, so the cheapest network that qualifies always fits.
3. `hard_ok` = 1 for today's own network, whatever it costs. For any other: 1 when qualifies is above 0 and price ≤ budget_line, else 0.
4. `objective` (lowest wins) = customer_km, for every network. Today's network wins when nothing allowed is nearer.

## WLD-01 · Road distance after detours (1.1.0, in the world library)

Inputs: `d_road_plain` (estimated road km, by slot j and place i), `known_km` (measured road km, by j and i, optional), `world_detour` (multiplier, by i).

`d_road`(j, i) = road × world_detour(i), where road is `known_km`(j, i) when that is above 0, and `d_road_plain`(j, i) otherwise. When `known_km` is not given at all, road is `d_road_plain` everywhere.
