import json

from clip.errors import ClipConflict, ClipFormError
from clip.records import ClipStore
from clip.rules import COLOR_TEXT
from clip.service import clip_initial_candidates, open_clip_piece, report_inspection
from proof.readings import ReadingError, normalize_reading
from session.progress import WorkNotFound
from web.pages import RequestError, hidden, link, page, positive_id, redirect, text


def clip_context(database, work_id, handoff):
    """识别双色夹件并校验交接凭据。

    普通件返回 None，沿原流程办理；双色件缺交接或交接串件抛 409，
    未知交接号抛 404。校验通过返回 ClipPiece。
    """
    piece = ClipStore(database).get_by_work(work_id or '')
    if piece is None:
        return None
    if not handoff:
        raise RequestError('双色夹试压件必须随请求提交本件交接号 handoff 后才能办理', status=409)
    owned = ClipStore(database).get_by_handoff(handoff)
    if owned is None:
        raise RequestError(f'找不到交接号 {handoff}', status=404)
    if owned.work_id != work_id:
        raise RequestError('交接号与试压件不匹配：该交接号属于另一件，禁止串用', status=409)
    return owned


def clip_seed(database, piece):
    if piece is None:
        return None
    return clip_initial_candidates(database, piece)


def parse_inspection_reading(raw):
    if raw is None or not raw.strip():
        raise ReadingError('请登记检窗格内看见的全部标记；确实没有标记时填写 []')
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise ReadingError('检窗读数需要有效的 JSON 数组，例如 [[0,0,"m"]] 或 []') from error
    return normalize_reading(value)


def _clip_credential(piece, *, element='section'):
    color_text = COLOR_TEXT[piece.color]
    return (f'<{element} class="clip-credential" data-clip-credential '
            f'data-handoff="{text(piece.handoff)}" data-color="{piece.color}">'
            f'<p>双色夹凭据：本件夹色为 <strong class="clip-color">{color_text}</strong> 色夹 · '
            f'交接号 <code class="clip-handoff">{text(piece.handoff)}</code></p>'
            f'<p class="clip-note">压印员只凭夹色和此后亲取的读窗读数，办理该色涵盖的全部实况；'
            f'本页不显示检窗原读，裁决也不按检窗报读收窄同色实况。</p></{element}>')


def render_inspect_form(piece, *, raw='', error='', status=200):
    cells = ''.join(f'<code>{text(json.dumps([x, y]))}</code> ' for x, y in piece.window)
    body = f'''
<section data-clip-inspect="{piece.work_id}" data-edition="{piece.edition_id}">
<h2>检窗登记（未压时仅检一次）</h2>
<p>试压件 <strong>{text(piece.work_id)}</strong> · 课次 {text(piece.class_id)} · 固定版 {piece.edition_id}</p>
<p>检窗格（教师选定，非空无重复）：{cells}</p>
<form id="clip-inspect-form" action="/clip/inspect" method="post">
{hidden('work', piece.work_id)}
<label for="clip-reading">这些检窗格内看见的全部标记（[x,y,标识] 数组，顺序不限）</label>
<textarea id="clip-reading" name="reading" rows="3" required
 placeholder='例如 [[0,0,"m"]]；确实没有标记时填 []'>{text(raw)}</textarea>
<p>坐标沿用纸样编辑器的零基 [x,y]；不同顺序的同一份完整读数等价。报读成功后固定夹色并发放交接号。</p>
<div class="actions"><button>提交检窗实读</button></div></form>
<p>{link('/', '返回纸样目录')}</p>
</section>'''
    return page('检窗登记', body, status=status, error=error)


def render_clip_receipt(piece, *, status=200, error=''):
    color_text = COLOR_TEXT[piece.color]
    press_link = link('/progress', '前往压印页', work=piece.work_id, handoff=piece.handoff)
    body = f'''
<section data-clip-receipt="{piece.work_id}" data-handoff="{text(piece.handoff)}"
 data-color="{piece.color}">
<h2>检窗回执 · 夹色与交接号</h2>
<p>试压件 {text(piece.work_id)} · 课次 {text(piece.class_id)} · 固定版 {piece.edition_id}</p>
<p>夹色规则已在开件时固定，本件采用 <strong class="clip-color">{color_text}</strong> 色夹
（颜色值 <code>{piece.color}</code>）。</p>
<p>交接号：<code class="clip-handoff">{text(piece.handoff)}</code>（压印页须原样提交此号）</p>
<p>{press_link}</p>
<p>{link('/clip/inspect', '重看本件检窗页', work=piece.work_id)} · {link('/', '返回纸样目录')}</p>
</section>'''
    return page('检窗回执', body, status=status, error=error)


def submit_open(database, form):
    edition_id = positive_id(form, 'edition')
    work_id = form.get('work', '')
    class_id = form.get('class', '')
    window_text = form.get('window', '')
    try:
        try:
            window = json.loads(window_text)
        except (ValueError, RecursionError) as error:
            raise ClipFormError('检窗格 window 须为有效的 JSON 数组文本') from error
        piece, _created = open_clip_piece(
            database, edition_id=edition_id, class_id=class_id,
            work_id=work_id, window=window)
    except ClipFormError as error:
        return page('双色夹开件未受理',
                    link('/', '返回纸样目录（重新选择固定版、课次、件号和检窗格）'),
                    status=422, error=str(error))
    except ClipConflict as error:
        return page('双色夹开件被拒绝',
                    f'{link("/clip/inspect", "查看拟用件的检窗页", work=work_id)} · '
                    f'{link("/", "返回纸样目录")}',
                    status=409, error=str(error))
    return redirect('/clip/inspect', work=piece.work_id)


def show_inspect(database, work_id):
    piece = ClipStore(database).get_by_work(work_id or '')
    if piece is None:
        raise WorkNotFound(f'找不到双色夹试压件 {work_id}')
    if piece.reported_reading is not None:
        return render_clip_receipt(piece)
    return render_inspect_form(piece)


def submit_inspect(database, form):
    work_id = form.get('work', '')
    piece = ClipStore(database).get_by_work(work_id or '')
    if piece is None:
        raise WorkNotFound(f'找不到双色夹试压件 {work_id}')
    raw = form.get('reading', '')
    try:
        reading = parse_inspection_reading(raw)
        updated, _replayed = report_inspection(database, work_id, reading)
    except ReadingError as error:
        return render_inspect_form(piece, raw=raw, error=str(error), status=422)
    except ClipConflict as error:
        return page('检窗报读未受理',
                    f'{link("/clip/inspect", "回到本件检窗回执或表单", work=work_id)} · '
                    f'{link("/", "返回纸样目录")}',
                    status=409, error=str(error))
    return render_clip_receipt(updated)
