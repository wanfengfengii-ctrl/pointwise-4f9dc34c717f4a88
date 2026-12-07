import json
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from web.server import initialize_database, make_handler


class Page(HTMLParser):
    def __init__(self, status, body):
        super().__init__(convert_charrefs=True)
        self.status = status
        self.body = body
        self.nodes = []
        self.forms = {}
        self.current = None
        self.feed(body)

    def handle_starttag(self, tag, attributes):
        node = dict(attributes)
        self.nodes.append((tag, node))
        if tag == 'form' and 'id' in node:
            self.current = {'action': node['action'], 'method': node['method'], 'fields': {}}
            self.forms[node['id']] = self.current
        if tag == 'input' and self.current is not None and node.get('type') == 'hidden':
            self.current['fields'][node['name']] = node['value']

    def handle_endtag(self, tag):
        if tag == 'form':
            self.current = None

    def with_attribute(self, name):
        return [attributes for _, attributes in self.nodes if name in attributes]

    def one(self, attribute):
        nodes = self.with_attribute(attribute)
        if len(nodes) != 1:
            raise AssertionError(f'Expected one {attribute}, got {len(nodes)} (HTTP {self.status})\n{self.body}')
        return nodes[0]


class LiveClass:
    def __init__(self, path):
        self.path = path
        self.server = None
        self.thread = None

    def start(self):
        self.seed_editions = initialize_database(self.path)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.path, quiet=True))
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        self.root = f'http://127.0.0.1:{self.server.server_port}'

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def request(self, route, *, method='GET', **fields):
        if method.upper() == 'GET':
            parsed = urlsplit(route)
            if fields:
                route = urlunsplit(parsed._replace(query=urlencode(fields)))
            request = Request(self.root + route)
        else:
            request = Request(self.root + route, data=urlencode(fields).encode('utf-8'), method='POST')
        try:
            with urlopen(request, timeout=5) as response:
                return Page(response.status, response.read().decode('utf-8'))
        except HTTPError as error:
            with error:
                return Page(error.code, error.read().decode('utf-8'))

    def submit(self, page, form_id, **changes):
        form = page.forms[form_id]
        return self.request(form['action'], method=form['method'], **(form['fields'] | changes))


class WebCase(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix='print-tests-')
        self.addCleanup(folder.cleanup)
        self.live = LiveClass(Path(folder.name) / 'classroom.sqlite3')
        self.addCleanup(self.live.stop)
        self.live.start()

    def restart(self):
        self.live.stop()
        self.live.start()

    def open_work(self, edition, work, class_id='周六课'):
        home = self.live.request('/')
        return self.live.submit(home, 'open-form', edition=edition, work=work, **{'class': class_id})

    def edit(self, draft, operation='freeze'):
        home = self.live.request('/')
        return self.live.submit(home, 'edition-form', operation=operation,
                                layout=json.dumps(draft, ensure_ascii=False))

    def press(self, card, reading):
        payload = json.dumps(reading, ensure_ascii=False)
        return self.live.submit(card, 'pressed-form', reading=payload)
