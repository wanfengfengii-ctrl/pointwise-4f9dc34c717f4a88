from dataclasses import replace
from unittest import TestCase

from catalog.checks import validate_layout
from catalog.examples import example_drafts
from catalog.layout import FrozenEdition, Mark, PressAction
from proof.guidance import next_action, orientation_path
from proof.impression import apply_impression, is_legal_action
from proof.plate import initial_candidates, visible_marks
from proof.readings import ReadingError, condition_on_reading, group_outcomes, normalize_reading
from proof.replay import ConfirmedImpression, ProofHistoryError, replay_proof


class CalculationTests(TestCase):
    def setUp(self):
        self.edition = FrozenEdition(1, 1, example_drafts()[1])
        self.candidates = initial_candidates(self.edition)
        self.center, self.edge, self.finish_a, self.finish_b = self.edition.draft.actions

    def test_common_first_requires_observable_continuation(self):
        by_side = {state.orientation.id: state for state in self.candidates}
        self.assertEqual([a.id for a in orientation_path(self.edition, by_side['甲'])], ['C', 'F甲'])
        self.assertEqual([a.id for a in orientation_path(self.edition, by_side['乙'])], ['C', 'F乙'])
        centered = group_outcomes(self.edition, self.candidates, self.center)
        self.assertEqual(set(centered), {()})
        self.assertEqual({state.orientation.id for state in centered[()]}, {'甲', '乙'})
        self.assertEqual(next_action(self.edition, centered[()]).status, 'blocked')
        result = next_action(self.edition, self.candidates)
        self.assertEqual((result.action.id, result.depth), ('E', 2))
        edged = group_outcomes(self.edition, self.candidates, self.edge)
        self.assertEqual({reading: {state.orientation.id for state in states} for reading, states in edged.items()},
                         {((0, 0, 'a'),): {'甲'}, ((0, 0, 'b'),): {'乙'}})

    def test_cover_persists_and_visible_requirements_use_current_state(self):
        inspect = PressAction('inspect', (), read_window=((0, 0), (4, 0)))
        checked = replace(self.finish_a, requires_marks=('a',))
        edition = replace(self.edition, draft=replace(self.edition.draft, actions=(self.center, self.edge, checked, inspect)))
        validate_layout(edition.draft)
        initial = next(state for state in initial_candidates(edition) if state.orientation.id == '甲')
        after = apply_impression(edition, initial, self.center)
        self.assertEqual(visible_marks(edition, after), ())
        self.assertFalse(is_legal_action(edition, after, checked))
        self.assertEqual(set(group_outcomes(edition, {after}, inspect)), {()})
        observed = apply_impression(edition, initial, self.edge)
        self.assertTrue(is_legal_action(edition, observed, checked))

    def test_same_observation_keeps_all_candidates_and_cycles_do_not_win(self):
        cycle = PressAction('peek', (), read_window=((2, 0),))
        edition = replace(self.edition, draft=replace(self.edition.draft,
                          marks=(Mark('same', (2, 0)),), actions=(cycle, self.center, self.finish_a, self.finish_b)))
        validate_layout(edition.draft)
        start = initial_candidates(edition)
        matched = condition_on_reading(edition, start, cycle, [[2, 0, 'same']])
        self.assertEqual(matched, start)
        self.assertEqual(next_action(edition, start).status, 'blocked')
        supported = replace(self.edition, draft=replace(self.edition.draft, actions=(cycle,) + self.edition.draft.actions))
        self.assertEqual(next_action(supported, initial_candidates(supported)).action.id, 'E')

    def test_reading_order_and_replay_integrity(self):
        self.assertEqual(normalize_reading([[0, 1, 'z'], [3, 0, 'b'], [3, 0, 'a']]),
                         ((3, 0, 'a'), (3, 0, 'b'), (0, 1, 'z')))
        for bad in (None, [], [[True, 0, 'a']], [[0, 0, 'a'], [0, 0, 'a']]):
            if bad == []:
                self.assertEqual(normalize_reading(bad), ())
            else:
                with self.assertRaises(ReadingError):
                    normalize_reading(bad)
        recorded = ConfirmedImpression(1, 1, 'E', ((0, 0, 'b'),))
        self.assertEqual({state.orientation.id for state in replay_proof(self.edition, [recorded])}, {'乙'})
        for history in ([replace(recorded, position=2)], [replace(recorded, reading=())],
                        [recorded, ConfirmedImpression(2, 1, 'F乙', ())]):
            with self.assertRaises(ProofHistoryError):
                replay_proof(self.edition, history)
