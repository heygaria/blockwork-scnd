"""From months to a year, and from one network to the one running today.

A calendar gives each scenario one row per month type. Functions up to the price run on every row; then the frame
makes one year of them, and the functions that judge a network (limits, goals) run on the year. Those may also read
two neighbours: `asis_price` is the price of today's network, and `lowest_price` the price of the cheapest network
that qualifies.
"""

import numpy as np

from blockwork_scnd.contract import BESIDE, ContractError, base_name

ONCE = "INR"  # money paid once, not every year: the busiest month sets it


def judges(cards: list, aliases: dict) -> set:
    """Functions that look at a finished year: whatever reads the price, a neighbour, or another judge's answer."""
    known, found = {"price"}, set()

    def reads(name):
        while name in aliases and name not in known:
            name = aliases[name]
        return name in known

    growing = True
    while growing:
        growing = False
        for card in cards:
            if card.stage == "network" and card.id not in found and any(reads(p.name) or p.name.startswith(BESIDE) for p in card.needs):
                found.add(card.id)
                known |= {p.name for p in card.gives}
                growing = True
    return found


class Year:
    def __init__(self, model, cards: list, aliases: dict):
        self.model, self.later = model, judges(cards, aliases)
        self.each = len(model.month_share)
        self.peak = self.each > 1 and model.case.get("space_paid", "peak") == "peak"
        ports = {p.name: p for c in cards if c.stage == "network" for p in c.gives}
        self.how = {n: "least" if n.endswith("_ok") else "most" if p.unit == ONCE else "average" for n, p in ports.items()}
        self.relative = any(p.name.startswith(BESIDE) for c in cards if c.id in self.later for p in c.needs)

    def on(self, networks: dict, given: dict | None = None):
        return OneYear(self, networks, given)


class OneYear:
    """One evaluation: the networks in hand, and the neighbours when they were worked out elsewhere."""

    def __init__(self, year: Year, networks: dict, given: dict | None):
        self.year, self.networks, self.given = year, networks, given or {}
        self.later, self.made = year.later, {}

    def after(self, card, values, xp) -> None:
        """Rent for the busiest month all year, unless the brief pays only for the space each month uses."""
        if self.year.peak and any(p.name == "area_site" for p in card.gives):
            axes, array = values.held["area_site"]
            values.space = array  # each month's own space, for the calendar
            if array.shape[0] > 1:
                months = xp.reshape(array, (-1, self.year.each, *array.shape[1:]))
                values.held["area_site"] = (axes, xp.reshape(xp.broadcast_to(xp.max(months, axis=1, keepdims=True), months.shape), array.shape))

    def close(self, values, xp) -> None:
        if self.year.each > 1:
            values.close_year(lambda name, array: self.fold(name, array, xp))

    def fold(self, name: str, array, xp=np):
        if array.shape[0] == 1:
            return array
        months, how = xp.reshape(array, (-1, self.year.each, *array.shape[1:])), self.year.how.get(name, "average")
        if how == "least":
            return xp.min(months, axis=1)
        if how == "most":
            return xp.max(months, axis=1)
        share = xp.array(self.year.model.month_share.reshape(1, -1, *[1] * (array.ndim - 1)))
        return xp.sum(months * share, axis=1)

    def beside(self, card, values, changing: set, xp) -> set:
        """Put today's values and the cheapest qualifier's where this card can read them. Returns the names that move."""
        moved = set()
        for port in card.needs:
            name = port.name
            if not name.startswith(BESIDE):
                continue
            base = values.real(base_name(name))
            if name in self.given:
                values.put(name, "s", self.given[name])
                moved.add(name)
                continue
            if name not in values:
                if base not in values:
                    if port.optional:
                        continue
                    raise ContractError(f"{card.id}: {name} has no value, since nothing gives {base}")
                values.put(name, "s", self._today(values, base) if name.startswith("asis_") else self._lowest(values, base, xp))
            self.made[name] = values.get(name)[1]
            if base in changing or (name.startswith("lowest_") and {"price", "qualifies"} & changing):
                moved.add(name)
        return moved

    def _today(self, values, base: str):
        row = self.year.model.today_row(self.networks)
        if row is None:
            raise ContractError("Today's network is not among the networks tested. Check today.hubs and the counts in the brief.")
        array = values.get(base)[1]
        return array[:, row:row + 1] if array.shape[1] > 1 else array

    def _lowest(self, values, base: str, xp):
        """The cheapest network that qualifies; when none does, today's."""
        price, fits = values.get("price")[1], values.get("qualifies")[1] > 0
        array = values.get(base)[1]
        shape = (max(price.shape[0], fits.shape[0], array.shape[0]), len(self.networks["n"]), 1, 1, 1)
        price, fits, array = (xp.broadcast_to(a, shape) for a in (price, fits, array))
        pick = xp.argmin(xp.where(fits, price, xp.inf), axis=1)[:, None]
        some = xp.any(fits, axis=1, keepdims=True)
        self.made["lowest_found"] = some
        return xp.where(some, xp.take_along_axis(array, pick, axis=1), xp.broadcast_to(self._today(values, base), (shape[0], 1, 1, 1, 1)))


def cheaper(one: dict | None, other: dict) -> dict:
    """Two blocks of networks each found their cheapest qualifier; keep the cheaper of the two, scenario by scenario."""
    if one is None or "lowest_price" not in other:
        return other
    better = other["lowest_found"] & (~one["lowest_found"] | (other["lowest_price"] < one["lowest_price"]))
    return {name: np.where(better, other[name], one[name]) if name.startswith("lowest_") else other[name] for name in other}
