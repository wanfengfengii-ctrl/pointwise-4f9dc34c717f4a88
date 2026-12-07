from uuid import uuid4

from catalog.checks import valid_label
from catalog.editions import get_edition
from clip.errors import ClipConflict, ClipFormError
from clip.records import ClipPiece, ClipStore
from clip.rules import color_seed, solve_clip_rule
from clip.window import parse_window
from session.progress import WorkNotFound
from session.records import SessionStore, Work
from storage import transaction


def open_clip_piece(database, *, edition_id, class_id, work_id, window):
    """开双色夹件：校验绑定与检窗，求固定夹色规则；无解则不留任何件。

    返回 (ClipPiece, created)。同版、同课次、同件号、同检窗格重投时
    沿用已固定规则并返回原件（created=False）。
    """
    if not valid_label(work_id) or not valid_label(class_id):
        raise ClipFormError('课次和试压件号应为 1 至 80 个可打印字符，首尾不能留空格')
    if type(edition_id) is not int or edition_id <= 0:
        raise ClipFormError('需要选择有效的固定版号')
    with transaction(database, write=True):
        sessions = SessionStore(database)
        clips = ClipStore(database)
        existing = clips.get_by_work(work_id)
        if existing is not None:
            if existing.class_id != class_id or existing.edition_id != edition_id:
                raise ClipConflict('该试压件号已绑定另一组课次或固定版，绑定参数开件后不能改变')
            edition = get_edition(database, edition_id)
            cells = parse_window(window, edition.draft.grid)
            if existing.window != cells:
                raise ClipConflict('该试压件号的检窗格与开件时绑定的不同，不能改变已固定的检窗')
            return existing, False
        if sessions.get_work(work_id) is not None:
            raise ClipConflict('该试压件号已用于普通拓印件，不能改用双色夹开件')

        edition = get_edition(database, edition_id)
        cells = parse_window(window, edition.draft.grid)
        rule = solve_clip_rule(edition, cells)
        if rule is None:
            raise ClipConflict(
                '此检窗下不存在满足要求的红蓝分配：同一读数必须同色，'
                '且每色涵盖的全部实况都要有可走完的共用走法。本次申请拒绝，未留存试压件。')

        sessions.insert_work(Work(work_id, class_id, edition_id))
        piece = ClipPiece(work_id, class_id, edition_id, cells, rule, None, None, None)
        clips.insert_piece(piece)
        return piece, True


def report_inspection(database, work_id, reading):
    """登记唯一一次未压检窗实读。

    读数必须是本版本检窗下某种完整读数（即规则键）。等价重投复领原交接；
    改报或无相容实况抛 ClipConflict，且不产生任何新增记录。
    返回 (ClipPiece, replayed)。
    """
    with transaction(database, write=True):
        clips = ClipStore(database)
        piece = clips.get_by_work(work_id)
        if piece is None:
            raise WorkNotFound(f'找不到双色夹试压件 {work_id}')
        color = piece.rule.color_for(reading)
        if color is None:
            raise ClipConflict('该检窗读数在本版检窗下没有相容实况，请检窗员按原件如实报读')
        if piece.reported_reading is not None:
            if piece.reported_reading == reading:
                return piece, True
            raise ClipConflict('本件检窗已报读并固定夹色与交接号，不能改报；原交接和已办步骤仍可查')
        handoff = uuid4().hex
        clips.record_report(work_id, reading, color, handoff)
        return clips.get_by_work(work_id), False


def clip_initial_candidates(database, piece: ClipPiece):
    """压印裁决的初始候选：本件夹色涵盖的全部实况。"""
    edition = get_edition(database, piece.edition_id)
    return color_seed(edition, piece.rule, piece.color)
