"""Run an engine's functions on arrays. The frame passes values by name and checks the shape of what comes back."""

import numpy as np

from blockwork_scnd.contract import ORDER, SIZE, ContractError
from blockwork_scnd.library import load_code


def full(array, axes: str, xp=np):
    """A value with its own axes, reshaped so it holds all five. Truck size, when named, comes sixth."""
    sizes = dict(zip(axes, array.shape, strict=True))
    return xp.reshape(array, tuple(sizes.get(axis, 1) for axis in (ORDER + SIZE if SIZE in axes else ORDER)))


class Values:
    """Named values with their axes. Stand-ins resolve here, so a switched-off step costs nothing."""

    def __init__(self, aliases: dict | None = None):
        self.held: dict = {}
        self.aliases = aliases or {}
        self.monthly: dict = {}  # values still split by month type, once a year has been made of them
        self.to_year = None
        self.space = None
        self.beside: dict = {}

    def put(self, name: str, axes: str, array) -> None:
        self.held[name] = (axes, array)

    def close_year(self, to_year) -> None:
        """From here on every value reads as one year. Each is averaged when first asked for."""
        self.monthly, self.to_year = dict(self.held), to_year
        self.held = {}

    def real(self, name: str) -> str:
        while name not in self.held and name not in self.monthly and name in self.aliases:
            name = self.aliases[name]
        return name

    def __contains__(self, name: str) -> bool:
        real = self.real(name)
        return real in self.held or real in self.monthly

    def get(self, name: str):
        real = self.real(name)
        if real not in self.held and real in self.monthly:
            axes, array = self.monthly[real]
            self.held[real] = (axes, self.to_year(real, array))
        return self.held[real]


class Runtime:
    def __init__(self, cards: list, aliases: dict, job_of: dict):
        self.cards = cards
        self.aliases = aliases
        self.code = {c.id: load_code(c.folder) for c in cards}
        self.by_job = {job_of[c.id]: c for c in cards}
        self.job_of = job_of
        self.calls = 0

    def stage(self, name: str) -> list:
        return [c for c in self.cards if c.stage == name]

    def _tools(self, card, core_jobs: dict) -> dict:
        """The functions a card may call itself, as plain callables on plain arrays."""
        out = {}
        for used in card.uses:
            place = self.by_job[core_jobs.get(used, used)]
            code, tools = self.code[place.id], self._tools(place, core_jobs) if place.uses else None

            def call(code=code, tools=tools, **values):
                return code(np, **values, **({"use": tools} if tools else {}))

            out[used] = call
        return out

    def plain(self, stage: str, values: Values, core_jobs: dict | None = None, only=None) -> None:
        """Stages where arrays hold only the axes a card names: place, refine and report."""
        for card in self.stage(stage):
            if only and card.id not in only:
                continue
            taken = {}
            for port in card.needs:
                if port.name in values:
                    axes, array = values.get(port.name)
                    if axes != port.axes and axes != "":
                        raise ContractError(f"{card.id} needs {port.name} by [{port.axes}], and it holds [{axes}]")
                    taken[port.name] = array
                elif port.optional:
                    taken[port.name] = None
                else:
                    raise ContractError(f"{card.id}: {port.name} has no value")
            if card.uses:
                taken["use"] = self._tools(card, core_jobs or {})
            given = self.code[card.id](np, **taken)
            self.calls += 1
            for port in card.gives:
                if port.name not in given:
                    raise ContractError(f"{card.id} promised {port.name} and gave none")
                values.put(port.name, port.axes, given[port.name])

    def behind(self, wanted: tuple) -> set:
        """The network functions needed for these outputs, and no others."""
        giver = {p.name: c for c in self.stage("network") for p in c.gives}
        found, left = set(), list(wanted)
        while left:
            name = left.pop()
            while name not in giver and name in self.aliases:
                name = self.aliases[name]
            if name in giver and giver[name].id not in found:
                found.add(giver[name].id)
                left += [p.name for p in giver[name].needs]
        return found

    def wide(self, values: Values, xp=np, kept: dict | None = None, changes: frozenset = frozenset(), check: bool = False, wanted: tuple = (), year=None) -> None:
        """The network stage: every array has five axes.

        `kept` carries results from one block to the next. `changes` names every input that may differ between those
        blocks; anything fed by one is worked out again. An array's own size says nothing here: a block of one
        scenario looks constant and is not. `year` runs what a year needs: months first, then the whole.
        """
        kept = {} if kept is None else kept
        changing = set(changes)
        some = self.behind(wanted) if wanted else None
        cards = [c for c in self.stage("network") if some is None or c.id in some]
        later = [c for c in cards if year and c.id in year.later]
        for card in (c for c in cards if c not in later):
            self._one(card, values, xp, kept, changing, check)
            if year:
                year.after(card, values, xp)
        if year:
            year.close(values, xp)
        for card in later:
            changing |= year.beside(card, values, changing, xp)
            self._one(card, values, xp, kept, changing, check)

    def _one(self, card, values: Values, xp, kept: dict, changing: set, check: bool) -> None:
        names = [(p, values.real(p.name)) for p in card.needs]
        moves = any(real in changing for _, real in names)
        if not moves and card.id in kept:
            given = kept[card.id]
        else:
            taken = {}
            for port, real in names:
                if real in values:
                    taken[port.name] = values.get(real)[1]
                elif port.optional:
                    taken[port.name] = None
                else:
                    raise ContractError(f"{card.id}: {port.name} has no value")
            given = self.code[card.id](xp, **taken)
            self.calls += 1
            if not moves:
                kept[card.id] = given
        for port in card.gives:
            array = given.get(port.name)
            if array is None:
                raise ContractError(f"{card.id} promised {port.name} and gave none")
            if check:
                if array.ndim != 5:
                    raise ContractError(f"{card.id}: {port.name} must keep all five axes")
                for axis, size in zip(ORDER, array.shape, strict=True):
                    if axis not in port.axes and size != 1:
                        raise ContractError(f"{card.id}: {port.name} changes by {axis}, which its card does not say")
                if array.dtype.kind == "f" and not np.isfinite(array).all():
                    raise ContractError(f"{card.id}: {port.name} holds a value that is not a number")
            values.held[port.name] = (port.axes, array)
            if moves:
                changing.add(port.name)

    def curves(self, values: Values, check: bool = False, core_jobs: dict | None = None) -> None:
        """The answer stage: arrays are scenario by warehouse count."""
        for card in self.stage("answer"):
            taken = {}
            for port in card.needs:
                if port.name in values:
                    taken[port.name] = values.get(port.name)[1]
                elif port.optional:
                    taken[port.name] = None
                else:
                    raise ContractError(f"{card.id}: {port.name} has no value")
            if card.uses:
                taken["use"] = self._tools(card, core_jobs or {})
            given = self.code[card.id](np, **taken)
            self.calls += 1
            for port in card.gives:
                array = given.get(port.name)
                if array is None:
                    raise ContractError(f"{card.id} promised {port.name} and gave none")
                if check and (array.ndim != 2 or ("n" not in port.axes and array.shape[1] != 1)):
                    raise ContractError(f"{card.id}: {port.name} must be scenario by count, as its card says")
                values.held[port.name] = (port.axes, array)
