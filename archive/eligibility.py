from dataclasses import dataclass

from archive.records import FiledStep
from catalog.layout import FrozenEdition
from session.progress import load_proof
from session.records import Work


class IneligibleWork(ValueError):
    pass


@dataclass(frozen=True)
class EligibleWork:
    work: Work
    edition: FrozenEdition
    steps: tuple[FiledStep, ...]


def check_eligibility(database, work_id, *, seed=None):
    proof = load_proof(database, work_id, seed=seed)
    if proof.pending is not None:
        raise IneligibleWork(f'原指令 {proof.pending.id} 仍待结，请先回填现场结果')
    if not proof.complete:
        raise IneligibleWork('指定印区尚未全部确认齐备')
    steps = tuple(FiledStep(event.position, event.instruction_id, event.action_id, event.reading)
                  for event in proof.confirmations)
    return EligibleWork(proof.work, proof.edition, steps)
