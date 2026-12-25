"""Generate a larger, unlabeled benchmark of contrastive spin decisions.

Each board is a zero-, one- or two-cell local variant of a curated D5 cavity;
we mirror every included case. The same nearby reachable starting placement
may be used for both quarter-turn directions and across counterfactual
boards. No rotation engine is consulted when generating or sampling cases.

Geometry classes describe the nominal pivot turn and the existence of a
nearby insertion witness, not whether a player *should* choose a spin:

* nominal_clear: the unshifted quarter turn occupies only free cells.
* nearby_insertion_available: within two cells of the start anchor, a legal
  target footprint lies under a fixed overhang, above fixed support and
  cannot be reached from the top by left/right/down alone.
* nearby_regular_available: at least one nearby legal target placement is
  reachable from the top by left/right/down alone (not proof that a game can
  rotate there).

We select a deterministic, diverse sample of 60 base inputs per source
cavity (and their mirrors), prioritizing one-cell geometry counterfactuals,
contrasting directions and balance across the four nominal/insertion
classes. Exact duplicate inputs, including D5 inputs, are excluded. No
witness coordinates, correct answer, or score are assigned.
"""

import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from dataset2 import has_annotations
from dataset5 import (
    HEIGHT, WIDTH, LAYOUTS, MIRROR_DIRECTION, MIRROR_PIECE, TEMPLATES,
    cases as curated_cases, close_footprints, connected_to_floor, footprint,
    interior,
)
from rotation_benchmark.geometry import DIRECTIONS
from rotation_benchmark.io import ROOT, write_jsonl

DATASET_PATH = "datasets/06-spin-decisions/cases.jsonl"
BASE_CASES_PER_TEMPLATE = 60
MAX_SHIFT = 2
GEOMETRY_CLASSES = (
    "clear-with-insertion", "clear-no-insertion",
    "blocked-with-insertion", "blocked-no-insertion",
)


def geometry_class(nominal_clear, insertion_available):
    return (("clear" if nominal_clear else "blocked") +
            ("-with-insertion" if insertion_available else "-no-insertion"))


@lru_cache(maxsize=None)
def placements(piece, orientation):
    """All in-bounds anchors and their cell sets; independent of the board."""
    layout = LAYOUTS[piece, orientation]
    left = -min(x for x, _ in layout)
    right = WIDTH - 1 - max(x for x, _ in layout)
    top = -min(y for _, y in layout)
    bottom = HEIGHT - 1 - max(y for _, y in layout)
    return {(x, y): frozenset((x + u, y + v) for u, v in layout)
            for x in range(left, right + 1) for y in range(top, bottom + 1)}


@lru_cache(maxsize=None)
def interior_anchors(piece, orientation):
    return frozenset(anchor for anchor, cells in placements(piece, orientation).items()
                     if interior(cells))


def fixed_cells(board):
    return frozenset((x, y) for y, row in enumerate(board) for x, cell in enumerate(row) if cell == "#")


def shifted(cells, dx, dy):
    return {(x + dx, y + dy) for x, y in cells}


def translation_reachable(legal_anchors, top_y):
    """Reachability graph for fixed orientation, translating down/sideways."""
    seeds = sorted(anchor for anchor in legal_anchors if anchor[1] == top_y)
    queue, seen = deque(seeds), set(seeds)
    while queue:
        x, y = queue.popleft()
        for neighbor in ((x - 1, y), (x + 1, y), (x, y + 1)):
            if neighbor in legal_anchors and neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return frozenset(seen)


@dataclass(frozen=True)
class BoardGeometry:
    blocks: frozenset
    legal: tuple
    reachable: tuple
    insertions: tuple


def analyze_board(board, piece):
    blocks = fixed_cells(board)
    legal, reachable, insertions = [], [], []
    for orientation in range(4):
        all_positions = placements(piece, orientation)
        free = frozenset(anchor for anchor, cells in all_positions.items() if not cells & blocks)
        reached = translation_reachable(free, -min(y for _, y in LAYOUTS[piece, orientation]))
        tucked = frozenset(anchor for anchor in free & interior_anchors(piece, orientation) - reached
                           if shifted(all_positions[anchor], 0, -1) & blocks
                           and shifted(all_positions[anchor], 0, 1) & blocks)
        legal.append(free)
        reachable.append(reached)
        insertions.append(tucked)
    return BoardGeometry(blocks, tuple(legal), tuple(reachable), tuple(insertions))


