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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-v1', action='store_true', help='check ordinary work through its HTTP forms')
    args = parser.parse_args()
    if args.check_v1:
        check_v1()
    else:
        print(json.dumps({'layout': LAYOUT, 'windows': WINDOWS, 'readings': READINGS},
                         ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
