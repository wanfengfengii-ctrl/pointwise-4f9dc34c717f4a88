from dataclasses import dataclass
from html import escape
from urllib.parse import urlencode


@dataclass(frozen=True)
class Response:
    status: int
    body: str = ''
    content_type: str = 'text/html; charset=utf-8'
    location: str | None = None


class RequestError(ValueError):
    def __init__(self, message, status=422):
        self.status = status
        super().__init__(message)


def text(value):
    return escape(str(value), quote=True)


def url(path, **parameters):
    return f'{path}?{urlencode(parameters)}' if parameters else path


def link(path, label, **parameters):
    return f'<a href="{text(url(path, **parameters))}">{text(label)}</a>'


def hidden(name, value):
    return f'<input type="hidden" name="{text(name)}" value="{text(value)}">'


def positive_id(form, name):
    raw = form.get(name, '')
    if raw.isascii() and raw.isdecimal() and len(raw) <= 19:
        value = int(raw)
        if 0 < value <= 2**63 - 1:
            return value
    raise RequestError(f'{name} 需要有效的正整数编号')


def redirect(path, **parameters):
    return Response(303, location=url(path, **parameters))


def page(title, body, *, status=200, notice='', error=''):
    feedback = ''
    if notice:
        feedback = f'<p role="status" class="notice">{text(notice)}</p>'
    if error:
        feedback = f'<p role="alert" class="error">{text(error)}</p>'
    return Response(status, f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{text(title)} · 河西拓印</title><link rel="stylesheet" href="/style.css"></head>
<body><header><a href="/">河西社区拓印教室</a></header><main>
<h1>{text(title)}</h1>{feedback}{body}</main></body></html>''')
