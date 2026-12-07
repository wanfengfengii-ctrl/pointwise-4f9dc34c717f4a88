from dataclasses import dataclass

from catalog.checks import valid_label
from proof.guidance import next_action
from session.progress import load_proof
from session.records import Instruction, SessionStore
from storage import transaction


class IssueInputError(ValueError):
    pass


@dataclass(frozen=True)
class IssueResult:
    status: str
    instruction: Instruction | None = None


def issue_step(database, work_id, request_id=None, *, seed=None):
    if request_id is not None and not valid_label(request_id):
        raise IssueInputError('表单请求号无效，请从当前试压台重新领取')
    with transaction(database, write=True):
        store = SessionStore(database)
        snapshot = load_proof(database, work_id, seed=seed)
        if snapshot.pending is not None:
            if request_id is not None:
                store.remember_issue_request(work_id, request_id, snapshot.pending.id)
            return IssueResult('pending', snapshot.pending)
        if request_id is not None:
            original = store.find_issue_request(work_id, request_id)
            if original is not None:
                return IssueResult('settled', original)
        guidance = next_action(snapshot.edition, snapshot.candidates)
        if guidance.action is None:
            return IssueResult(guidance.status)
        instruction = store.insert_instruction(snapshot.work, guidance.action.id, len(snapshot.confirmations))
        if request_id is not None:
            store.remember_issue_request(work_id, request_id, instruction.id)
        return IssueResult('pending', instruction)
