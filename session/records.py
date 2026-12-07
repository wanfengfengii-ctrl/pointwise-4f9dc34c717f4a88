from dataclasses import dataclass
import json

from proof.readings import Reading, normalize_reading
from proof.replay import ConfirmedImpression


@dataclass(frozen=True)
class Work:
    id: str
    class_id: str
    edition_id: int


@dataclass(frozen=True)
class Receipt:
    instruction_id: int
    outcome: str
    reading: Reading | None
    position: int
    status: str


@dataclass(frozen=True)
class Instruction:
    id: int
    work_id: str
    edition_id: int
    action_id: str
    before_position: int
    receipt: Receipt | None = None


class InstructionNotFound(LookupError):
    pass


class SessionStore:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        self.database.execute('''CREATE TABLE IF NOT EXISTS works (
            id TEXT PRIMARY KEY, class_id TEXT NOT NULL,
            edition_id INTEGER NOT NULL REFERENCES editions(id), UNIQUE(id, edition_id)
        )''')
        self.database.execute('''CREATE TABLE IF NOT EXISTS instructions (
            id INTEGER PRIMARY KEY, work_id TEXT NOT NULL, edition_id INTEGER NOT NULL,
            action_id TEXT NOT NULL, before_position INTEGER NOT NULL CHECK(before_position >= 0),
            outcome TEXT, reading TEXT, after_position INTEGER, after_status TEXT,
            FOREIGN KEY(work_id, edition_id) REFERENCES works(id, edition_id),
            UNIQUE(work_id, id),
            CHECK((outcome IS NULL AND reading IS NULL AND after_position IS NULL AND after_status IS NULL)
                OR (outcome IS NOT NULL AND after_position IS NOT NULL AND after_status IS NOT NULL AND (
                    (outcome = 'pressed' AND reading IS NOT NULL AND after_position = before_position + 1
                     AND after_status IN ('continuing', 'complete'))
                    OR (outcome = 'unpressed' AND reading IS NULL AND after_position = before_position
                        AND after_status = 'continuing'))))
        )''')
        self.database.execute('''CREATE UNIQUE INDEX IF NOT EXISTS one_pending_per_work
            ON instructions(work_id) WHERE outcome IS NULL''')
        self.database.execute('''CREATE UNIQUE INDEX IF NOT EXISTS one_press_per_position
            ON instructions(work_id, after_position) WHERE outcome = 'pressed' ''')
        self.database.execute('''CREATE TABLE IF NOT EXISTS issue_requests (
            work_id TEXT NOT NULL, request_id TEXT NOT NULL, instruction_id INTEGER NOT NULL,
            PRIMARY KEY(work_id, request_id),
            FOREIGN KEY(work_id, instruction_id) REFERENCES instructions(work_id, id)
        )''')

    def get_work(self, work_id):
        row = self.database.execute('SELECT * FROM works WHERE id = ?', (work_id,)).fetchone()
        return Work(row['id'], row['class_id'], row['edition_id']) if row is not None else None

    def insert_work(self, work):
        self.database.execute('INSERT INTO works(id, class_id, edition_id) VALUES (?, ?, ?)',
                              (work.id, work.class_id, work.edition_id))

    def pending_instruction(self, work_id):
        row = self.database.execute('SELECT * FROM instructions WHERE work_id = ? AND outcome IS NULL',
                                    (work_id,)).fetchone()
        return _instruction(row) if row is not None else None

    def get_instruction(self, work_id, instruction_id):
        row = self.database.execute('SELECT * FROM instructions WHERE work_id = ? AND id = ?',
                                    (work_id, instruction_id)).fetchone()
        if row is None:
            raise InstructionNotFound(f'本件找不到指令 {instruction_id}')
        return _instruction(row)

    def insert_instruction(self, work, action_id, before_position):
        insert = self.database.execute('''INSERT INTO instructions(work_id, edition_id, action_id, before_position)
            VALUES (?, ?, ?, ?)''', (work.id, work.edition_id, action_id, before_position))
        return Instruction(insert.lastrowid, work.id, work.edition_id, action_id, before_position)

    def settle_instruction(self, instruction, receipt):
        if receipt.instruction_id != instruction.id:
            raise ValueError('回执指令号不一致')
        reading = json.dumps(receipt.reading, ensure_ascii=False) if receipt.reading is not None else None
        update = self.database.execute('''UPDATE instructions
            SET outcome = ?, reading = ?, after_position = ?, after_status = ?
            WHERE work_id = ? AND id = ? AND outcome IS NULL''',
            (receipt.outcome, reading, receipt.position, receipt.status, instruction.work_id, instruction.id))
        if update.rowcount != 1:
            raise RuntimeError('待结指令无法结清')

    def list_confirmations(self, work_id):
        rows = self.database.execute('''SELECT id, action_id, reading, after_position FROM instructions
            WHERE work_id = ? AND outcome = 'pressed' ORDER BY after_position''', (work_id,))
        return tuple(ConfirmedImpression(row['after_position'], row['id'], row['action_id'], _reading(row))
                     for row in rows)

    def find_issue_request(self, work_id, request_id):
        row = self.database.execute('''SELECT instruction_id FROM issue_requests
            WHERE work_id = ? AND request_id = ?''', (work_id, request_id)).fetchone()
        return self.get_instruction(work_id, row['instruction_id']) if row is not None else None

    def remember_issue_request(self, work_id, request_id, instruction_id):
        self.database.execute('''INSERT INTO issue_requests VALUES (?, ?, ?)
            ON CONFLICT(work_id, request_id) DO NOTHING''', (work_id, request_id, instruction_id))


def _reading(row):
    return normalize_reading(json.loads(row['reading'])) if row['reading'] is not None else None


def _instruction(row):
    receipt = None
    if row['outcome'] is not None:
        receipt = Receipt(row['id'], row['outcome'], _reading(row), row['after_position'], row['after_status'])
    return Instruction(row['id'], row['work_id'], row['edition_id'], row['action_id'], row['before_position'], receipt)
