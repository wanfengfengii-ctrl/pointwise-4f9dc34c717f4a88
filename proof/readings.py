from proof.impression import apply_impression
from proof.plate import visible_marks


Reading = tuple[tuple[int, int, str], ...]


class ReadingError(ValueError):
    pass


def normalize_reading(raw) -> Reading:
    if raw is None:
        raise ReadingError('请输入实测读数，无标记时填写 []')
    if not isinstance(raw, (list, tuple)):
        raise ReadingError('读数须为 [x,y,标识] 组成的数组')
    entries = set()
    for row in raw:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ReadingError('每项读数需要 x、y 和标识')
        x, y, mark = row
        if type(x) is not int or type(y) is not int or x < 0 or y < 0:
            raise ReadingError('读数坐标须为非负整数格')
        if not isinstance(mark, str) or not mark or not mark.isprintable():
            raise ReadingError('读数标识应为非空的可打印文本')
        entry = (x, y, mark)
        if entry in entries:
            raise ReadingError('同一项读数不能重复')
        entries.add(entry)
    return tuple(sorted(entries, key=lambda entry: (entry[1], entry[0], entry[2])))


def observe_impression(edition, state, action):
    after = apply_impression(edition, state, action)
    window = frozenset(action.read_window)
    reading = normalize_reading([
        (*mark.cell, mark.id) for mark in visible_marks(edition, after) if mark.cell in window
    ])
    return reading, after


def group_outcomes(edition, candidates, action):
    groups = {}
    for state in candidates:
        reading, after = observe_impression(edition, state, action)
        groups.setdefault(reading, set()).add(after)
    return {reading: frozenset(states) for reading, states in groups.items()}


def condition_on_reading(edition, candidates, action, reading):
    reading = normalize_reading(reading)
    group = group_outcomes(edition, candidates, action).get(reading)
    if group is None:
        raise ReadingError('读数与原指令及压前记录不相容')
    return group
