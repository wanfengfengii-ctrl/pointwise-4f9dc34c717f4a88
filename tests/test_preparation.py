from contextlib import closing
from dataclasses import asdict
from copy import deepcopy

from catalog.editions import get_edition, list_editions
from catalog.examples import example_drafts
from catalog.records import EditionStore
from session.records import SessionStore
from storage import connect
from tests.support import WebCase


class PreparationTests(WebCase):
    def test_seed_and_freeze(self):
        original = self.live.seed_editions[0]
        modified = asdict(original.draft)
        modified['title'] = '老师修改的单背向'
        modified['marks'][0]['cell'] = [0, 1]
        manual = deepcopy(modified)
        manual['id'] = 'manual'
        manual['title'] = '手录纸样'
        self.assertEqual(self.edit(modified, 'save').status, 200)
        self.assertEqual(self.edit(manual, 'save').status, 200)
        self.restart()
        self.restart()
        self.assertEqual(self.live.seed_editions[0], original)
        with closing(connect(self.live.path)) as database:
            store = EditionStore(database)
            self.assertEqual(len(store.list_drafts()), 4)
            self.assertEqual(len(list_editions(database)), 3)
            self.assertEqual(store.get_draft('single').marks[0].cell, (0, 1))
            self.assertEqual(store.get_draft('manual').title, '手录纸样')
        frozen = self.edit(modified)
        self.assertEqual(frozen.status, 200)
        self.assertIn('已冻结固定版', frozen.body)
        with closing(connect(self.live.path)) as database:
            editions = list_editions(database)
            self.assertEqual(len(editions), 4)
            revised = editions[-1]
            self.assertEqual((revised.revision, revised.draft.marks[0].cell), (2, (0, 1)))
            self.assertEqual(get_edition(database, original.id).draft.marks[0].cell, (0, 0))
        old = self.open_work(original.id, '旧版校样')
        new = self.open_work(revised.id, '新版校样')
        self.assertEqual(old.one('data-status')['data-edition'], str(original.id))
        self.assertEqual(new.one('data-status')['data-edition'], str(revised.id))
        self.assertIn('a (0, 0)', old.body)
        self.assertIn('a (0, 1)', new.body)
        self.assertEqual(self.open_work(original.id, '旧版校样').status, 200)
        self.assertEqual(self.open_work(revised.id, '旧版校样').status, 409)
        self.assertEqual(self.open_work(original.id, '旧版校样', '其他课次').status, 409)
        self.assertEqual(self.open_work(999, '未知版').status, 404)
        with closing(connect(self.live.path)) as database:
            store = SessionStore(database)
            self.assertEqual(store.get_work('旧版校样').edition_id, original.id)
            self.assertIsNone(store.get_work('未知版'))

    def test_invalid_mark(self):
        document = asdict(example_drafts()[0])
        document['marks'][1]['cell'] = [4, 1]
        accepted = self.edit(document)
        self.assertEqual(accepted.status, 200)
        outside = deepcopy(document)
        outside['marks'][1]['cell'] = [5, 1]
        outside['title'] = '待纠正越界纸样'
        rejected = self.edit(outside)
        self.assertEqual(rejected.status, 422)
        self.assertIn('marks[1].cell', rejected.body)
        self.assertIn('越界', rejected.body)
        self.assertIn('待纠正越界纸样', rejected.body)
        unknown = deepcopy(document)
        unknown['actions'][0]['requires_marks'] = ['unknown']
        rejected_mark = self.edit(unknown)
        self.assertEqual(rejected_mark.status, 422)
        self.assertIn('未知标记 unknown', rejected_mark.body)
        with closing(connect(self.live.path)) as database:
            self.assertEqual(len(list_editions(database)), 4)
            self.assertEqual(EditionStore(database).get_draft('single').marks[1].cell, (4, 1))
