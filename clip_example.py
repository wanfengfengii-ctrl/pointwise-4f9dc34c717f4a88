"""Four-corner classroom inputs and a check of their ordinary V1 workflow."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.support import LiveClass


LAYOUT = {
    'id': 'corner-clips',
    'title': '四角夹试压',
    'grid': {'width': 3, 'height': 3},
    'marks': [{'id': 'm', 'cell': [0, 0]}],
    'orientations': [
        {'id': 'A', 'transform': 'identity'},
        {'id': 'B', 'transform': 'reflect_x'},
        {'id': 'C', 'transform': 'reflect_y'},
        {'id': 'D', 'transform': 'rotate_180'},
    ],
    'target': [[1, 1]],
    'actions': [
        {'id': 'FAB', 'orientations': ['A', 'B'], 'ink': [[1, 1]]},
        {'id': 'FAC', 'orientations': ['A', 'C'], 'ink': [[1, 1]]},
        {'id': 'FBD', 'orientations': ['B', 'D'], 'ink': [[1, 1]]},
        {'id': 'FCD', 'orientations': ['C', 'D'], 'ink': [[1, 1]]},
    ],
}
WINDOWS = {'full': [[0, 0], [2, 0], [0, 2], [2, 2]], 'diagonal': [[0, 0], [2, 2]]}
READINGS = {
    'full': {'A': [[0, 0, 'm']], 'B': [[2, 0, 'm']], 'C': [[0, 2, 'm']], 'D': [[2, 2, 'm']]},
    'diagonal': {'A': [[0, 0, 'm']], 'B': [], 'C': [], 'D': [[2, 2, 'm']]},
}


def edition_ids(page):
    return {int(row['data-edition']) for row in page.with_attribute('data-edition')}


def check_v1():
    with TemporaryDirectory(prefix='clip-example-') as folder:
        live = LiveClass(Path(folder) / 'classroom.sqlite3')
        try:
            live.start()
            home = live.request('/')
            saved = live.submit(home, 'edition-form', operation='freeze',
                                layout=json.dumps(LAYOUT, ensure_ascii=False))
            assert saved.status == 200, saved.body
            added = edition_ids(saved) - edition_ids(home)
            assert len(added) == 1, saved.body
            edition = added.pop()
            work = '普通对照'
            class_id = '四角夹课堂'
            opened = live.submit(saved, 'open-form', edition=edition, work=work, **{'class': class_id})
            assert opened.status == 200, opened.body
            assert opened.one('data-status')['data-status'] == 'blocked', opened.body

            issued = live.request('/issue', method='POST', work=work, request_id='fixture-v1')
            assert issued.status == 409 and not issued.with_attribute('data-instruction'), issued.body
            sealed = live.request('/seal', method='POST', work=work)
            assert sealed.status == 409, sealed.body
            listing = live.request('/class', **{'class': class_id})
            assert listing.status == 200 and listing.one('data-count')['data-count'] == '0', listing.body
            print(json.dumps({'edition': edition, 'work': work, 'progress': 'blocked',
                              'issue_status': issued.status, 'seal_status': sealed.status,
                              'specimens': 0}, ensure_ascii=False))
        finally:
            live.stop()


def check_clips():
    """走一遍 CLIPS.md 的双色夹课堂样板：对角窗拒件、全角窗开件与办结封样。"""
    with TemporaryDirectory(prefix='clip-example-clips-') as folder:
        live = LiveClass(Path(folder) / 'classroom.sqlite3')
        try:
            live.start()
            home = live.request('/')
            saved = live.submit(home, 'edition-form', operation='freeze',
                                layout=json.dumps(LAYOUT, ensure_ascii=False))
            assert saved.status == 200, saved.body
            added = edition_ids(saved) - edition_ids(home)
            assert len(added) == 1, saved.body
            edition = added.pop()

            rejected = live.request('/clip/open', method='POST', edition=edition,
                                     **{'class': '四角夹课堂'}, work='对角拒件',
                                     window=json.dumps(WINDOWS['diagonal']))
            assert rejected.status == 409, rejected.body
            assert live.request('/clip/inspect', work='对角拒件').status == 404

            work = '全角夹件'
            opened = live.request('/clip/open', method='POST', edition=edition,
                                 **{'class': '四角夹课堂'}, work=work,
                                 window=json.dumps(WINDOWS['full']))
            assert opened.status == 200, opened.body
            receipt = live.request('/clip/inspect', method='POST', work=work,
                                   reading=json.dumps(READINGS['full']['A']))
            assert receipt.status == 200, receipt.body
            credential = receipt.one('data-handoff')
            handoff = credential['data-handoff']
            color = credential['data-color']
            assert receipt.one('data-color')['data-color'] == color

            progress = live.request('/progress', work=work, handoff=handoff)
            assert progress.status == 200
            assert progress.one('data-status')['data-status'] in ('ready', 'pending')
            card = live.submit(progress, 'issue-form')
            action = card.one('data-instruction')['data-action']
            assert action == 'FAC', action
            pressed = live.submit(card, 'pressed-form', reading='[]')
            assert pressed.status == 200, pressed.body
            done = live.request('/progress', work=work, handoff=handoff)
            assert done.one('data-status')['data-status'] == 'complete', done.body
            sealed = live.submit(done, 'seal-form')
            assert sealed.status == 200, sealed.body
            seal_credential = sealed.one('data-handoff')
            assert seal_credential['data-handoff'] == handoff
            assert seal_credential['data-color'] == color
            steps = sealed.with_attribute('data-step')
            assert [[node['data-action'], json.loads(node['data-reading'])] for node in steps] == [['FAC', []]]
            listing = live.request('/class', **{'class': '四角夹课堂'})
            assert listing.one('data-count')['data-count'] == '1'
            print(json.dumps({'edition': edition, 'work': work, 'window': 'full',
                              'reading': READINGS['full']['A'], 'color': color,
                              'handoff': handoff, 'action': action,
                              'steps': [['FAC', []]], 'diagonal_rejected': 409},
                             ensure_ascii=False))
        finally:
            live.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-v1', action='store_true', help='check ordinary work through its HTTP forms')
    parser.add_argument('--check-clips', action='store_true', help='check the two-color clip classroom flow over HTTP')
    args = parser.parse_args()
    if args.check_v1:
        check_v1()
    elif args.check_clips:
        check_clips()
    else:
        print(json.dumps({'layout': LAYOUT, 'windows': WINDOWS, 'readings': READINGS},
                         ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
