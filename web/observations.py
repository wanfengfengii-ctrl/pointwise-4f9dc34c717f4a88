import json

from proof.readings import ReadingError
from session.confirm import ConfirmationConflict, confirm_instruction
from session.progress import load_proof
from session.records import SessionStore
from storage import transaction
from web.clips import clip_context, clip_seed
from web.instructions import render_instruction
from web.pages import link, page, positive_id, text


def render_receipt(work_id, receipt, *, status=200, error='', handoff=''):
    reading = '' if receipt.reading is None else json.dumps(receipt.reading, ensure_ascii=False)
    message = '已确认实压' if receipt.outcome == 'pressed' else '已按未压结清'
    detail = f'<p>实测读数 <code>{text(reading)}</code></p>' if receipt.reading is not None else ''
    ending = '该步完成样件。' if receipt.status == 'complete' else '可返回当前办理。'
    continue_parameters = {'work': work_id}
    if handoff:
        continue_parameters['handoff'] = handoff
    return page('办理回执', f'''
<section data-receipt="{receipt.instruction_id}" data-outcome="{receipt.outcome}"
 data-position="{receipt.position}" data-reading="{text(reading)}">
<h2>原指令 {receipt.instruction_id} · {message}</h2>{detail}
<p>当时已确认 {receipt.position} 步。{ending}</p>
<p>{link('/progress', '继续办理', **continue_parameters)}</p></section>''', status=status, error=error)


def show_observation(database, work_id, instruction_id, handoff='', *, raw=None, error='', status=200):
    clip = clip_context(database, work_id, handoff)
    seed = clip_seed(database, clip)
    credential_handoff = clip.handoff if clip is not None and clip.handoff else ''
    with transaction(database):
        snapshot = load_proof(database, work_id, seed=seed)
        instruction = SessionStore(database).get_instruction(work_id, instruction_id)
    if instruction.receipt is not None:
        return render_receipt(work_id, instruction.receipt, status=status, error=error,
                              handoff=credential_handoff)
    continue_parameters = {'work': work_id}
    if credential_handoff:
        continue_parameters['handoff'] = credential_handoff
    return page('试压与回填',
                render_instruction(snapshot.edition, instruction, raw=raw,
                                  handoff=credential_handoff)
                + f'<p>{link("/progress", "继续办理", **continue_parameters)}</p>',
                status=status, error=error)


def submit_observation(database, form):
    work_id = form.get('work', '')
    clip = clip_context(database, work_id, form.get('handoff', ''))
    seed = clip_seed(database, clip)
    credential_handoff = clip.handoff if clip is not None and clip.handoff else ''
    instruction_id = positive_id(form, 'instruction')
    outcome = form.get('outcome', '')
    raw = form.get('reading', '')
    try:
        reading = None
        if raw.strip():
            try:
                reading = json.loads(raw)
            except (ValueError, RecursionError) as error:
                raise ReadingError('读数需要有效的 JSON 数组') from error
            if reading is None:
                raise ReadingError('实测读数须为数组，无标记时填写 []')
        result = confirm_instruction(database, work_id, instruction_id, outcome, reading, seed=seed)
    except ReadingError as error:
        return show_observation(database, work_id, instruction_id, credential_handoff,
                                raw=raw, error=str(error), status=422)
    except ConfirmationConflict as error:
        return show_observation(database, work_id, instruction_id, credential_handoff,
                                raw=raw, error=str(error), status=409)
    return render_receipt(work_id, result.receipt, handoff=credential_handoff)
