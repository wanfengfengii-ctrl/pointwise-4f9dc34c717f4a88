from dataclasses import asdict
import json

from catalog.checks import LayoutError, parse_layout
from catalog.editions import EditionNotFound, freeze_edition, list_editions, save_draft
from catalog.records import EditionStore
from session.opening import OpenConflict, OpenInputError, open_work
from web.pages import link, page, positive_id, redirect, text


def show_catalog(database, selected='', *, submitted=None, message='', error='', status=200):
    store = EditionStore(database)
    drafts = store.list_drafts()
    if submitted is None:
        if selected:
            draft = store.get_draft(selected)
            if draft is None:
                raise EditionNotFound(f'找不到草稿 {selected}')
        else:
            draft = drafts[0] if drafts else None
        submitted = json.dumps(asdict(draft) if draft else {}, ensure_ascii=False, indent=2)
    drafts_list = ''.join(f'<li>{link("/", item.title, draft=item.id)}</li>' for item in drafts)
    editions = list_editions(database)
    rows = ''.join(
        f'<tr data-edition="{edition.id}"><td>{edition.id}</td><td>{text(edition.draft.title)}</td>'
        f'<td>{edition.revision}</td><td>{len(edition.draft.orientations)}</td>'
        f'<td>{len(edition.draft.target)}</td><td>{len(edition.draft.actions)}</td></tr>'
        for edition in editions
    )
    options = ''.join(
        f'<option value="{edition.id}">{edition.id} · {text(edition.draft.title)}（第 {edition.revision} 版）</option>'
        for edition in editions
    )
    return page('纸样与开件', f'''
<div class="columns"><section><h2>纸样编辑</h2><ul class="drafts">{drafts_list}</ul>
<form id="edition-form" action="/edition" method="post">
<label for="layout">格版定义（JSON）</label><textarea id="layout" name="layout" rows="20" required>{text(submitted)}</textarea>
<div class="actions"><button name="operation" value="save">保存草稿</button>
<button name="operation" value="freeze">冻结当前内容</button></div></form></section>
<section><h2>固定样板</h2><div class="scroll"><table><thead><tr><th>版号</th><th>纸样</th><th>修订</th>
<th>背向数</th><th>印区格</th><th>动作数</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>开试压件</h2><form id="open-form" action="/open" method="post">
<label>固定版<select name="edition" required>{options}</select></label>
<label>课次<input name="class" maxlength="80" required></label>
<label>试压件号<input name="work" maxlength="80" required></label><button>打开试压台</button></form>
<h2>双色夹开件（检窗）</h2><form id="clip-open-form" action="/clip/open" method="post">
<label>固定版<select name="edition" required>{options}</select></label>
<label>课次<input name="class" maxlength="80" required></label>
<label>试压件号<input name="work" maxlength="80" required></label>
<label>非空检窗格（JSON 格数组，零基 [x,y]，无重复）
<textarea name="window" rows="2" required placeholder='[[0,0],[2,0],[0,2],[2,2]]'></textarea></label>
<p class="clip-hint">开件时按每种完整检窗读数预定红/蓝夹色：相同读数同色，每色涵盖的实况都须有可走完的共用走法；有解才开件，无解返回 409 且不留件。</p>
<button>开件并预定夹色</button></form>
<h2>课次复核</h2><form id="class-form" action="/class" method="get">
<label>课次<input name="class" maxlength="80" required></label><button>查看已封样件</button></form>
</section></div>''', status=status, notice=message, error=error)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise LayoutError('layout', f'重复字段 {key}')
        result[key] = value
    return result


def submit_edition(database, form):
    raw = form.get('layout', '')
    try:
        draft = parse_layout(json.loads(raw, object_pairs_hook=_unique_object))
        operation = form.get('operation')
        if operation == 'save':
            save_draft(database, draft)
            message = f'已保存草稿 {draft.id}'
        elif operation == 'freeze':
            summary = freeze_edition(database, draft.id, submitted=draft)
            message = (f'已冻结固定版 {summary.edition.id}。{summary.candidate_count} 种背向，'
                       f'{summary.target_count} 个印区格，{summary.action_count} 个动作。')
        else:
            raise LayoutError('operation', '请选择保存或冻结')
    except json.JSONDecodeError as error:
        return show_catalog(database, submitted=raw, status=422,
                            error=f'第 {error.lineno} 行第 {error.colno} 列的 JSON 无法解析')
    except (ValueError, RecursionError) as error:
        return show_catalog(database, submitted=raw, status=422, error=str(error))
    return show_catalog(database, selected=draft.id, message=message)


def submit_open(database, form):
    edition_id = positive_id(form, 'edition')
    work_id = form.get('work', '')
    try:
        work = open_work(database, work_id, form.get('class', ''), edition_id)
    except OpenConflict as error:
        return page('未能开件', link('/progress', '返回原试压件', work=work_id), status=409, error=str(error))
    except OpenInputError as error:
        return show_catalog(database, status=422, error=str(error))
    return redirect('/progress', work=work.id)
