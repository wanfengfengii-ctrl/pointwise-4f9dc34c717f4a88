from dataclasses import dataclass

from catalog.checks import LayoutError, validate_layout
from catalog.layout import FrozenEdition
from catalog.records import EditionStore
from storage import transaction


class EditionNotFound(LookupError):
    pass


@dataclass(frozen=True)
class EditionSummary:
    edition: FrozenEdition
    candidate_count: int
    target_count: int
    action_count: int


def save_draft(database, draft):
    validate_layout(draft)
    with transaction(database, write=True):
        EditionStore(database).save_draft(draft)
    return draft


def freeze_edition(database, draft_id, *, submitted=None):
    with transaction(database, write=True):
        store = EditionStore(database)
        draft = submitted if submitted is not None else store.get_draft(draft_id)
        if draft is None:
            raise EditionNotFound(f'找不到草稿 {draft_id}')
        if draft.id != draft_id:
            raise LayoutError('id', '提交的纸样号与草稿号不同')
        validate_layout(draft)
        if submitted is not None:
            store.save_draft(draft)
        edition = store.insert_edition(draft)
        return EditionSummary(edition, len(draft.orientations), len(draft.target), len(draft.actions))


def get_edition(database, edition_id):
    edition = EditionStore(database).get_edition(edition_id)
    if edition is None:
        raise EditionNotFound(f'找不到固定版 {edition_id}')
    return edition


def list_editions(database):
    return EditionStore(database).list_editions()
