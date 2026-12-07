from dataclasses import dataclass


Cell = tuple[int, int]


@dataclass(frozen=True)
class Grid:
    width: int
    height: int

    def contains(self, cell: Cell) -> bool:
        if not isinstance(cell, tuple) or len(cell) != 2:
            return False
        x, y = cell
        return type(x) is int and type(y) is int and 0 <= x < self.width and 0 <= y < self.height


@dataclass(frozen=True)
class Mark:
    id: str
    cell: Cell


@dataclass(frozen=True)
class Orientation:
    id: str
    transform: str = 'identity'

    def map_cell(self, grid: Grid, cell: Cell) -> Cell:
        x, y = cell
        match self.transform:
            case 'identity':
                return x, y
            case 'reflect_x':
                return grid.width - 1 - x, y
            case 'reflect_y':
                return x, grid.height - 1 - y
            case 'rotate_180':
                return grid.width - 1 - x, grid.height - 1 - y
        raise ValueError(f'未知背向映射 {self.transform}')


@dataclass(frozen=True)
class PressAction:
    id: str
    ink: tuple[Cell, ...]
    requires_ink: tuple[Cell, ...] = ()
    requires_blank: tuple[Cell, ...] = ()
    requires_marks: tuple[str, ...] = ()
    orientations: tuple[str, ...] = ()
    read_window: tuple[Cell, ...] = ()
    cover: tuple[Cell, ...] = ()


@dataclass(frozen=True)
class LayoutDraft:
    id: str
    title: str
    grid: Grid
    marks: tuple[Mark, ...]
    orientations: tuple[Orientation, ...]
    target: tuple[Cell, ...]
    actions: tuple[PressAction, ...]


@dataclass(frozen=True)
class FrozenEdition:
    id: int
    revision: int
    draft: LayoutDraft
