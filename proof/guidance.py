from collections import deque
from dataclasses import dataclass

from catalog.layout import PressAction
from proof.impression import apply_impression, is_legal_action, legal_actions
from proof.plate import is_complete
from proof.readings import group_outcomes


@dataclass(frozen=True)
class GuidanceResult:
    status: str
    action: PressAction | None = None
    depth: int | None = None


def orientation_path(edition, initial):
    pending = deque([initial])
    parents = {initial: None}
    while pending:
        current = pending.popleft()
        if is_complete(edition, current):
            path = []
            while parents[current] is not None:
                current, action = parents[current]
                path.append(action)
            return tuple(reversed(path))
        for action in legal_actions(edition, current):
            after = apply_impression(edition, current, action)
            if after not in parents:
                parents[after] = current, action
                pending.append(after)
    return None


def _reachable_graph(edition, start):
    pending = deque([start])
    visited = {start}
    goals = set()
    graph = {}
    while pending:
        candidates = pending.popleft()
        if all(is_complete(edition, state) for state in candidates):
            goals.add(candidates)
            continue
        edges = []
        for action in edition.draft.actions:
            if not all(is_legal_action(edition, state, action) for state in candidates):
                continue
            outcomes = frozenset(group_outcomes(edition, candidates, action).values())
            edges.append((action, outcomes))
            for successor in outcomes - visited:
                visited.add(successor)
                pending.append(successor)
        graph[candidates] = edges
    return goals, graph


def next_action(edition, candidates):
    start = frozenset(candidates)
    if not start:
        raise ValueError('校样至少需要一个相容的实体解释')
    if len(start) == 1:
        path = orientation_path(edition, next(iter(start)))
        if path is None:
            return GuidanceResult('blocked')
        if not path:
            return GuidanceResult('complete', depth=0)
        return GuidanceResult('ready', path[0], len(path))
    if all(is_complete(edition, state) for state in start):
        return GuidanceResult('complete', depth=0)

    winning, graph = _reachable_graph(edition, start)
    depth = 1
    while graph:
        added = {}
        for candidates, edges in graph.items():
            for action, successors in edges:
                if successors <= winning:
                    added[candidates] = action
                    break
        if start in added:
            return GuidanceResult('ready', added[start], depth)
        if not added:
            break
        winning.update(added)
        for candidates in added:
            del graph[candidates]
        depth += 1
    return GuidanceResult('blocked')
