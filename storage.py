from contextlib import contextmanager
import sqlite3


def connect(path):
    database = sqlite3.connect(path, isolation_level=None, timeout=5)
    database.row_factory = sqlite3.Row
    database.execute('PRAGMA foreign_keys = ON')
    return database


@contextmanager
def transaction(database, *, write=False):
    if database.in_transaction:
        if write:
            raise RuntimeError('A write operation requires its own transaction')
        yield
        return
    database.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        database.commit()
    except BaseException:
        database.rollback()
        raise
