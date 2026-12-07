from catalog.layout import Grid, LayoutDraft, Mark, Orientation, PressAction


TRANSFORMS = frozenset({'identity', 'reflect_x', 'reflect_y', 'rotate_180'})


class LayoutError(ValueError):
    def __init__(self, field, message):
        self.field = field
        super().__init__(f'{field}：{message}')


def valid_label(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and value == value.strip() and value.isprintable()


def _label(value, field):
    if not valid_label(value):
        raise LayoutError(field, '需要 1 至 80 个可打印字符，首尾不能留空格')
    return value


def _fields(value, field, required, optional=()):
    if not isinstance(value, dict):
        raise LayoutError(field, '应为 JSON 对象')
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if missing:
        raise LayoutError(field, f'缺少字段 {", ".join(sorted(missing))}')
    if unknown:
        raise LayoutError(field, f'未知字段 {", ".join(sorted(unknown))}')
    return value


def _array(value, field):
    if not isinstance(value, (list, tuple)):
        raise LayoutError(field, '应为数组')
    return value


def _cell(value, field):
    pair = _array(value, field)
    if len(pair) != 2 or any(type(part) is not int for part in pair):
        raise LayoutError(field, '应为两个整数坐标')
    return tuple(pair)


def _region(value, field):
    return tuple(_cell(cell, f'{field}[{index}]') for index, cell in enumerate(_array(value, field)))


def _parse_action(raw, field):
    regions = ('requires_ink', 'requires_blank', 'read_window', 'cover')
    references = ('requires_marks', 'orientations')
    item = _fields(raw, field, ('id', 'ink'), regions + references)
    values = {key: _region(item.get(key, []), f'{field}.{key}') for key in regions}
    for key in references:
        values[key] = tuple(_array(item.get(key, []), f'{field}.{key}'))
    return PressAction(item['id'], _region(item['ink'], f'{field}.ink'), **values)


def parse_layout(raw):
    fields = ('id', 'title', 'grid', 'marks', 'orientations', 'target', 'actions')
    document = _fields(raw, 'layout', fields)
    grid = Grid(**_fields(document['grid'], 'grid', ('width', 'height')))
    marks = []
    for index, raw_mark in enumerate(_array(document['marks'], 'marks')):
        field = f'marks[{index}]'
        mark = _fields(raw_mark, field, ('id', 'cell'))
        marks.append(Mark(mark['id'], _cell(mark['cell'], f'{field}.cell')))
    orientations = []
    for index, item in enumerate(_array(document['orientations'], 'orientations')):
        fields = _fields(item, f'orientations[{index}]', ('id',), ('transform',))
        orientations.append(Orientation(**fields))
    actions = tuple(
        _parse_action(item, f'actions[{index}]')
        for index, item in enumerate(_array(document['actions'], 'actions'))
    )
    draft = LayoutDraft(
        document['id'], document['title'], grid, tuple(marks), tuple(orientations),
        _region(document['target'], 'target'), actions,
    )
    validate_layout(draft)
    return draft


def _unique_labels(values, field):
    seen = set()
    for index, value in enumerate(values):
        label = _label(value, f'{field}[{index}]')
        if label in seen:
            raise LayoutError(field, f'重复标识 {label}')
        seen.add(label)
    return seen


def _check_cell(grid, cell, field):
    if not grid.contains(cell):
        raise LayoutError(field, f'坐标 {cell} 越界或不是整数格')


def _check_region(grid, cells, field):
    seen = set()
    for index, cell in enumerate(cells):
        _check_cell(grid, cell, f'{field}[{index}]')
        if cell in seen:
            raise LayoutError(field, f'重复格 {cell}')
        seen.add(cell)


def validate_layout(draft: LayoutDraft) -> None:
    _label(draft.id, 'id')
    _label(draft.title, 'title')
    grid = draft.grid
    for field in ('width', 'height'):
        value = getattr(grid, field)
        if type(value) is not int or value <= 0:
            raise LayoutError(f'grid.{field}', '需要正整数')
    if not draft.orientations or not draft.target or not draft.actions:
        raise LayoutError('layout', '至少需要一个背向、一格指定印区和一个动作')
    mark_ids = _unique_labels((mark.id for mark in draft.marks), 'marks.id')
    sides = _unique_labels((side.id for side in draft.orientations), 'orientations.id')
    _unique_labels((action.id for action in draft.actions), 'actions.id')
    for index, mark in enumerate(draft.marks):
        _check_cell(grid, mark.cell, f'marks[{index}].cell')
    for index, side in enumerate(draft.orientations):
        if not isinstance(side.transform, str) or side.transform not in TRANSFORMS:
            raise LayoutError(f'orientations[{index}].transform', '未知背向映射')
    _check_region(grid, draft.target, 'target')
    for index, action in enumerate(draft.actions):
        field = f'actions[{index}]'
        for region in ('ink', 'requires_ink', 'requires_blank', 'read_window', 'cover'):
            _check_region(grid, getattr(action, region), f'{field}.{region}')
        if set(action.requires_ink).intersection(action.requires_blank):
            raise LayoutError(field, '同一格不能同时要求已印和空白')
        unknown_marks = _unique_labels(action.requires_marks, f'{field}.requires_marks') - mark_ids
        if unknown_marks:
            raise LayoutError(f'{field}.requires_marks', f'未知标记 {", ".join(sorted(unknown_marks))}')
        unknown_sides = _unique_labels(action.orientations, f'{field}.orientations') - sides
        if unknown_sides:
            raise LayoutError(f'{field}.orientations', f'未知背向 {", ".join(sorted(unknown_sides))}')
