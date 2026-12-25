"""Additional single quarter-turn systems.

TETR.IO SRS+ uses its own I kick ordering, not Techmino's SRS_plus.
Techmino data: 0.17.21, 78ac05efba6f53b0be4630ab36d150f109e9b4c1,
parts/RSlist.lua. See docs/rotation-systems.md for source links.
"""
from rotation_benchmark.rules.srs import srs_offsets

EXTRA_RULES = (
    "srs-plus", "techmino-ars-z", "techmino-asc", "techmino-c2",
    "techmino-c2-sym", "techmino-drs-weak",
)

# In these tables, positive y is up (source convention).
# SRS+ I is mirrored between R and L, including candidate order.
I_PLUS_RIGHT = {
    (0, 1): ((1, 0), (-2, 0), (-2, -1), (1, 2)),
    (1, 0): ((-1, 0), (2, 0), (-1, -2), (2, 1)),
    (1, 2): ((-1, 0), (2, 0), (-1, 2), (2, -1)),
    (2, 1): ((-2, 0), (1, 0), (-2, 1), (1, -2)),
}


def srs_plus_offsets(piece, start, end):
    if piece != "I":
        return srs_offsets(piece, start, end)
    pair = (start, end)
    if pair in I_PLUS_RIGHT:
        values = I_PLUS_RIGHT[pair]
    else:
        values = tuple((-x, y) for x, y in I_PLUS_RIGHT[(-start % 4, -end % 4)])
    return [(0, 0), *((x, -y) for x, y in values)]


# Center changes relative to the benchmark's padded SRS pivot, in screen
# coordinates (positive y down). Derived from Techmino's rotation centers in
# its tight matrices, whose origin is the bottom left of the occupied box.
# Use doubled coordinates so the I and O half-cell pivots stay exact.
ARS_Z = {
    "Z": ((0, -2), (0, 0), (0, 0), (-2, 0)),
    "S": ((0, -2), (2, 0), (0, 0), (0, 0)),
    "JLT": ((0, -2), (0, 0), (0, 0), (0, 0)),
    "I": ((1, -1), (1, -1), (1, 1), (-1, -1)),
}
# I state 1: source x=0 vs SRS -0.5 => +0.5; source y=2 vs
# SRS 1.5 => -0.5 down. State 3: source x=0 vs SRS +0.5 => -0.5.
ASC = {
    "I": ((-1, -1), (1, -1), (1, 1), (-1, 1)),
    "O": ((-1, 1), (-1, -1), (1, -1), (1, 1)),
}
DRS = {
    "JLSTZ": ((0, -2), (0, 0), (0, 0), (0, 0)),
    "I": ((0, -2), (0, 0), (0, 0), (0, 0)),
}

# The source's 21 ASC candidates in 0.17.21 (main later adds one).
ASC_LEFT_FIRST = (
    (0, 0), (-1, 0), (0, -1), (-1, -1), (0, -2), (-1, -2),
    (-2, 0), (-2, -1), (-2, -2), (1, 0), (1, -1),
    (0, 1), (-1, 1), (-2, 1), (1, -2), (2, 0),
    (0, 2), (-1, 2), (-2, 2), (2, -1), (2, -2),
)
C2_LEFT_FIRST = (
    (0, 0), (-1, 0), (1, 0), (0, -1), (-1, -1), (1, -1),
    (-2, 0), (2, 0),
)
# Transitions assigned R in the source. ASC uses R=left-first;
# C2_sym / DRS_weak use R=right-first.
R_TRANSITIONS = {(0, 1), (3, 0), (1, 2), (2, 3)}


def center_delta(rule, piece, orientation):
    centers = {
        "techmino-ars-z": ARS_Z,
        "techmino-asc": ASC,
        "techmino-drs-weak": DRS,
    }.get(rule, {})
    return next((values[orientation] for pieces, values in centers.items() if piece in pieces), (0, 0))


def techmino_candidates(rule, piece, start, end, allow_upward=True):
    """Return (base-position adjustment, ordered kick tests) in screen coordinates.

    A center adjustment is distinct from a kick: the source filters positive
    vertical kick offsets when the lock-refresh budget is exhausted.
    """
    sx, sy = center_delta(rule, piece, start)
    ex, ey = center_delta(rule, piece, end)
    assert (sx - ex) % 2 == (sy - ey) % 2 == 0
    shift = ((sx - ex) // 2, (sy - ey) // 2)

    if rule == "techmino-ars-z":
        values = ((0, 0), (0, 1), (0, 2)) if piece == "I" else ((0, 0), (1, 0), (-1, 0))
    elif rule == "techmino-asc":
        values = ASC_LEFT_FIRST
        if (start, end) not in R_TRANSITIONS:
            values = tuple((-x, y) for x, y in values)
    elif rule == "techmino-c2":
        values = C2_LEFT_FIRST
    elif rule in ("techmino-c2-sym", "techmino-drs-weak"):
        if piece == "O":
            values = ((0, 0),)
        else:
            values = C2_LEFT_FIRST if rule == "techmino-c2-sym" else C2_LEFT_FIRST[:6]
            if piece in "SL":
                # Techmino mirrors Z/J: reverse both orientations and x.
                if (-start % 4, -end % 4) not in R_TRANSITIONS:
                    values = tuple((-x, y) for x, y in values)
            elif (start, end) in R_TRANSITIONS:
                values = tuple((-x, y) for x, y in values)
    else:
        raise ValueError(f"unknown Techmino rule {rule}")
    return shift, tuple((x, -y) for x, y in values if allow_upward or y <= 0)
