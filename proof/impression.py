from dataclasses import replace

from proof.plate import required_cells, visible_marks


class ImpressionError(ValueError):
    pass


def is_legal_action(edition, state, action):
    if action not in edition.draft.actions:
        return False
    if action.orientations and state.orientation.id not in action.orientations:
        return False
    if not required_cells(edition, state).issuperset(action.ink):
        return False
    if not state.inked.issuperset(action.requires_ink) or not state.inked.isdisjoint(action.requires_blank):
        return False
    if action.requires_marks:
        visible = {mark.id for mark in visible_marks(edition, state)}
        return visible.issuperset(action.requires_marks)
    return True


def legal_actions(edition, state):
    return tuple(action for action in edition.draft.actions if is_legal_action(edition, state, action))


def apply_impression(edition, state, action):
    if not is_legal_action(edition, state, action):
        raise ImpressionError(f'动作 {action.id} 不适用于背向 {state.orientation.id} 的当前状态')
    return replace(state, inked=state.inked.union(action.ink), covered=state.covered.union(action.cover))
