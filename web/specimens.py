import json

from archive.class_index import list_class_specimens
from archive.eligibility import IneligibleWork
from archive.readback import read_specimen
from archive.seal import seal_work
from catalog.checks import valid_label
from web.pages import RequestError, link, page, redirect, text


def submit_seal(database, form):
    work_id = form.get('work', '')
    try:
        specimen = seal_work(database, work_id)
    except IneligibleWork as error:
        return page('暂不能封样', link('/progress', '返回试压台', work=work_id), status=409, error=str(error))
    return redirect('/specimen', specimen=specimen.id)


def show_class_index(database, class_id):
    if not valid_label(class_id):
        raise RequestError('请输入课次')
    entries = list_class_specimens(database, class_id)
    rows = ''.join(
        f'<li data-specimen="{entry.specimen_id}">'
        f'{link("/specimen", f"样件 {entry.specimen_id}", specimen=entry.specimen_id)} · {text(entry.work_id)}'
        f' · {text(entry.title)} · 固定版 {entry.edition_id}</li>'
        for entry in entries
    )
    listing = f'<ol>{rows}</ol>' if rows else '<p>本课次尚无已封样件。</p>'
    return page('课次样件', f'<section data-count="{len(entries)}"><h2>{text(class_id)}</h2>{listing}</section>')


def show_specimen(database, specimen_id):
    specimen = read_specimen(database, specimen_id)
    steps = []
    for step in specimen.steps:
        reading = text(json.dumps(step.reading, ensure_ascii=False))
        steps.append(f'<li data-step="{step.position}" data-action="{text(step.action_id)}" '
                     f'data-original="{step.instruction_id}" data-reading="{reading}">'
                     f'{text(step.action_id)} · 原指令 {step.instruction_id} · <code>{reading}</code></li>')
    edition = specimen.edition
    class_link = link('/class', '返回课次', **{'class': specimen.class_id})
    return page('封存样件', f'''
<section data-filed="{specimen.id}" data-edition="{edition.id}" data-revision="{edition.revision}">
<h2>样件 {specimen.id} · {text(edition.draft.title)}</h2>
<p>试压件 {text(specimen.work_id)} · 课次 {text(specimen.class_id)} · 固定版 {edition.id} · 修订 {edition.revision}</p>
<h3>按实压顺序</h3><ol>{''.join(steps)}</ol><p>{class_link}</p></section>''')
