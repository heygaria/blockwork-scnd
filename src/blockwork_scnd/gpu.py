"""Would this Mac's graphics chip help? Measure it, on the engine and case in hand.

Apple's graphics chip works in 32-bit numbers and the frame works in 64-bit ones. A function that rounds up to a
whole pallet or person can land one unit away in 32 bits, and a hard limit can then flip. So this check looks at
agreement first and speed second. Runs use the processor's cores either way.
"""

import time

import numpy as np

from blockwork_scnd.contract import ContractError


def measure(job, scenarios: int = 400) -> dict:
    try:
        import mlx.core as mx
    except ImportError:
        raise ContractError("The graphics toolkit is missing. Install it with: uv sync --extra gpu") from None
    networks, _ = job.networks()
    size = min(scenarios, max(20, 40 * job.blocks(networks, 10**9)))
    many = job.sample(size, 11)
    shape = (size, len(networks["n"]))
    names = [n for n in ("price", "objective", "hard_ok", "coverage") if n in job.gives]

    def graphics(part):
        values = job._wide(networks, part, {}, xp=mx)
        mx.eval([values.get(n)[1] for n in names])
        return values

    part = {k: (None if v is None else v[:2]) for k, v in many.items()}
    graphics(part)  # the first call prepares the chip
    began = time.perf_counter()
    fast = graphics(many)
    chip = time.perf_counter() - began
    began, rows, exact = time.perf_counter(), [], {n: np.empty(shape) for n in names}
    for rows, r in job.run_many(networks, many):
        for n in names:
            exact[n][rows] = job.table(r["values"], n, (len(rows), shape[1]))
    core = time.perf_counter() - began
    gap = {n: float(np.max(np.abs(np.broadcast_to(np.asarray(fast.get(n)[1])[:, :, 0, 0, 0], shape) - exact[n]) / np.maximum(1.0, np.abs(exact[n])))) for n in names}
    flips = int(np.sum((np.broadcast_to(np.asarray(fast.get("hard_ok")[1])[:, :, 0, 0, 0], shape) > 0) != (exact["hard_ok"] > 0)))
    return {"device": str(mx.default_device()), "tests": size * shape[1], "chip_seconds": chip, "core_seconds": core, "speed_up_over_one_core": core / chip,
            "largest_gap": gap, "limits_flipped": flips, "agrees": flips == 0 and max(gap.values()) < 1e-4}
