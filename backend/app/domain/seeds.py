"""Seeds (docs/ARCHITECTURE.md 3-5, decisions 7-7, D-2, D-3).

v5 gives candidate k of one call the seed ``base + k * 100000``. The app numbers the
candidates of a whole job 0, 1, 2, ... and calls v5 in chunks whose base is
``job_base + first_index * 100000``, so a take's seed does not depend on how the job was split.
"""
from __future__ import annotations

import secrets

CANDIDATE_STRIDE = 100_000
# Keep seeds small enough to be exact in a spreadsheet cell (written back in stage 3).
_RANDOM_LIMIT = 2**31


def random_base_seed() -> int:
    return secrets.randbelow(_RANDOM_LIMIT)


def job_base_seed(*, explicit: int | None, line_seed: int | None, first_generation: bool) -> int:
    """explicit: "regenerate with the same seed". line_seed: the line's seed column, used only
    for the first generation of the line so that later runs do not repeat takes (D-3)."""
    if explicit is not None:
        return int(explicit)
    if line_seed is not None and first_generation:
        return int(line_seed)
    return random_base_seed()


def candidate_seed(base: int, index: int) -> int:
    return int(base) + int(index) * CANDIDATE_STRIDE