@lru_cache(maxsize=None)
def nearby_targets(piece, start_orientation, anchor, direction):
    """Interior placements with the requested orientation and nearby pivot."""
    end = (start_orientation + DIRECTIONS[direction]) % 4
    start_cells = placements(piece, start_orientation)[anchor]
    ax, ay = anchor
    return frozenset((x, y)
                     for x in range(ax - MAX_SHIFT, ax + MAX_SHIFT + 1)
                     for y in range(ay - MAX_SHIFT, ay + MAX_SHIFT + 1)
                     if (x, y) in interior_anchors(piece, end)
                     and close_footprints(start_cells, placements(piece, end)[(x, y)]))


def geometry_flags(board, piece, orientation, anchor, direction, analysis=None):
    if analysis is None:
        analysis = analyze_board(board, piece)
    end = (orientation + DIRECTIONS[direction]) % 4
    target_pool = nearby_targets(piece, orientation, anchor, direction)
    nominal = anchor in analysis.legal[end]
    insertion = bool(target_pool & analysis.insertions[end])
    regular = bool(target_pool & analysis.reachable[end])
    any_legal = bool(target_pool & analysis.legal[end])
    return nominal, insertion, regular, any_legal


def edits_for(template):
    """Flip cavity cells and their immediate neighborhood, locally.

    A two-cell edit must consist of nearby cells, not two remote edits.
    Changes touch only the interior of the board and both fixed banks must
    remain connected to the bottom row with no pre-existing full lines.
    """
    board = tuple(template.board())
    cavity = footprint(template.piece, template.target_orientation, template.target_anchor)
    neighborhood = sorted({(x + dx, y + dy) for x, y in cavity
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                           if 0 < x + dx < WIDTH - 1 and 0 < y + dy < HEIGHT - 1})
    yield (), board
    for count in (1, 2):
        for positions in combinations(neighborhood, count):
            if count == 2:
                (x, y), (u, v) = positions
                if abs(x - u) + abs(y - v) > 2:
                    continue
            changes = tuple((x, y, "open" if board[y][x] == "#" else "fill") for x, y in positions)
            variant = [list(row) for row in board]
            for x, y, action in changes:
                variant[y][x] = "." if action == "open" else "#"
            variant = tuple("".join(row) for row in variant)
            if all("." in row for row in variant) and connected_to_floor(variant):
                yield changes, variant


def variant_code(edits):
    return "base" if not edits else "-".join(
        f"{'o' if action == 'open' else 'f'}{x:02d}{y:02d}" for x, y, action in edits
    )


@dataclass(frozen=True)
class Context:
    orientation: int
    anchor: tuple
    direction: str
    # Footprints at the start and nominal target, plus their adjacent cells.
    contact_region: frozenset

    @property
    def key(self):
        return self.orientation, self.anchor, self.direction


def contexts(template):
    piece = template.piece
    ax, ay = template.target_anchor
    reference = footprint(piece, template.target_orientation, template.target_anchor)
    for orientation in range(4):
        for x in range(ax - MAX_SHIFT, ax + MAX_SHIFT + 1):
            for y in range(ay - MAX_SHIFT, ay + MAX_SHIFT + 1):
                anchor = (x, y)
                if anchor not in interior_anchors(piece, orientation):
                    continue
                start = placements(piece, orientation)[anchor]
                if not close_footprints(start, reference):
                    continue
                for direction, turn in DIRECTIONS.items():
                    end = (orientation + turn) % 4
                    if anchor not in interior_anchors(piece, end):
                        continue
                    nominal = placements(piece, end)[anchor]
                    region = start | nominal
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        region = region | shifted(start | nominal, dx, dy)
                    yield Context(orientation, anchor, direction, frozenset(region))


