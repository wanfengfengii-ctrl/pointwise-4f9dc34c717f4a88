import json

from catalog.layout import Grid
from clip.errors import ClipFormError


def parse_window(raw, grid: Grid):
    """把表单中的 window JSON（已解析为 Python 值）校验为规范格元组。

    检窗格必须是非空、无重复、全部落在纸样网格内的零基 [x, y] 整数格。
    任何格式问题都抛 ClipFormError（HTTP 422）。
    """
    if not isinstance(raw, list) or len(raw) == 0:
        raise ClipFormError('检窗格须为非空的 [x,y] 格数组')
    cells = []
    seen = set()
    for index, item in enumerate(raw):
        field = f'window[{index}]'
        if not isinstance(item, list) or len(item) != 2:
            raise ClipFormError(f'{field} 应为两个整数坐标 [x,y]')
        x, y = item
        if type(x) is not int or type(y) is not int:
            raise ClipFormError(f'{field} 坐标须为整数（不能是布尔或小数）')
        cell = (x, y)
        if not grid.contains(cell):
            raise ClipFormError(f'{field} 坐标 {list(cell)} 超出网格 {grid.width}×{grid.height}')
        if cell in seen:
            raise ClipFormError(f'{field} 检窗格 {list(cell)} 重复，检窗格不能重复')
        seen.add(cell)
        cells.append(cell)
    return tuple(cells)


def parse_window_text(text, grid: Grid):
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise ClipFormError('检窗格 window 须为有效的 JSON 数组文本') from error
    return parse_window(raw, grid)


def encode_window(cells) -> str:
    return json.dumps([[x, y] for x, y in cells], ensure_ascii=False)
