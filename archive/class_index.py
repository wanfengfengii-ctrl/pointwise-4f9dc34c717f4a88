from dataclasses import dataclass

from archive.records import ArchiveStore


@dataclass(frozen=True)
class ClassEntry:
    specimen_id: int
    work_id: str
    edition_id: int
    title: str


def list_class_specimens(database, class_id):
    return tuple(
        ClassEntry(specimen.id, specimen.work_id, specimen.edition.id, specimen.edition.draft.title)
        for specimen in ArchiveStore(database).list_for_class(class_id)
    )
