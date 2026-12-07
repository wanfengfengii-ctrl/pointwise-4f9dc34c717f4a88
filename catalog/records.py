from dataclasses import asdict, replace
import json

from catalog.checks import parse_layout
from catalog.layout import FrozenEdition


class EditionStore:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        self.database.execute('''CREATE TABLE IF NOT EXISTS drafts (
            id TEXT PRIMARY KEY, layout TEXT NOT NULL
        )''')
        self.database.execute('''CREATE TABLE IF NOT EXISTS editions (
            id INTEGER PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES drafts(id),
            revision INTEGER NOT NULL, layout TEXT NOT NULL, UNIQUE(draft_id, revision)
        )''')
        self.database.execute('''CREATE TABLE IF NOT EXISTS teaching_seeds (
            seed_key TEXT PRIMARY KEY, draft_id TEXT NOT NULL UNIQUE REFERENCES drafts(id),
            edition_id INTEGER NOT NULL UNIQUE REFERENCES editions(id)
        )''')

    def get_draft(self, draft_id):
        row = self.database.execute('SELECT layout FROM drafts WHERE id = ?', (draft_id,)).fetchone()
        return parse_layout(json.loads(row['layout'])) if row is not None else None

    def list_drafts(self):
        rows = self.database.execute('SELECT layout FROM drafts ORDER BY id')
        return tuple(parse_layout(json.loads(row['layout'])) for row in rows)

    def save_draft(self, draft):
        self.database.execute('''INSERT INTO drafts(id, layout) VALUES (?, ?)
            ON CONFLICT(id) DO UPDATE SET layout = excluded.layout''', (draft.id, _encode(draft)))

    def get_edition(self, edition_id):
        row = self.database.execute('SELECT * FROM editions WHERE id = ?', (edition_id,)).fetchone()
        return _edition(row) if row is not None else None

    def list_editions(self):
        rows = self.database.execute('SELECT * FROM editions ORDER BY id')
        return tuple(_edition(row) for row in rows)

    def insert_edition(self, draft):
        revision = self.database.execute('''SELECT COALESCE(MAX(revision), 0) + 1
            FROM editions WHERE draft_id = ?''', (draft.id,)).fetchone()[0]
        insert = self.database.execute('INSERT INTO editions(draft_id, revision, layout) VALUES (?, ?, ?)',
                                       (draft.id, revision, _encode(draft)))
        return FrozenEdition(insert.lastrowid, revision, draft)

    def seed_if_absent(self, seed_key, draft):
        row = self.database.execute('SELECT edition_id FROM teaching_seeds WHERE seed_key = ?',
                                    (seed_key,)).fetchone()
        if row is not None:
            return self.get_edition(row['edition_id'])
        draft_id = draft.id
        suffix = 2
        while self.get_draft(draft_id) is not None:
            draft_id = f'{draft.id}-{suffix}'
            suffix += 1
        draft = replace(draft, id=draft_id)
        self.save_draft(draft)
        edition = self.insert_edition(draft)
        self.database.execute('INSERT INTO teaching_seeds VALUES (?, ?, ?)',
                              (seed_key, draft.id, edition.id))
        return edition


def _encode(draft):
    return json.dumps(asdict(draft), ensure_ascii=False)


def _edition(row):
    return FrozenEdition(row['id'], row['revision'], parse_layout(json.loads(row['layout'])))
