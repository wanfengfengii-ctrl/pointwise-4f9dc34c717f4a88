from catalog.checks import valid_label
from catalog.editions import get_edition
from session.records import SessionStore, Work
from storage import transaction


class OpenConflict(ValueError):
    pass


class OpenInputError(ValueError):
    pass


def open_work(database, work_id, class_id, edition_id):
    if not valid_label(work_id) or not valid_label(class_id):
        raise OpenInputError('课次和试压件号应为 1 至 80 个可打印字符，首尾不能留空格')
    if type(edition_id) is not int or edition_id <= 0:
        raise OpenInputError('需要固定版号')
    requested = Work(work_id, class_id, edition_id)
    with transaction(database, write=True):
        store = SessionStore(database)
        existing = store.get_work(work_id)
        if existing is not None:
            if existing != requested:
                raise OpenConflict('试压件已绑定不同的课次或固定版')
            return existing
        get_edition(database, edition_id)
        store.insert_work(requested)
        return requested
