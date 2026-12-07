from dataclasses import dataclass

from catalog.layout import Cell, Mark, Orientation


@dataclass(frozen=True)
class PhysicalState:
    orientation: Orientation
    inked: frozenset[Cell] = frozenset()
    covered: frozenset[Cell] = frozenset()


def initial_candidates(edition):
    return frozenset(PhysicalState(side) for side in edition.draft.orientations)


def required_cells(edition, state):
    draft = edition.draft
    return frozenset(state.orientation.map_cell(draft.grid, cell) for cell in draft.target)


def visible_marks(edition, state):
    draft = edition.draft
    mapped = (Mark(mark.id, state.orientation.map_cell(draft.grid, mark.cell)) for mark in draft.marks)
    return tuple(mark for mark in mapped if mark.cell not in state.covered)


def is_complete(edition, state):
    return required_cells(edition, state).issubset(state.inked)
