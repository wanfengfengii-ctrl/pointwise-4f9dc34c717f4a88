from dataclasses import replace

from catalog.checks import validate_layout
from catalog.layout import Grid, LayoutDraft, Mark, Orientation, PressAction
from catalog.records import EditionStore
from storage import transaction


SEED_KEYS = ('single', 'double', 'blocked')


def example_drafts():
    center = ((2, 1),)
    marks = (Mark('a', (0, 0)), Mark('b', (4, 0)))
    orientations = (Orientation('甲'), Orientation('乙', 'reflect_x'))
    actions = (
        PressAction('C', center, requires_blank=center, read_window=((0, 0),), cover=((0, 0), (4, 0))),
        PressAction('E', center, requires_blank=center, read_window=((0, 0),)),
        PressAction('F甲', ((1, 1),), requires_ink=center, requires_blank=((1, 1),)),
        PressAction('F乙', ((3, 1),), requires_ink=center, requires_blank=((3, 1),)),
    )
    double = LayoutDraft('double', '旧底板 · 甲乙可辨', Grid(5, 2), marks, orientations,
                         ((2, 1), (1, 1)), actions)
    single = replace(double, id='single', title='单背向 · 中央试压', orientations=orientations[:1],
                     actions=(actions[0], actions[2]))
    blocked = replace(double, id='blocked', title='旧底板 · 无共同走法',
                      actions=(actions[0], actions[2], actions[3]))
    return single, double, blocked


def seed_examples(database):
    drafts = example_drafts()
    for draft in drafts:
        validate_layout(draft)
    with transaction(database, write=True):
        store = EditionStore(database)
        return tuple(store.seed_if_absent(key, draft) for key, draft in zip(SEED_KEYS, drafts, strict=True))
