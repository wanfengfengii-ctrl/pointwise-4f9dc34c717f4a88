from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from session.progress import get_progress
from session.records import SessionStore
from storage import connect
from tests.support import WebCase


class PersistenceTests(WebCase):
    def test_concurrent_forms_and_restart_preserve_pending_basis(self):
        edition = self.live.seed_editions[1]
        work = '双表单重启'
        self.open_work(edition.id, work)
        pages = [self.live.request('/progress', work=work) for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda page: self.live.submit(page, 'issue-form'), pages))
        first, second = [response.one('data-instruction') for response in responses]
        self.assertEqual(first, second)
        self.assertEqual(first['data-action'], 'E')
        self.assertEqual(first['data-before'], '0')
        self.restart()
        progress = self.live.request('/progress', work=work)
        self.assertEqual(progress.one('data-instruction'), first)
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda page: self.press(page, [[0, 0, 'b']]), responses))
        self.assertEqual(receipts[0].one('data-receipt'), receipts[1].one('data-receipt'))
        with closing(connect(self.live.path)) as database:
            proof = get_progress(database, work).snapshot
            self.assertEqual(len(proof.confirmations), 1)
            self.assertIsNone(proof.pending)
            self.assertEqual({item.orientation.id for item in proof.candidates}, {'乙'})
        chosen = self.live.submit(self.live.request('/progress', work=work), 'issue-form')
        self.assertEqual(chosen.one('data-action')['data-action'], 'F乙')

    def test_instruction_identity_stays_with_its_work(self):
        edition_id = self.live.seed_editions[0].id
        first = self.live.submit(self.open_work(edition_id, '原件'), 'issue-form')
        other = self.live.submit(self.open_work(edition_id, '另一件'), 'issue-form')
        forged = self.live.submit(first, 'pressed-form', work='另一件', reading='[]')
        self.assertEqual(forged.status, 404)
        with closing(connect(self.live.path)) as database:
            store = SessionStore(database)
            for work, page in [('原件', first), ('另一件', other)]:
                self.assertEqual(store.list_confirmations(work), ())
                self.assertEqual(str(store.pending_instruction(work).id), page.one('data-instruction')['data-instruction'])
