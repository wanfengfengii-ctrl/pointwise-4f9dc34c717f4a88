from dataclasses import dataclass

from catalog.editions import get_edition
from catalog.layout import FrozenEdition
from proof.guidance import next_action
from proof.plate import PhysicalState, is_complete
from proof.replay import ConfirmedImpression, ProofHistoryError, replay_proof
from session.records import Instruction, SessionStore, Work
from storage import transaction


class WorkNotFound(LookupError):
    pass


@dataclass(frozen=True)
class ProofSnapshot:
    work: Work
    edition: FrozenEdition
    confirmations: tuple[ConfirmedImpression, ...]
    candidates: frozenset[PhysicalState]
    pending: Instruction | None

    @property
    def complete(self):
        return all(is_complete(self.edition, state) for state in self.candidates)


@dataclass(frozen=True)
class ProgressView:
    snapshot: ProofSnapshot
    status: str


def load_proof(database, work_id, *, seed=None):
    with transaction(database):
        store = SessionStore(database)
        work = store.get_work(work_id)
        if work is None:
            raise WorkNotFound(f'找不到试压件 {work_id}')
        edition = get_edition(database, work.edition_id)
        confirmations = store.list_confirmations(work_id)
        pending = store.pending_instruction(work_id)
        if pending is not None and (pending.edition_id != edition.id or pending.before_position != len(confirmations)):
            raise ProofHistoryError('待结指令与本件实压前缀不一致')
        candidates = replay_proof(edition, confirmations, initial=seed)
        return ProofSnapshot(work, edition, confirmations, candidates, pending)


def get_progress(database, work_id, *, seed=None):
    snapshot = load_proof(database, work_id, seed=seed)
    if snapshot.pending is not None:
        return ProgressView(snapshot, 'pending')
    guidance = next_action(snapshot.edition, snapshot.candidates)
    return ProgressView(snapshot, guidance.status)
