from dataclasses import dataclass

from proof.impression import ImpressionError
from proof.plate import initial_candidates
from proof.readings import Reading, ReadingError, condition_on_reading


@dataclass(frozen=True)
class ConfirmedImpression:
    position: int
    instruction_id: int
    action_id: str
    reading: Reading


class ProofHistoryError(RuntimeError):
    pass


def replay_proof(edition, confirmations, *, initial=None):
    candidates = initial if initial is not None else initial_candidates(edition)
    actions = {action.id: action for action in edition.draft.actions}
    used = set()
    for position, event in enumerate(confirmations, start=1):
        if event.position != position or event.instruction_id in used:
            raise ProofHistoryError(f'第 {position} 步的确认序或指令号不连续')
        action = actions.get(event.action_id)
        if action is None:
            raise ProofHistoryError(f'第 {position} 步引用固定版之外的动作')
        try:
            candidates = condition_on_reading(edition, candidates, action, event.reading)
        except (ImpressionError, ReadingError) as error:
            raise ProofHistoryError(f'第 {position} 步与实压历史不一致') from error
        used.add(event.instruction_id)
    return candidates
