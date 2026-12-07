from dataclasses import dataclass
import json

from clip.rules import ClipRule
from clip.window import encode_window
from proof.readings import Reading, normalize_reading


@dataclass(frozen=True)
class ClipPiece:
    work_id: str
    class_id: str
    edition_id: int
    window: tuple[tuple[int, int], ...]
    rule: ClipRule
    handoff: str | None
    reported_reading: Reading | None
    color: str | None


class ClipStore:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        self.database.execute('''CREATE TABLE IF NOT EXISTS clip_pieces (
            work_id TEXT PRIMARY KEY REFERENCES works(id),
            class_id TEXT NOT NULL,
            edition_id INTEGER NOT NULL REFERENCES editions(id),
            window TEXT NOT NULL,
            rule TEXT NOT NULL,
            handoff TEXT UNIQUE,
            reported_reading TEXT,
            color TEXT CHECK(color IS NULL OR color IN ('red','blue'))
        )''')

    def get_by_work(self, work_id):
        row = self.database.execute('SELECT * FROM clip_pieces WHERE work_id = ?',
                                    (work_id,)).fetchone()
        return _decode(row) if row is not None else None

    def get_by_handoff(self, handoff):
        row = self.database.execute('SELECT * FROM clip_pieces WHERE handoff = ?',
                                    (handoff,)).fetchone()
        return _decode(row) if row is not None else None

    def insert_piece(self, piece: ClipPiece):
        self.database.execute('''INSERT INTO clip_pieces
            (work_id, class_id, edition_id, window, rule, handoff, reported_reading, color)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (piece.work_id, piece.class_id, piece.edition_id, encode_window(piece.window),
             piece.rule.to_json(), piece.handoff,
             _encode_reading(piece.reported_reading), piece.color))

    def record_report(self, work_id, reading: Reading, color: str, handoff: str):
        updated = self.database.execute('''UPDATE clip_pieces
            SET handoff = ?, reported_reading = ?, color = ?
            WHERE work_id = ? AND handoff IS NULL''',
            (handoff, _encode_reading(reading), color, work_id))
        if updated.rowcount != 1:
            raise RuntimeError('检窗报读无法落账')


def _encode_reading(reading: Reading | None):
    if reading is None:
        return None
    return json.dumps([[x, y, mark] for x, y, mark in reading], ensure_ascii=False)


def _decode(row):
    window = tuple((int(x), int(y)) for x, y in json.loads(row['window']))
    rule = ClipRule.from_json(row['rule'])
    reported = normalize_reading(json.loads(row['reported_reading'])) if row['reported_reading'] else None
    return ClipPiece(
        work_id=row['work_id'],
        class_id=row['class_id'],
        edition_id=row['edition_id'],
        window=window,
        rule=rule,
        handoff=row['handoff'],
        reported_reading=reported,
        color=row['color'],
    )
