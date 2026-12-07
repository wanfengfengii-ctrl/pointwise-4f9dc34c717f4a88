from contextlib import closing
from dataclasses import asdict
import json

from catalog.examples import example_drafts
from session.progress import get_progress
from session.records import SessionStore
from storage import connect
from tests.support import WebCase


class ProofingTests(WebCase):
    def test_single_orientation(self):
        edition = self.live.seed_editions[0]
        progress = self.open_work(edition.id, '单背向')
        first = self.live.submit(progress, 'issue-form')
        identity = first.one('data-instruction')
        self.assertEqual(identity['data-action'], 'C')
        self.assertEqual(self.live.submit(first, 'pressed-form', reading='').status, 422)
        covered = self.press(first, [[0, 0, 'a']])
        self.assertEqual(covered.status, 422)
        self.assertEqual(covered.one('data-instruction'), identity)
        self.assertIn('不相容', covered.body)
        self.assertEqual(self.press(first, []).one('data-position')['data-position'], '1')
        progress = self.live.request('/progress', work='单背向')
        finish = self.live.submit(progress, 'issue-form')
        self.assertEqual(finish.one('data-action')['data-action'], 'F甲')
        self.assertEqual(self.press(finish, []).one('data-position')['data-position'], '2')
        done = self.live.request('/progress', work='单背向')
        self.assertEqual(done.one('data-status')['data-status'], 'complete')
        self.assertEqual(len(done.with_attribute('data-instruction')), 0)
        with closing(connect(self.live.path)) as database:
            presses = SessionStore(database).list_confirmations('单背向')
            self.assertEqual([(event.action_id, event.reading) for event in presses], [('C', ()), ('F甲', ())])

    def test_read_then_finish(self):
        edition = self.live.seed_editions[1]
        for work, mark, finish in (('甲板', 'a', 'F甲'), ('乙板', 'b', 'F乙')):
            with self.subTest(work=work):
                first_tab = self.open_work(edition.id, work)
                old_tab = self.live.request('/progress', work=work)
                issued = self.live.submit(first_tab, 'issue-form')
                original = issued.one('data-instruction')
                self.assertEqual(original['data-action'], 'E')
                self.assertEqual(original['data-before'], '0')
                receipt = self.press(issued, [[0, 0, mark]])
                self.assertEqual(receipt.one('data-receipt')['data-receipt'], original['data-instruction'])
                result = self.live.submit(old_tab, 'issue-form')
                final = result.one('data-instruction')
                self.assertEqual(final['data-action'], finish)
                self.assertEqual(final['data-before'], '1')
                self.assertNotEqual(final['data-instruction'], original['data-instruction'])
                old_receipt = self.press(issued, [[0, 0, mark]])
                self.assertEqual(old_receipt.one('data-receipt'), receipt.one('data-receipt'))
                self.assertFalse(old_receipt.with_attribute('data-instruction'))
                self.press(result, [])
                done = self.live.request('/progress', work=work)
                self.assertEqual(done.one('data-status')['data-status'], 'complete')
                filed = self.live.submit(done, 'seal-form')
                self.assertEqual(filed.status, 200)
                steps = filed.with_attribute('data-step')
                self.assertEqual([node['data-action'] for node in steps], ['E', finish])
                self.assertEqual([json.loads(node['data-reading']) for node in steps], [[[0, 0, mark]], []])

    def test_central_required(self):
        document = asdict(example_drafts()[1])
        document['id'] = 'central-required'
        document['actions'][0]['cover'] = []
        document['actions'][1]['cover'] = [[0, 0], [4, 0]]
        frozen = self.edit(document)
        self.assertEqual(frozen.status, 200)
        edition_id = frozen.with_attribute('data-edition')[-1]['data-edition']
        progress = self.open_work(edition_id, '中央可辨')
        self.assertEqual(self.live.submit(progress, 'issue-form').one('data-action')['data-action'], 'C')

    def test_repeat_and_bad_read(self):
        edition = self.live.seed_editions[1]
        original_tab = self.open_work(edition.id, '双页')
        other_tab = self.live.request('/progress', work='双页')
        self.assertNotEqual(original_tab.forms['issue-form']['fields']['request_id'],
                            other_tab.forms['issue-form']['fields']['request_id'])
        issued = self.live.submit(original_tab, 'issue-form')
        original = issued.one('data-instruction')
        self.assertEqual(self.live.submit(other_tab, 'issue-form').one('data-instruction'), original)
        refreshed = self.live.request('/progress', work='双页')
        self.assertEqual(refreshed.one('data-instruction'), original)
        with closing(connect(self.live.path)) as database:
            count = database.execute('SELECT COUNT(*) FROM instructions WHERE work_id = ?', ('双页',)).fetchone()[0]
            self.assertEqual(count, 1)
            self.assertEqual(SessionStore(database).list_confirmations('双页'), ())
        impossible = self.press(issued, [[4, 0, 'b']])
        self.assertEqual(impossible.status, 422)
        self.assertEqual(impossible.one('data-instruction'), original)
        self.assertIn('[4, 0, &quot;b&quot;]', impossible.body)
        receipt = self.press(issued, [[0, 0, 'b']])
        replay = self.live.submit(issued, 'pressed-form', reading=' [ [ 0, 0, "b" ] ] ')
        self.assertEqual(replay.one('data-receipt'), receipt.one('data-receipt'))
        issued_replay = self.live.submit(other_tab, 'issue-form')
        self.assertEqual(issued_replay.one('data-receipt'), receipt.one('data-receipt'))
        self.assertEqual(self.press(issued, [[0, 0, 'a']]).status, 409)
        self.assertEqual(self.live.submit(issued, 'unpressed-form').status, 409)
        with closing(connect(self.live.path)) as database:
            proof = get_progress(database, '双页').snapshot
            self.assertEqual([event.reading for event in proof.confirmations], [((0, 0, 'b'),)])
            self.assertEqual({item.orientation.id for item in proof.candidates}, {'乙'})
            self.assertIsNone(proof.pending)
        current = self.live.request('/progress', work='双页')
        self.assertEqual(self.live.submit(current, 'issue-form').one('data-action')['data-action'], 'F乙')

    def test_unpressed(self):
        edition = self.live.seed_editions[1]
        progress = self.open_work(edition.id, '改领')
        first = self.live.submit(progress, 'issue-form')
        first_id = first.one('data-instruction')['data-instruction']
        released = self.live.submit(first, 'unpressed-form')
        self.assertEqual(released.one('data-receipt')['data-outcome'], 'unpressed')
        self.assertEqual(released.one('data-receipt')['data-position'], '0')
        self.assertEqual(self.live.submit(first, 'unpressed-form').one('data-receipt'), released.one('data-receipt'))
        self.assertEqual(self.press(first, [[0, 0, 'b']]).status, 409)
        with closing(connect(self.live.path)) as database:
            proof = get_progress(database, '改领').snapshot
            self.assertEqual(proof.confirmations, ())
            self.assertEqual({item.orientation.id for item in proof.candidates}, {'甲', '乙'})
            self.assertTrue(all(not item.inked and not item.covered for item in proof.candidates))
        new_progress = self.live.request('/progress', work='改领')
        next_card = self.live.submit(new_progress, 'issue-form').one('data-instruction')
        self.assertNotEqual(next_card['data-instruction'], first_id)
        self.assertEqual(next_card['data-action'], 'E')

    def test_no_common_move(self):
        edition = self.live.seed_editions[2]
        progress = self.open_work(edition.id, '不可辨')
        self.assertEqual(progress.one('data-status')['data-status'], 'blocked')
        denied = self.live.request('/issue', method='POST', work='不可辨', request_id='try')
        self.assertEqual(denied.status, 409)
        self.assertIn('不可继续', denied.body)
        self.assertFalse(denied.with_attribute('data-instruction'))
        with closing(connect(self.live.path)) as database:
            self.assertIsNone(SessionStore(database).pending_instruction('不可辨'))
