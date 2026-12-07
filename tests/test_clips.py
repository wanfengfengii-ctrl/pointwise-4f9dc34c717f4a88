import json
from contextlib import closing

from clip_example import LAYOUT, READINGS, WINDOWS
from clip.records import ClipStore
from clip.rules import COLOR_TEXT, color_seed, solve_clip_rule
from catalog.editions import get_edition
from proof.impression import is_legal_action
from proof.plate import PhysicalState
from proof.readings import observe_impression
from session.progress import load_proof
from session.records import SessionStore
from storage import connect
from tests.support import WebCase


def freeze_corner(live):
    home = live.request('/')
    assert 'clip-open-form' in home.forms
    frozen = live.submit(home, 'edition-form', operation='freeze',
                        layout=json.dumps(LAYOUT, ensure_ascii=False))
    assert frozen.status == 200, frozen.body
    return int(frozen.with_attribute('data-edition')[-1]['data-edition'])


def open_clip(live, edition, work, window, class_id='四角课'):
    return live.request('/clip/open', method='POST', edition=edition, **{'class': class_id},
                       work=work, window=json.dumps(window, ensure_ascii=False))


def report(live, work, reading):
    return live.request('/clip/inspect', method='POST', work=work,
                        reading=json.dumps(reading, ensure_ascii=False))


class ClipSolverTests(WebCase):
    def test_corner_windows_have_expected_feasibility(self):
        from catalog.checks import parse_layout
        from catalog.layout import FrozenEdition
        edition = FrozenEdition(4, 1, parse_layout(LAYOUT))
        full = tuple(tuple(cell) for cell in WINDOWS['full'])
        rule = solve_clip_rule(edition, full)
        self.assertIsNotNone(rule)
        self.assertEqual({g.color for g in rule.groups}, {'red', 'blue'})
        red = set(rule.orientations_for_color('red'))
        blue = set(rule.orientations_for_color('blue'))
        self.assertEqual(red | blue, {'A', 'B', 'C', 'D'})
        self.assertEqual(red & blue, set())
        # 规范求解器的首个可行分配：红辖 A、C（左列，FAC），蓝辖 B、D（右列，FBD）
        self.assertEqual(red, {'A', 'C'})
        self.assertEqual(blue, {'B', 'D'})
        diagonal = tuple(tuple(cell) for cell in WINDOWS['diagonal'])
        self.assertIsNone(solve_clip_rule(edition, diagonal))


