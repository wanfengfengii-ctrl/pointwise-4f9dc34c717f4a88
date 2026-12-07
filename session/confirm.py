from dataclasses import dataclass

from proof.impression import ImpressionError
from proof.plate import is_complete
from proof.readings import ReadingError, condition_on_reading, normalize_reading
from proof.replay import ProofHistoryError
from session.progress import WorkNotFound, load_proof
from session.records import Receipt, SessionStore
from storage import transaction


class ConfirmationConflict(ValueError):
    pass


@dataclass(frozen=True)
class ConfirmationResult:
    receipt: Receipt
    replayed: bool


def confirm_instruction(database, work_id, instruction_id, outcome, reading=None, *, seed=None):
    with transaction(database, write=True):
        store = SessionStore(database)
        if store.get_work(work_id) is None:
            raise WorkNotFound(f'找不到试压件 {work_id}')
        original = store.get_instruction(work_id, instruction_id)
        if outcome not in ('pressed', 'unpressed'):
            raise ReadingError('请选择实压或明确报未压')
        if original.receipt is not None and original.receipt.outcome != outcome:
            raise ConfirmationConflict('原指令已有不同办理结局')
        if outcome == 'unpressed' and reading is not None:
            raise ReadingError('报未压时不能同时登记实压读数')
        observed = normalize_reading(reading) if outcome == 'pressed' else None
        if original.receipt is not None:
            if original.receipt.reading != observed:
                raise ConfirmationConflict('原指令已有不同实压读数')
            return ConfirmationResult(original.receipt, replayed=True)

        snapshot = load_proof(database, work_id, seed=seed)
        if snapshot.pending != original:
            raise ConfirmationConflict('该指令已不是本件待办')
        position = original.before_position
        status = 'continuing'
        if outcome == 'pressed':
            action = next((item for item in snapshot.edition.draft.actions if item.id == original.action_id), None)
            if action is None:
                raise ProofHistoryError('待结指令引用固定版之外的动作')
            try:
                candidates = condition_on_reading(snapshot.edition, snapshot.candidates, action, observed)
            except ImpressionError as error:
                raise ConfirmationConflict('原指令与当前压前记录不一致') from error
            position += 1
            if all(is_complete(snapshot.edition, state) for state in candidates):
                status = 'complete'
        receipt = Receipt(original.id, outcome, observed, position, status)
        store.settle_instruction(original, receipt)
        return ConfirmationResult(receipt, replayed=False)
