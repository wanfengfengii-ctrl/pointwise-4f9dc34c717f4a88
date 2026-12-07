from archive.records import ArchiveStore


class SpecimenNotFound(LookupError):
    pass


def read_specimen(database, specimen_id):
    specimen = ArchiveStore(database).get_specimen(specimen_id)
    if specimen is None:
        raise SpecimenNotFound(f'找不到样件 {specimen_id}')
    return specimen
