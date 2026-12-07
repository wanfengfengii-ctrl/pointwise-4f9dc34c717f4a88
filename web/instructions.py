import json
from uuid import uuid4

from session.issuance import IssueInputError, issue_step
from session.progress import get_progress
from web.pages import RequestError, hidden, link, page, redirect, text


STATUS_TEXT = {
    'ready': '可领取下一步',
    'pending': '已有待回填指令',
    'complete': '已确认齐备，可以封样',
    'blocked': '不可继续，当前没有共同走法',
}


def render_instruction(edition, instruction, *, raw=None):
    action = next(item for item in edition.draft.actions if item.id == instruction.action_id)
    identity = hidden('work', instruction.work_id) + hidden('instruction', instruction.id)
    reading_text = '' if raw is None else raw
    return f'''
<article class="instruction" data-instruction="{instruction.id}" data-action="{text(action.id)}"
 data-before="{instruction.before_position}" data-edition="{instruction.edition_id}">
<h2>实作指令 {instruction.id} · {text(action.id)}</h2>
<p>固定版 {instruction.edition_id}，压前已确认 {instruction.before_position} 步。</p>
<dl><dt>落墨格</dt><dd><code>{text(json.dumps(action.ink))}</code></dd>
<dt>读窗</dt><dd><code>{text(json.dumps(action.read_window))}</code></dd>
<dt>本步遮挡</dt><dd><code>{text(json.dumps(action.cover))}</code></dd></dl>
<form id="pressed-form" action="/observation" method="post">{identity}{hidden('outcome', 'pressed')}
<label>实际标记读数<input name="reading" value="{text(reading_text)}" placeholder='[[0,0,"b"]]' required></label>
<p>依次填写列、行和标识。没有可见标记时填写 <code>[]</code>。</p><button>确认实压读数</button></form>
<form id="unpressed-form" action="/observation" method="post">{identity}{hidden('outcome', 'unpressed')}
<button class="secondary">明确报告未压</button></form></article>'''


def _issue_form(work_id):
    return (f'<form id="issue-form" action="/issue" method="post">{hidden("work", work_id)}'
            f'{hidden("request_id", uuid4().hex)}<button>领取当前指令</button></form>')


def _render_progress(view, *, status=200, error=''):
    proof = view.snapshot
    work = proof.work
    draft = proof.edition.draft
    marks = ', '.join(f'{mark.id} {mark.cell}' for mark in draft.marks) or '无'
    targets = ''.join(
        f'<li>{text(side.id)} <code>{text(json.dumps([side.map_cell(draft.grid, cell) for cell in draft.target]))}</code></li>'
        for side in draft.orientations
    )
    history = ''.join(
        f'<li data-press="{event.position}">原指令 {event.instruction_id} · {text(event.action_id)} '
        f'<code>{text(json.dumps(event.reading, ensure_ascii=False))}</code></li>'
        for event in proof.confirmations
    )
    current = ''
    if proof.pending is not None:
        current = render_instruction(proof.edition, proof.pending)
        current += _issue_form(work.id)
    elif view.status == 'ready':
        current = _issue_form(work.id)
    elif view.status == 'complete':
        current = (f'<form id="seal-form" action="/seal" method="post">{hidden("work", work.id)}'
                   '<button>封存齐备样件</button></form>')
    return page('试压台', f'''
<section data-status="{view.status}" data-confirmed="{len(proof.confirmations)}" data-edition="{work.edition_id}">
<h2>{text(work.id)} · {text(draft.title)}</h2>
<p>课次 {text(work.class_id)} · 固定版 {work.edition_id} · 修订 {proof.edition.revision}</p>
<p><strong>{STATUS_TEXT[view.status]}</strong></p>{current}
<p>{link('/progress', '刷新办理', work=work.id)} · {link('/class', '课次样件', **{'class': work.class_id})}</p>
<h2>版内定位</h2><p>网格 {draft.grid.width} × {draft.grid.height} · 原位标记 {text(marks)}</p>
<ul>{targets}</ul><h2>已确认实压</h2><ol>{history}</ol></section>''', status=status, error=error)


def show_progress(database, work_id):
    return _render_progress(get_progress(database, work_id))


def submit_issue(database, form):
    work_id = form.get('work', '')
    try:
        result = issue_step(database, work_id, form.get('request_id'))
    except IssueInputError as error:
        raise RequestError(str(error)) from error
    if result.instruction is not None:
        return redirect('/observation', work=work_id, instruction=result.instruction.id)
    if result.status == 'blocked':
        return _render_progress(get_progress(database, work_id), status=409, error=STATUS_TEXT['blocked'])
    return redirect('/progress', work=work_id)