@dataclass(frozen=True)
class Candidate:
    template: str
    source_subtype: str
    piece: str
    board: tuple
    edits: tuple
    orientation: int
    anchor: tuple
    direction: str
    flags: tuple

    @property
    def context(self):
        return self.orientation, self.anchor, self.direction

    @property
    def class_name(self):
        return geometry_class(*self.flags[:2])

    @property
    def key(self):
        return self.edits, self.context

    def input_key(self, reflected=False):
        if reflected:
            return (tuple(row[::-1] for row in self.board),
                    MIRROR_PIECE.get(self.piece, self.piece), (-self.orientation) % 4,
                    tuple(sorted((WIDTH - 1 - x, y) for x, y in placements(self.piece, self.orientation)[self.anchor])),
                    MIRROR_DIRECTION[self.direction])
        return (self.board, self.piece, self.orientation,
                tuple(sorted(placements(self.piece, self.orientation)[self.anchor])), self.direction)


def input_key(row):
    return (tuple(row["board"]), row["piece"], row["orientation"],
            tuple(sorted(map(tuple, row["cells"]))), row["direction"])


def candidate_pool(template):
    start_contexts = tuple(contexts(template))
    for edits, board in edits_for(template):
        analysis = analyze_board(board, template.piece)
        for ctx in start_contexts:
            if ctx.anchor not in analysis.reachable[ctx.orientation]:
                continue
            # Exclude unobstructed distant-air inputs; require stack contact
            # for the source or its nominal rotation footprint.
            if not ctx.contact_region & analysis.blocks:
                continue
            flags = geometry_flags(board, template.piece, ctx.orientation, ctx.anchor,
                                   ctx.direction, analysis)
            yield Candidate(template.name, template.subtype, template.piece, board,
                            edits, ctx.orientation, ctx.anchor, ctx.direction, flags)


class Sampler:
    """Select balanced variants, preserving single-cell and direction contrasts."""
    def __init__(self, candidates, seen):
        self.seen = seen
        self.candidates = [c for c in candidates if self.available(c)]
        self.selected = []
        self.classes = Counter()
        self.variants = Counter()
        self.contexts = Counter()
        self.directions = Counter()
        self.edit_counts = Counter()

    def available(self, candidate):
        keys = candidate.input_key(), candidate.input_key(True)
        return keys[0] != keys[1] and all(key not in self.seen for key in keys)

    def add(self, candidate):
        if not self.available(candidate):
            return False
        self.seen.update((candidate.input_key(), candidate.input_key(True)))
        self.selected.append(candidate)
        self.classes[candidate.class_name] += 1
        self.variants[candidate.edits] += 1
        self.contexts[candidate.context] += 1
        self.directions[candidate.direction] += 1
        self.edit_counts[len(candidate.edits)] += 1
        return True

    def pairs(self, kind):
        lookup = {candidate.key: candidate for candidate in self.candidates}
        pairs = []
        for candidate in self.candidates:
            if kind == "edit":
                neighbors = [lookup.get((candidate.edits[:i] + candidate.edits[i + 1:], candidate.context))
                             for i in range(len(candidate.edits))]
            elif candidate.direction == "CW":
                neighbors = [lookup.get((candidate.edits, (candidate.orientation, candidate.anchor, "CCW")))]
            else:
                neighbors = []
            pairs.extend((candidate, other) for other in neighbors
                         if other is not None and candidate.class_name != other.class_name)
        return pairs

    def add_contrasts(self, kind, limit):
        # Each pair is matched in start/direction with exactly one board edit,
        # or in board/start with only the requested direction changed.
        pairs = self.pairs(kind)
        for _ in range(limit):
            eligible = [(a, b) for a, b in pairs
                        if self.available(a) and self.available(b)
                        and (self.contexts[a.context] < 3 and self.contexts[b.context] < 3)
                        and (self.variants[a.edits] < 3 and self.variants[b.edits] < 3)
                        and len({a.input_key(), a.input_key(True), b.input_key(), b.input_key(True)}) == 4]
            if not eligible:
                break
            a, b = min(eligible, key=lambda pair: (
                self.classes[pair[0].class_name] + self.classes[pair[1].class_name],
                # A change in insertion availability takes priority over only
                # a change in whether the nominal result is blocked.
                pair[0].flags[1] == pair[1].flags[1],
                self.contexts[pair[0].context] + self.contexts[pair[1].context],
                self.variants[pair[0].edits] + self.variants[pair[1].edits],
                self.directions[pair[0].direction] + self.directions[pair[1].direction],
                len(pair[0].edits) + len(pair[1].edits),
                pair[0].key, pair[1].key,
            ))
            self.add(a)
            self.add(b)

    def fill(self, limit):
        while len(self.selected) < limit:
            available = [c for c in self.candidates if self.available(c)]
            if not available:
                break
            chosen = min(available, key=lambda c: (
                self.classes[c.class_name], self.variants[c.edits],
                self.contexts[c.context], self.directions[c.direction],
                self.edit_counts[len(c.edits)], c.key,
            ))
            self.add(chosen)
        return self.selected


