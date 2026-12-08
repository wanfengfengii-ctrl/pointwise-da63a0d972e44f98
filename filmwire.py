import http.client
import json
import sqlite3
from contextlib import contextmanager
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit


class ApiError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


class TransportError(Exception):
    pass


def object_value(value):
    if not isinstance(value, dict):
        raise ApiError(400, 'expected_object')
    return value


def field(body, name):
    if name not in body:
        raise ApiError(400, 'missing_' + name)
    return body[name]


def identifier(value):
    if not isinstance(value, str) or not value or value != value.strip() or '\x00' in value:
        raise ApiError(400, 'invalid_identifier')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ApiError(400, 'invalid_identifier') from exc
    return value


def key(body, name):
    return identifier(field(body, name))


def integer(value, minimum=0):
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise ApiError(400, 'invalid_integer')
    return value


def origin_port(origin):
    if not isinstance(origin, str):
        raise ApiError(400, 'invalid_screen_origin')
    try:
        url = urlsplit(origin)
        port = url.port
    except ValueError as exc:
        raise ApiError(400, 'invalid_screen_origin') from exc
    if (url.scheme != 'http' or url.hostname != '127.0.0.1' or not port
            or url.username is not None or url.password is not None
            or url.path not in ('', '/') or url.query or url.fragment):
        raise ApiError(400, 'invalid_screen_origin')
    return port


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def call(origin, path, body):
    connection = http.client.HTTPConnection('127.0.0.1', origin_port(origin), timeout=5)
    try:
        connection.request('POST', path, json_text(body).encode('utf-8'),
                           {'Content-Type': 'application/json'})
        response = connection.getresponse()
        payload = json.loads(response.read().decode('utf-8'))
        status = response.status
    except (OSError, http.client.HTTPException, UnicodeError, ValueError) as exc:
        raise TransportError(path) from exc
    finally:
        connection.close()
    if not isinstance(payload, dict):
        raise TransportError(path)
    if status != 200:
        raise ApiError(status, payload.get('error', 'upstream_error'))
    return payload


@contextmanager
def database(path):
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        yield db
    finally:
        db.close()


@contextmanager
def atomic(db, *, write=True):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


class JsonHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def do_POST(self):
        try:
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 1024 * 1024:
                    raise ValueError('invalid body length')
                body = json.loads(self.rfile.read(size).decode('utf-8'))
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise ApiError(400, 'invalid_json') from exc
            result = self.route(self.path, object_value(body))
        except ApiError as exc:
            self.send_json(exc.status, {'error': exc.code})
        except TransportError:
            self.send_json(503, {'error': 'upstream_unavailable'})
        except sqlite3.OperationalError as exc:
            self.log_error('SQLite operation failed: %s', exc)
            self.send_json(503, {'error': 'store_unavailable'})
        else:
            outcome = result
            if (isinstance(outcome, tuple) and len(outcome) == 2
                    and type(outcome[0]) is int):
                status, payload = outcome
            else:
                status, payload = 200, outcome
            self.send_json(status, payload)

    def send_json(self, status, result):
        payload = json_text(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def log_request(self, code='-', size='-'):
        pass


def bind_server(handler, app, port):
    return ThreadingHTTPServer(('127.0.0.1', port), partial(handler, app=app))


@contextmanager
def running_server(server):
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