class ClipHttpTests(WebCase):
    def test_diagonal_application_rejected_and_leaves_no_piece(self):
        edition = freeze_corner(self.live)
        rejected = open_clip(self.live, edition, '对角拒件', WINDOWS['diagonal'])
        self.assertEqual(rejected.status, 409)
        self.assertIn('不存在满足要求的红蓝分配', rejected.body)
        self.assertIn('未留存试压件', rejected.body)
        self.assertEqual(self.live.request('/clip/inspect', work='对角拒件').status, 404)
        self.assertEqual(self.live.request('/progress', work='对角拒件').status, 404)
        self.assertEqual(self.live.request('/clip/inspect', method='POST', work='对角拒件',
                                           reading='[]').status, 404)
        with closing(connect(self.live.path)) as database:
            self.assertIsNone(ClipStore(database).get_by_work('对角拒件'))
            self.assertIsNone(SessionStore(database).get_work('对角拒件'))

    def test_window_format_errors_are_422_and_create_nothing(self):
        edition = freeze_corner(self.live)
        for label, window in (
            ('空数组', []),
            ('非数组', {'x': 1}),
            ('格子长度', [[0]]),
            ('非整数', [[0.5, 0]]),
            ('布尔坐标', [[True, 0]]),
            ('越界', [[3, 0]]),
            ('重复格', [[0, 0], [0, 0]]),
            ('重复格2', [[0, 0], [2, 2], [0, 0]]),
        ):
            with self.subTest(label=label):
                page = open_clip(self.live, edition, f'坏窗-{label}', window)
                self.assertEqual(page.status, 422, page.body)
                self.assertEqual(self.live.request('/clip/inspect', work=f'坏窗-{label}').status, 404)
        bad_json = self.live.request('/clip/open', method='POST', edition=edition, **{'class': '课'},
                                     work='坏窗-JSON', window='{not json')
        self.assertEqual(bad_json.status, 422)
        unknown_edition = self.live.request('/clip/open', method='POST', edition=999,
                                            **{'class': '课'}, work='未知版窗',
                                            window=json.dumps(WINDOWS['full']))
        self.assertEqual(unknown_edition.status, 404)
        bad_label = open_clip(self.live, edition, ' 带空格件 ', WINDOWS['full'])
        self.assertEqual(bad_label.status, 422)

    def test_report_grants_color_and_handoff_and_is_one_shot(self):
        edition = freeze_corner(self.live)
        opened = open_clip(self.live, edition, '全角A', WINDOWS['full'])
        self.assertEqual(opened.status, 200)
        form_page = self.live.request('/clip/inspect', work='全角A')
        self.assertIn('clip-inspect-form', form_page.forms)

        bad_json = self.live.submit(form_page, 'clip-inspect-form', reading='{bad')
        self.assertEqual(bad_json.status, 422)
        bad_shape = self.live.submit(form_page, 'clip-inspect-form', reading='[[0,0]]')
        self.assertEqual(bad_shape.status, 422)
        empty_text = self.live.submit(form_page, 'clip-inspect-form', reading='   ')
        self.assertEqual(empty_text.status, 422)

        incompatible = self.live.submit(form_page, 'clip-inspect-form', reading=json.dumps([[9, 9, 'm']]))
        self.assertEqual(incompatible.status, 409)
        with closing(connect(self.live.path)) as database:
            piece = ClipStore(database).get_by_work('全角A')
            self.assertIsNone(piece.handoff)
            self.assertIsNone(piece.reported_reading)

        receipt = self.live.submit(form_page, 'clip-inspect-form',
                                   reading=json.dumps(READINGS['full']['A']))
        self.assertEqual(receipt.status, 200, receipt.body)
        handoff_nodes = receipt.with_attribute('data-handoff')
        color_nodes = receipt.with_attribute('data-color')
        self.assertEqual(len(handoff_nodes), 1)
        self.assertEqual(len(color_nodes), 1)
        credential = receipt.one('data-handoff')
        handoff = credential['data-handoff']
        color = credential['data-color']
        self.assertEqual(color, 'red')
        self.assertEqual(receipt.one('data-color')['data-color'], color)
        self.assertIn(COLOR_TEXT[color], receipt.body)
        self.assertTrue(handoff)

        fresh_get = self.live.request('/clip/inspect', work='全角A')
        self.assertEqual(fresh_get.one('data-handoff')['data-handoff'], handoff)

        # 等价重投（同一份完整读数）复领原交接、原夹色
        replay = report(self.live, '全角A', READINGS['full']['A'])
        self.assertEqual(replay.status, 200)
        self.assertEqual(replay.one('data-handoff')['data-handoff'], handoff)
        self.assertEqual(replay.one('data-color')['data-color'], color)

        # 改报（另一种完整读数）一律 409，原交接仍可查
        changed = report(self.live, '全角A', READINGS['full']['D'])
        self.assertEqual(changed.status, 409)
        progress = self.live.request('/progress', work='全角A', handoff=handoff)
        self.assertEqual(progress.status, 200)
        self.assertEqual(progress.one('data-handoff')['data-handoff'], handoff)

        with closing(connect(self.live.path)) as database:
            piece = ClipStore(database).get_by_work('全角A')
            self.assertEqual(piece.color, 'red')
            self.assertEqual(piece.handoff, handoff)
            self.assertEqual(piece.reported_reading, ((0, 0, 'm'),))

    def test_same_params_reopen_reuses_rule_and_binding_changes_conflict(self):
        edition = freeze_corner(self.live)
        open_clip(self.live, edition, '绑定件', WINDOWS['full'])
        receipt = report(self.live, '绑定件', READINGS['full']['A'])
        handoff = receipt.one('data-handoff')['data-handoff']

        reopen = open_clip(self.live, edition, '绑定件', WINDOWS['full'])
        self.assertEqual(reopen.status, 200)
        self.assertEqual(reopen.one('data-handoff')['data-handoff'], handoff)

        self.assertEqual(open_clip(self.live, edition, '绑定件', WINDOWS['diagonal']).status, 409)
        self.assertEqual(open_clip(self.live, edition, '绑定件', WINDOWS['full'],
                                  class_id='另一课').status, 409)
        other_edition = self.live.seed_editions[0].id
        changed_edition = open_clip(self.live, other_edition, '绑定件', WINDOWS['full'])
        self.assertEqual(changed_edition.status, 409)

        # 双色件不能再走普通开件入口（跟随 303 后压印页要求交接 -> 409）
        ordinary_reopen = self.open_work(edition, '绑定件', '四角课')
        self.assertEqual(ordinary_reopen.status, 409)
        self.assertIn('交接号', ordinary_reopen.body)

        # 普通件号不能改用双色夹开件
        self.open_work(edition, '普通号', '四角课')
        as_clip = open_clip(self.live, edition, '普通号', WINDOWS['full'])
        self.assertEqual(as_clip.status, 409)

    def test_handoff_required_and_no_cross_use(self):
        edition = freeze_corner(self.live)
        open_clip(self.live, edition, '夹A', WINDOWS['full'])
        open_clip(self.live, edition, '夹B', WINDOWS['full'])
        receipt_a = report(self.live, '夹A', READINGS['full']['A'])
        receipt_b = report(self.live, '夹B', READINGS['full']['B'])
        handoff_a = receipt_a.one('data-handoff')['data-handoff']
        handoff_b = receipt_b.one('data-handoff')['data-handoff']

        self.assertEqual(self.live.request('/progress', work='夹A').status, 409)
        self.assertEqual(self.live.request('/progress', work='夹A', handoff='unknown-token').status, 404)
        cross_progress = self.live.request('/progress', work='夹A', handoff=handoff_b)
        self.assertEqual(cross_progress.status, 409)
        self.assertIn('串用', cross_progress.body)

        cross_issue = self.live.request('/issue', method='POST', work='夹A', handoff=handoff_b,
                                        request_id='cross-1')
        self.assertEqual(cross_issue.status, 409)
        missing_seal = self.live.request('/seal', method='POST', work='夹A')
        self.assertEqual(missing_seal.status, 409)
        self.assertEqual(self.live.request('/observation', work='夹A', instruction=1).status, 409)

        # 正当领步后，缺交接的回填与串用交接回填均 409，且不增记
        progress = self.live.request('/progress', work='夹A', handoff=handoff_a)
        card = self.live.submit(progress, 'issue-form')
        instruction_id = card.one('data-instruction')['data-instruction']
        missing_obs = self.live.request('/observation', method='POST', work='夹A',
                                        instruction=instruction_id, outcome='pressed', reading='[]')
        self.assertEqual(missing_obs.status, 409)
        cross_obs = self.live.request('/observation', method='POST', work='夹A', handoff=handoff_b,
                                     instruction=instruction_id, outcome='pressed', reading='[]')
        self.assertEqual(cross_obs.status, 409)
        with closing(connect(self.live.path)) as database:
            store = SessionStore(database)
            pending = store.pending_instruction('夹A')
            self.assertIsNotNone(pending)
            self.assertEqual(str(pending.id), instruction_id)
            self.assertEqual(store.list_confirmations('夹A'), ())

    def test_full_press_flow_for_each_possible_reading(self):
        edition_id = freeze_corner(self.live)
        with closing(connect(self.live.path)) as database:
            edition = get_edition(database, edition_id)
        for orientation_id, reading in READINGS['full'].items():
            with self.subTest(orientation=orientation_id):
                work = f'全程-{orientation_id}'
                open_clip(self.live, edition_id, work, WINDOWS['full'])
                receipt = report(self.live, work, reading)
                self.assertEqual(receipt.status, 200, receipt.body)
                credential = receipt.one('data-handoff')
                handoff = credential['data-handoff']
                color = credential['data-color']

                progress = self.live.request('/progress', work=work, handoff=handoff)
                self.assertEqual(progress.status, 200)
                self.assertEqual(progress.one('data-handoff')['data-handoff'], handoff)
                self.assertEqual(progress.one('data-color')['data-color'], color)
                # 压印页不显示检窗原读
                leaked = json.dumps(reading, ensure_ascii=False).replace('"', '&quot;')
                self.assertNotIn(leaked, progress.body)

                actual = PhysicalState(next(side for side in edition.draft.orientations
                                            if side.id == orientation_id))
                expected_steps = []
                for _ in range(12):
                    progress = self.live.request('/progress', work=work, handoff=handoff)
                    status = progress.one('data-status')['data-status']
                    if status == 'complete':
                        break
                    self.assertIn(status, ('ready', 'pending'), progress.body)
                    card = self.live.submit(progress, 'issue-form')
                    node = card.one('data-instruction')
                    action_id = node['data-action']
                    action = next(item for item in edition.draft.actions if item.id == action_id)
                    # 裁决候选是该色涵盖的全部实况；每条指令必须对它们全部合法
                    with closing(connect(self.live.path)) as database:
                        piece = ClipStore(database).get_by_work(work)
                        seed = color_seed(edition, piece.rule, piece.color)
                        snapshot = load_proof(database, work, seed=seed)
                        self.assertTrue(snapshot.candidates)
                        for state in snapshot.candidates:
                            self.assertTrue(is_legal_action(edition, state, action),
                                             f'{action_id} 不适用于 {state.orientation.id}')
                    honest, after = observe_impression(edition, actual, action)
                    actual = after
                    expected_steps.append((action_id, honest))
                    pressed = self.press(card, [list(entry) for entry in honest])
                    self.assertEqual(pressed.status, 200, pressed.body)
                    self.assertEqual(pressed.one('data-receipt')['data-outcome'], 'pressed')
                else:
                    self.fail('试压未能在限定步数内齐备')

                done = self.live.request('/progress', work=work, handoff=handoff)
                self.assertEqual(done.one('data-status')['data-status'], 'complete', done.body)
                sealed = self.live.submit(done, 'seal-form')
                self.assertEqual(sealed.status, 200, sealed.body)
                seal_credential = sealed.one('data-handoff')
                self.assertEqual(seal_credential['data-handoff'], handoff)
                self.assertEqual(seal_credential['data-color'], color)
                archived = sealed.with_attribute('data-step')
                self.assertEqual([node['data-action'] for node in archived],
                               [action_id for action_id, _ in expected_steps])
                self.assertEqual([json.loads(node['data-reading']) for node in archived],
                                 [[list(entry) for entry in reading] for _, reading in expected_steps])
                self.assertNotIn(leaked, sealed.body)

                specimen_id = sealed.one('data-filed')['data-filed']
                plain = self.live.request('/specimen', specimen=specimen_id)
                self.assertEqual(plain.status, 200)
                self.assertEqual(plain.one('data-handoff')['data-handoff'], handoff)
                self.assertEqual(plain.one('data-color')['data-color'], color)

    def test_restart_keeps_clip_rule_handoff_and_press_sequence(self):
        edition_id = freeze_corner(self.live)
        open_clip(self.live, edition_id, '重启夹件', WINDOWS['full'])
        receipt = report(self.live, '重启夹件', READINGS['full']['A'])
        handoff = receipt.one('data-handoff')['data-handoff']
        color = receipt.one('data-color')['data-color']

        progress = self.live.request('/progress', work='重启夹件', handoff=handoff)
        card = self.live.submit(progress, 'issue-form')
        instruction_node = card.one('data-instruction')
        instruction_id = instruction_node['data-instruction']

        self.restart()
        progress = self.live.request('/progress', work='重启夹件', handoff=handoff)
        self.assertEqual(progress.status, 200)
        self.assertEqual(progress.one('data-handoff')['data-handoff'], handoff)
        self.assertEqual(progress.one('data-color')['data-color'], color)
        self.assertEqual(progress.one('data-instruction')['data-instruction'], instruction_id)

        card = self.live.submit(progress, 'issue-form')
        self.assertEqual(card.one('data-instruction')['data-instruction'], instruction_id)
        self.assertEqual(self.press(card, []).one('data-position')['data-position'], '1')

        done = self.live.request('/progress', work='重启夹件', handoff=handoff)
        self.assertEqual(done.one('data-status')['data-status'], 'complete')
        sealed = self.live.submit(done, 'seal-form')
        specimen_id = sealed.one('data-filed')['data-filed']
        self.restart()
        readback = self.live.request('/specimen', specimen=specimen_id)
        self.assertEqual(readback.one('data-filed')['data-edition'], str(edition_id))
        self.assertEqual(readback.one('data-handoff')['data-handoff'], handoff)
        self.assertEqual(readback.one('data-color')['data-color'], color)
        archived = readback.with_attribute('data-step')
        self.assertEqual([node['data-action'] for node in archived], ['FAC'])
        self.assertEqual([node['data-reading'] for node in archived], ['[]'])
        progress = self.live.request('/progress', work='重启夹件', handoff=handoff)
        self.assertEqual(progress.one('data-handoff')['data-handoff'], handoff)
        self.assertEqual(progress.with_attribute('data-press')[0]['data-press'], '1')

    def test_ordinary_progress_carries_no_clip_credential(self):
        edition = self.live.seed_editions[1]
        progress = self.open_work(edition.id, '普通件依旧')
        self.assertEqual(progress.status, 200)
        self.assertEqual(progress.with_attribute('data-handoff'), [])
        self.assertNotIn('handoff', progress.forms['issue-form']['fields'])
        card = self.live.submit(progress, 'issue-form')
        self.assertNotIn('handoff', card.forms['pressed-form']['fields'])

    def test_seeded_blocked_plate_forces_two_color_multi_step_classes(self):
        edition = self.live.seed_editions[2]  # 旧底板 · 无共同走法：甲/乙合流即 blocked
        window = [[0, 0], [4, 0]]
        rule = solve_clip_rule(edition, tuple(tuple(cell) for cell in window))
        self.assertIsNotNone(rule)
        self.assertEqual(set(rule.orientations_for_color('red')), {'甲'})
        self.assertEqual(set(rule.orientations_for_color('blue')), {'乙'})

        cases = (
            ('旧板甲件', [[4, 0, 'b'], [0, 0, 'a']], 'red', '甲', ['C', 'F甲']),
            ('旧板乙件', [[0, 0, 'b'], [4, 0, 'a']], 'blue', '乙', ['C', 'F乙']),
        )
        with closing(connect(self.live.path)) as database:
            loaded = get_edition(database, edition.id)
        for work, reading, color, orientation_id, expected_actions in cases:
            with self.subTest(work=work):
                self.assertEqual(open_clip(self.live, edition.id, work, window,
                                          class_id='旧底板课').status, 200)
                receipt = report(self.live, work, reading)
                self.assertEqual(receipt.status, 200, receipt.body)
                credential = receipt.one('data-handoff')
                handoff = credential['data-handoff']
                self.assertEqual(credential['data-color'], color)

                actual = PhysicalState(next(side for side in loaded.draft.orientations
                                           if side.id == orientation_id))
                issued = []
                for _ in range(12):
                    progress = self.live.request('/progress', work=work, handoff=handoff)
                    if progress.one('data-status')['data-status'] == 'complete':
                        break
                    card = self.live.submit(progress, 'issue-form')
                    action_id = card.one('data-instruction')['data-action']
                    issued.append(action_id)
                    action = next(item for item in loaded.draft.actions if item.id == action_id)
                    honest, after = observe_impression(loaded, actual, action)
                    actual = after
                    pressed = self.press(card, [list(entry) for entry in honest])
                    self.assertEqual(pressed.status, 200, pressed.body)
                self.assertEqual(issued, expected_actions)
                done = self.live.request('/progress', work=work, handoff=handoff)
                self.assertEqual(done.one('data-status')['data-status'], 'complete', done.body)
                sealed = self.live.submit(done, 'seal-form')
                self.assertEqual(sealed.status, 200, sealed.body)
                self.assertEqual(sealed.one('data-handoff')['data-color'], color)
                self.assertEqual([node['data-action'] for node in sealed.with_attribute('data-step')],
                                 expected_actions)
                self.assertEqual([json.loads(node['data-reading'])
                                  for node in sealed.with_attribute('data-step')], [[], []])

    def test_feasible_empty_inspection_reading_is_accepted_as_bracket(self):
        edition = self.live.seed_editions[0]  # 单背向：检窗中心格永远看不到标记
        window = [[2, 1]]
        opened = open_clip(self.live, edition.id, '空读件', window, class_id='单窗课')
        self.assertEqual(opened.status, 200, opened.body)
        receipt = report(self.live, '空读件', [])
        self.assertEqual(receipt.status, 200, receipt.body)
        credential = receipt.one('data-handoff')
        handoff = credential['data-handoff']
        self.assertEqual(credential['data-color'], 'red')
        with closing(connect(self.live.path)) as database:
            piece = ClipStore(database).get_by_work('空读件')
            self.assertEqual(piece.reported_reading, ())
            self.assertEqual(piece.rule.color_for(()), 'red')

        progress = self.live.request('/progress', work='空读件', handoff=handoff)
        card = self.live.submit(progress, 'issue-form')
        self.assertEqual(card.one('data-instruction')['data-action'], 'C')
        self.assertEqual(self.press(card, []).one('data-position')['data-position'], '1')
        progress = self.live.request('/progress', work='空读件', handoff=handoff)
        card = self.live.submit(progress, 'issue-form')
        self.assertEqual(card.one('data-instruction')['data-action'], 'F甲')
        self.assertEqual(self.press(card, []).one('data-position')['data-position'], '2')
        done = self.live.request('/progress', work='空读件', handoff=handoff)
        self.assertEqual(done.one('data-status')['data-status'], 'complete')
        sealed = self.live.submit(done, 'seal-form')
        self.assertEqual(sealed.status, 200, sealed.body)
        self.assertEqual(sealed.one('data-handoff')['data-handoff'], handoff)
        self.assertEqual([node['data-action'] for node in sealed.with_attribute('data-step')],
                         ['C', 'F甲'])