@lru_cache(maxsize=4)
def sample(base_cases_per_template=BASE_CASES_PER_TEMPLATE):
    if base_cases_per_template < 1:
        raise ValueError("base cases per template must be positive")
    seen = {input_key(row) for row in curated_cases()}
    selected = []
    for template in TEMPLATES:
        sampler = Sampler(candidate_pool(template), seen)
        sampler.add_contrasts("edit", min(10, base_cases_per_template // 3))
        sampler.add_contrasts("direction", min(5, (base_cases_per_template - len(sampler.selected)) // 2))
        chosen = sampler.fill(base_cases_per_template)
        if len(chosen) != base_cases_per_template:
            raise ValueError(f"Insufficient distinct base cases for {template.name}: "
                             f"{len(chosen)} available, {base_cases_per_template} requested")
        selected.extend(chosen)
    return tuple(selected)


def cases(base_cases_per_template=BASE_CASES_PER_TEMPLATE):
    for candidate in sample(base_cases_per_template):
        x, y = candidate.anchor
        variant = variant_code(candidate.edits)
        context = f"{candidate.orientation}-{x:02d}-{y:02d}-{candidate.direction}"
        pair_id = f"D6-{candidate.template}-{variant}-{context}"
        for reflected in (False, True):
            board, piece, orientation, cells, direction = candidate.input_key(reflected)
            side = "mirror" if reflected else "base"
            edits = [{"x": WIDTH - 1 - x if reflected else x, "y": y, "action": action}
                     for x, y, action in candidate.edits]
            yield {
                "id": f"{pair_id}-{side}",
                "board": list(board),
                "piece": piece,
                "orientation": orientation,
                "cells": list(cells),
                "direction": direction,
                "source_template": candidate.template,
                "source_subtype": candidate.source_subtype,
                "variant": variant,
                "edits": edits,
                "edit_count": len(edits),
                "match_id": f"D6-{candidate.template}-match-{context}-{side}",
                "direction_pair_id": f"D6-{candidate.template}-{variant}-{candidate.orientation}-{x:02d}-{y:02d}-{side}",
                "pair_id": pair_id,
                "mirrored": reflected,
                "nominal_clear": candidate.flags[0],
                "nearby_insertion_available": candidate.flags[1],
                "nearby_regular_available": candidate.flags[2],
                "nearby_legal_available": candidate.flags[3],
                "geometry_class": candidate.class_name,
                "expected": [],
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="overwrite manually annotated source cases; edited copy is retained")
    parser.add_argument("--base-cases-per-template", type=int, default=BASE_CASES_PER_TEMPLATE,
                        help="number of base inputs per cavity template (each is mirrored; default: 60)")
    args = parser.parse_args()
    if args.base_cases_per_template < 1:
        parser.error("--base-cases-per-template must be positive")
    path = ROOT / DATASET_PATH
    if (has_annotations(path) or has_annotations(path.with_name("cases.edited.jsonl"))) and not args.force:
        parser.error("existing source or edited copy contains annotations; use --force to regenerate the source")
    try:
        rows = list(cases(args.base_cases_per_template))
    except ValueError as error:
        parser.error(str(error))
    write_jsonl(DATASET_PATH, rows)


if __name__ == "__main__":
    main()
