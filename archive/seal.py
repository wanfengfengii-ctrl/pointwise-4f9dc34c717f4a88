from archive.eligibility import check_eligibility
from archive.records import ArchiveStore
from storage import transaction


def seal_work(database, work_id, *, seed=None):
    with transaction(database, write=True):
        store = ArchiveStore(database)
        original = store.find_for_work(work_id)
        if original is not None:
            return original
        eligible = check_eligibility(database, work_id, seed=seed)
        return store.save_specimen(eligible.work, eligible.edition, eligible.steps)
