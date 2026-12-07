import json
from dataclasses import dataclass

from catalog.layout import FrozenEdition, Cell
from proof.guidance import next_action
from proof.plate import PhysicalState, visible_marks
from proof.readings import Reading, normalize_reading

RED = 'red'
BLUE = 'blue'
COLORS = (RED, BLUE)
COLOR_TEXT = {RED: '红', BLUE: '蓝'}


@dataclass(frozen=True)
class ReadingGroup:
    """一种完整检窗读数，以及在未压纸面上产生该读数的全部背向实况。"""

    reading: Reading
    orientations: tuple[str, ...]
    color: str


@dataclass(frozen=True)
class ClipRule:
    """开件时固定的夹色规则：每种完整读数对应红或蓝，相同读数同色。"""

    groups: tuple[ReadingGroup, ...]

    def color_for(self, reading: Reading) -> str | None:
        for group in self.groups:
            if group.reading == reading:
                return group.color
        return None

    def orientations_for_color(self, color: str) -> tuple[str, ...]:
        result = []
        for group in self.groups:
            if group.color == color:
                result.extend(group.orientations)
        return tuple(result)

    def to_json(self) -> str:
        payload = [
            {
                'reading': [[x, y, mark] for x, y, mark in group.reading],
                'color': group.color,
                'orientations': list(group.orientations),
            }
            for group in self.groups
        ]
        return json.dumps(payload, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> 'ClipRule':
        groups = []
        for item in json.loads(text):
            reading = normalize_reading(item['reading'])
            groups.append(ReadingGroup(reading, tuple(item['orientations']), item['color']))
        return cls(tuple(groups))


def window_reading(edition: FrozenEdition, state: PhysicalState, window: tuple[Cell, ...]) -> Reading:
    """未压时某背向实况在检窗格内可见的全部标记读数（规范顺序）。"""
    window_set = frozenset(window)
    entries = [
        (mark.cell[0], mark.cell[1], mark.id)
        for mark in visible_marks(edition, state)
        if mark.cell in window_set
    ]
    return normalize_reading(entries)


def build_reading_groups(edition: FrozenEdition, window: tuple[Cell, ...]) -> tuple[ReadingGroup, ...]:
    """按规范读数排序，汇总每种完整读数相容的全部背向。"""
    grouped: dict[Reading, list[str]] = {}
    for side in edition.draft.orientations:
        reading = window_reading(edition, PhysicalState(side), window)
        grouped.setdefault(reading, []).append(side.id)
    return tuple(
        ReadingGroup(reading, tuple(grouped[reading]), RED)
        for reading in sorted(grouped)
    )


def color_class_solvable(edition: FrozenEdition, orientation_ids) -> bool:
    """某色涵盖的全部实况能否只凭后续读窗读数走完（规划器不看检窗原读）。"""
    wanted = frozenset(orientation_ids)
    candidates = frozenset(
        PhysicalState(side)
        for side in edition.draft.orientations
        if side.id in wanted
    )
    if not candidates:
        return False
    result = next_action(edition, candidates)
    return result.status in ('ready', 'complete')


def _rule_from_assignment(groups, assignment):
    return ClipRule(tuple(
        ReadingGroup(group.reading, group.orientations, color)
        for group, color in zip(groups, assignment, strict=True)
        if color is not None
    ))


def _rule_is_valid(edition, rule):
    for color in COLORS:
        ids = rule.orientations_for_color(color)
        if ids and not color_class_solvable(edition, ids):
            return False
    return True


def solve_clip_rule(edition: FrozenEdition, window: tuple[Cell, ...]) -> ClipRule | None:
    """求一个红/蓝分配，使每个色类的全部实况都有可走完的共用走法。

    按规范读数顺序逐组 DFS，红先蓝后；把某组并入某色后立即检查该色类。
    候选实况集合越大约束越强，不可解的色类再并入更多实况也不会变可解，
    因此剪枝是完备的。找到的第一个分配即开件固定规则；无解返回 None。
    小规模下再用穷举兜底，确保任何可行分配都不会因搜索实现遗漏。
    """
    groups = build_reading_groups(edition, window)
    if not groups:
        return None
    chosen: list[str | None] = [None] * len(groups)

    def search(index: int, red_ids: tuple[str, ...], blue_ids: tuple[str, ...]):
        if index == len(groups):
            return tuple(chosen)
        group = groups[index]
        for color in COLORS:
            if color == RED:
                next_ids = red_ids + group.orientations
                if not color_class_solvable(edition, next_ids):
                    continue
                chosen[index] = RED
                found = search(index + 1, next_ids, blue_ids)
            else:
                next_ids = blue_ids + group.orientations
                if not color_class_solvable(edition, next_ids):
                    continue
                chosen[index] = BLUE
                found = search(index + 1, red_ids, next_ids)
            if found is not None:
                return found
        return None

    assignment = search(0, (), ())
    if assignment is not None:
        rule = _rule_from_assignment(groups, assignment)
        if _rule_is_valid(edition, rule):
            return rule

    if len(groups) <= 12:
        from itertools import product
        for assignment in product(COLORS, repeat=len(groups)):
            rule = _rule_from_assignment(groups, assignment)
            if _rule_is_valid(edition, rule):
                return rule
    return None


def color_seed(edition: FrozenEdition, rule: ClipRule, color: str) -> frozenset[PhysicalState]:
    """压印页裁决所用初始候选：该夹色涵盖的全部背向实况（不含检窗报读筛选）。"""
    wanted = frozenset(rule.orientations_for_color(color))
    return frozenset(
        PhysicalState(side)
        for side in edition.draft.orientations
        if side.id in wanted
    )
