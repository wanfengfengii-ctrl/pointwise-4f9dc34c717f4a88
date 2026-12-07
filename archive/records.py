from dataclasses import asdict, dataclass
import json

from catalog.checks import parse_layout
from catalog.layout import FrozenEdition
from proof.readings import Reading, normalize_reading


@dataclass(frozen=True)
class FiledStep:
    position: int
    instruction_id: int
    action_id: str
    reading: Reading


@dataclass(frozen=True)
class FinishedSpecimen:
    id: int
    work_id: str
    class_id: str
    edition: FrozenEdition
    steps: tuple[FiledStep, ...]


class ArchiveStore:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        self.database.execute('''CREATE TABLE IF NOT EXISTS specimens (
            id INTEGER PRIMARY KEY, work_id TEXT NOT NULL UNIQUE REFERENCES works(id),
            class_id TEXT NOT NULL, edition TEXT NOT NULL, steps TEXT NOT NULL
        )''')
        self.database.execute('''CREATE INDEX IF NOT EXISTS specimens_by_class ON specimens(class_id, id)''')

    def find_for_work(self, work_id):
        row = self.database.execute('SELECT * FROM specimens WHERE work_id = ?', (work_id,)).fetchone()
        return _decode(row) if row is not None else None

    def get_specimen(self, specimen_id):
        row = self.database.execute('SELECT * FROM specimens WHERE id = ?', (specimen_id,)).fetchone()
        return _decode(row) if row is not None else None

    def save_specimen(self, work, edition, steps):
        edition_json = json.dumps(asdict(edition), ensure_ascii=False)
        steps_json = json.dumps([asdict(step) for step in steps], ensure_ascii=False)
        insert = self.database.execute('INSERT INTO specimens(work_id, class_id, edition, steps) VALUES (?, ?, ?, ?)',
                                       (work.id, work.class_id, edition_json, steps_json))
        return FinishedSpecimen(insert.lastrowid, work.id, work.class_id, edition, tuple(steps))

    def list_for_class(self, class_id):
        rows = self.database.execute('SELECT * FROM specimens WHERE class_id = ? ORDER BY id', (class_id,))
        return tuple(_decode(row) for row in rows)


def _decode(row):
    saved = json.loads(row['edition'])
    edition = FrozenEdition(saved['id'], saved['revision'], parse_layout(saved['draft']))
    steps = tuple(
        FiledStep(step['position'], step['instruction_id'], step['action_id'], normalize_reading(step['reading']))
        for step in json.loads(row['steps'])
    )
    return FinishedSpecimen(row['id'], row['work_id'], row['class_id'], edition, steps)
