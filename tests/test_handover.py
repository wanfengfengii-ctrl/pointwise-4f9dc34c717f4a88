from dataclasses import asdict
import json

from catalog.examples import example_drafts
from tests.support import WebCase


class HandoverTests(WebCase):
    def test_open_step_blocks_seal(self):
        edition = self.live.seed_editions[0]
        progress = self.open_work(edition.id, '待封', '末步课')
        incomplete = self.live.request('/seal', method='POST', work='待封')
        self.assertEqual(incomplete.status, 409)
        first = self.live.submit(progress, 'issue-form')
        self.assertEqual(self.live.request('/seal', method='POST', work='待封').status, 409)
        self.press(first, [])
        last = self.live.submit(self.live.request('/progress', work='待封'), 'issue-form')
        original = last.one('data-instruction')
        self.assertEqual(original['data-action'], 'F甲')
        rejected = self.live.request('/seal', method='POST', work='待封')
        self.assertEqual(rejected.status, 409)
        self.assertIn('仍待结', rejected.body)
        self.assertFalse(rejected.with_attribute('data-filed'))
        self.assertEqual(self.live.request('/class', **{'class': '末步课'}).one('data-count')['data-count'], '0')
        self.assertEqual(self.live.request('/progress', work='待封').one('data-instruction'), original)
        self.press(last, [])
        filed = self.live.submit(self.live.request('/progress', work='待封'), 'seal-form')
        self.assertEqual(filed.with_attribute('data-step')[-1]['data-original'], original['data-instruction'])

    def test_frozen_readback(self):
        document = asdict(example_drafts()[1])
        document['id'] = 'class-proof'
        document['title'] = '课次原版'
        for action, identity in zip(document['actions'][1:], ('Z-edge', 'A-a', 'A-b'), strict=True):
            action['id'] = identity
        frozen = self.edit(document)
        self.assertEqual(frozen.status, 200)
        edition_id = frozen.with_attribute('data-edition')[-1]['data-edition']
        work = '原号样件'
        class_id = '重开复核课'
        progress = self.open_work(edition_id, work, class_id)
        abandoned = self.live.submit(progress, 'issue-form')
        self.assertEqual(self.live.submit(abandoned, 'unpressed-form').status, 200)
        actual_ids = []
        for action, reading in (('Z-edge', [[0, 0, 'b']]), ('A-b', [])):
            progress = self.live.request('/progress', work=work)
            card = self.live.submit(progress, 'issue-form')
            node = card.one('data-instruction')
            self.assertEqual(node['data-action'], action)
            actual_ids.append(node['data-instruction'])
            self.assertEqual(self.press(card, reading).status, 200)
        filed = self.live.request('/seal', method='POST', work=work)
        filed_info = filed.one('data-filed')
        specimen_id = filed_info['data-filed']
        document['title'] = '课次新版'
        document['marks'][1]['cell'] = [4, 1]
        self.assertEqual(self.edit(document).status, 200)
        self.restart()
        listing = self.live.request('/class', **{'class': class_id})
        self.assertEqual(listing.one('data-specimen')['data-specimen'], specimen_id)
        matches = [node['href'] for node in listing.with_attribute('href') if node['href'].startswith('/specimen?')]
        self.assertEqual(len(matches), 1)
        original = self.live.request(matches[0])
        self.assertEqual(original.one('data-filed'), filed_info)
        self.assertEqual(filed_info['data-edition'], edition_id)
        self.assertIn('课次原版', original.body)
        self.assertNotIn('课次新版', original.body)
        expected = [['Z-edge', [[0, 0, 'b']]], ['A-b', []]]
        archived = original.with_attribute('data-step')
        actual = [[node['data-action'], json.loads(node['data-reading'])] for node in archived]
        self.assertEqual(actual, expected)
        self.assertEqual([node['data-original'] for node in archived], actual_ids)
        self.assertEqual([node['data-step'] for node in archived], ['1', '2'])
        self.assertEqual(self.live.request('/seal', method='POST', work=work).one('data-filed'), filed_info)
        self.assertEqual(self.live.request('/specimen', specimen=999).status, 404)
        self.assertEqual(self.live.request('/class', **{'class': '另一课'}).one('data-count')['data-count'], '0')
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'A2', 'input': {'confirmed_instruction_ids': actual_ids, 'edition': edition_id},
            'expected': expected, 'actual': [[node['data-action'], json.loads(node['data-reading'])]
                                             for node in filed.with_attribute('data-step')],
            'downstream_expected': {'edition': edition_id, 'steps': expected},
            'downstream_actual': {'edition': original.one('data-filed')['data-edition'], 'steps': actual},
            'code_paths': ['session/confirm.py', 'archive/seal.py', 'archive/records.py',
                           'archive/readback.py', 'web/specimens.py'],
            'oracle': '先报一次未压，随后实作边带 Z-edge 和乙收尾 A-b。按提交顺序保存两步。',
        }, ensure_ascii=False))
