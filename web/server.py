import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from archive.readback import SpecimenNotFound
from archive.records import ArchiveStore
from catalog.editions import EditionNotFound
from catalog.examples import seed_examples
from catalog.records import EditionStore
from clip.records import ClipStore
from session.progress import WorkNotFound
from session.records import InstructionNotFound, SessionStore
from storage import connect, transaction
from web import catalog, clips, instructions, observations, specimens
from web.pages import RequestError, Response, link, page, positive_id


STYLE = Path(__file__).with_name('style.css')
MAX_BODY = 128 * 1024
NOT_FOUND = (EditionNotFound, WorkNotFound, InstructionNotFound, SpecimenNotFound)


def initialize_database(path):
    with closing(connect(path)) as database:
        with transaction(database, write=True):
            EditionStore(database).initialize()
            SessionStore(database).initialize()
            ArchiveStore(database).initialize()
            ClipStore(database).initialize()
        return seed_examples(database)


def _get(database, route, fields):
    if route == '/':
        return catalog.show_catalog(database, fields.get('draft', ''))
    if route == '/progress':
        return instructions.show_progress(database, fields.get('work', ''), fields.get('handoff', ''))
    if route == '/observation':
        return observations.show_observation(
            database, fields.get('work', ''), positive_id(fields, 'instruction'),
            fields.get('handoff', ''))
    if route == '/clip/inspect':
        return clips.show_inspect(database, fields.get('work', ''))
    if route == '/class':
        return specimens.show_class_index(database, fields.get('class', ''))
    if route == '/specimen':
        return specimens.show_specimen(database, positive_id(fields, 'specimen'))
    return _missing('找不到此页面')


POST_ROUTES = {
    '/edition': catalog.submit_edition,
    '/open': catalog.submit_open,
    '/clip/open': clips.submit_open,
    '/clip/inspect': clips.submit_inspect,
    '/issue': instructions.submit_issue,
    '/observation': observations.submit_observation,
    '/seal': specimens.submit_seal,
}


def _missing(message):
    return page('未找到', link('/', '返回纸样'), status=404, error=message)


def _fields(encoded):
    try:
        parsed = parse_qsl(encoded, keep_blank_values=True, errors='strict', max_num_fields=24)
    except ValueError as error:
        raise RequestError('无法解析表单', status=400) from error
    result = dict(parsed)
    if len(result) != len(parsed):
        raise RequestError('表单字段不能重复', status=400)
    return result


def make_handler(database_path, *, quiet=False):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, message_format, *args):
            if not quiet:
                super().log_message(message_format, *args)

        def do_GET(self):
            self._serve('GET')

        def do_POST(self):
            self._serve('POST')

        def _form(self):
            if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                raise RequestError('需要表单编码', status=415)
            length = self.headers.get('Content-Length', '')
            if not length.isascii() or not length.isdecimal() or len(length) > 9:
                raise RequestError('请求长度无效', status=400)
            size = int(length)
            if size > MAX_BODY:
                raise RequestError('纸样表单过大', status=413)
            try:
                raw = self.rfile.read(size).decode('utf-8')
            except UnicodeDecodeError as error:
                raise RequestError('需要 UTF-8 表单', status=400) from error
            return _fields(raw)

        def _route(self, method):
            try:
                request = urlsplit(self.path)
            except ValueError as error:
                raise RequestError('无法解析请求地址', status=400) from error
            if method == 'GET' and request.path == '/style.css':
                return Response(200, STYLE.read_text(encoding='utf-8'), 'text/css; charset=utf-8')
            if method == 'POST' and request.path not in POST_ROUTES:
                return _missing('找不到此办理入口')
            with closing(connect(database_path)) as database:
                if method == 'GET':
                    return _get(database, request.path, _fields(request.query))
                return POST_ROUTES[request.path](database, self._form())

        def _serve(self, method):
            try:
                response = self._route(method)
            except RequestError as error:
                response = page('请求未完成', link('/', '返回纸样'), status=error.status, error=str(error))
            except NOT_FOUND as error:
                response = _missing(str(error))
            body = response.body.encode('utf-8')
            self.send_response(response.status)
            self.send_header('Content-Type', response.content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            if response.location is not None:
                self.send_header('Location', response.location)
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _demo():
    import json
    from tempfile import TemporaryDirectory
    from threading import Thread
    from urllib.parse import urlencode
    from urllib.request import urlopen

    from archive.class_index import list_class_specimens
    from archive.readback import read_specimen
    from session.progress import get_progress

    with TemporaryDirectory(prefix='print-class-') as folder:
        path = Path(folder) / 'demo.sqlite3'
        _, edition, _ = initialize_database(path)
        with ThreadingHTTPServer(('127.0.0.1', 0), make_handler(path, quiet=True)) as server:
            thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
            thread.start()
            try:
                base = f'http://127.0.0.1:{server.server_port}'

                def post(route, **fields):
                    with urlopen(base + route, urlencode(fields).encode('utf-8'), timeout=5) as response:
                        return response.read().decode('utf-8')

                work_id = 'demo-乙'
                class_id = '示范课'
                post('/open', work=work_id, edition=edition.id, **{'class': class_id})
                actual = []
                with closing(connect(path)) as database:
                    for request_id, action, reading in (('edge', 'E', [[0, 0, 'b']]), ('finish', 'F乙', [])):
                        html = post('/issue', work=work_id, request_id=request_id)
                        pending = get_progress(database, work_id).snapshot.pending
                        assert pending is not None and pending.action_id == action
                        assert f'data-instruction="{pending.id}"' in html and f'data-action="{action}"' in html
                        receipt = post('/observation', work=work_id, instruction=pending.id, outcome='pressed',
                                       reading=json.dumps(reading))
                        assert f'data-receipt="{pending.id}"' in receipt
                        actual.append(pending.action_id)
                    filed_page = post('/seal', work=work_id)
                    entries = list_class_specimens(database, class_id)
                    assert len(entries) == 1
                    specimen = read_specimen(database, entries[0].specimen_id)
                    assert f'data-filed="{specimen.id}"' in filed_page
                    downstream = [[step.action_id, [list(row) for row in step.reading]] for step in specimen.steps]
                    expected = [['E', [[0, 0, 'b']]], ['F乙', []]]
                    assert downstream == expected and specimen.edition.id == edition.id
                    print('POINTWISE_SCENARIO ' + json.dumps({
                        'case_id': 'W2', 'input': {'edition': edition.id, 'left_window': [0, 0], 'reading': [[0, 0, 'b']]},
                        'expected': ['E', 'F乙'], 'actual': actual,
                        'downstream_expected': expected, 'downstream_actual': downstream,
                        'code_paths': ['proof/guidance.py', 'session/issuance.py', 'web/instructions.py',
                                       'web/observations.py', 'archive/seal.py'],
                        'oracle': '手算：乙将 b 映到左端，边带保留左窗，乙余下必印格为 (3,1)。',
                    }, ensure_ascii=False))
            finally:
                server.shutdown()
                thread.join()


def main(argv=None):
    parser = argparse.ArgumentParser(description='河西社区拓印试压台')
    parser.add_argument('--db', type=Path, default=Path('classroom.sqlite3'))
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--demo', action='store_true')
    args = parser.parse_args(argv)
    if args.demo:
        _demo()
        return
    initialize_database(args.db)
    with ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(args.db)) as server:
        print(f'试压台 http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
