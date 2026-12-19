"""Private Streamable HTTP bridge. No arbitrary REST paths, prompts or commands."""
import hmac
import http.client
import json
import os
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

READ = {'vault_read', 'vault_get_document_map', 'search_simple', 'tag_list', 'active_file_get_path'}
WRITE = {'vault_append', 'vault_write', 'vault_patch', 'open_file'}
MAX = 2 * 1024 * 1024


def auth(header, key):
    return len(key) >= 32 and header.isascii() and key.isascii() and hmac.compare_digest(header, 'Bearer ' + key)


def allowed(msg, write):
    if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0':
        return False
    method = msg.get('method')
    if method in ('initialize', 'notifications/initialized', 'ping', 'tools/list'):
        return True
    params = msg.get('params')
    if method != 'tools/call' or not isinstance(params, dict):
        return False
    name = params.get('name')
    args = params.get('arguments', {})
    if not isinstance(args, dict) or not isinstance(name, str):
        return False
    if name not in READ and not (write and name in WRITE):
        return False
    if name.startswith('vault_') or name == 'open_file':
        path = args.get('path')
        if not isinstance(path, str) or not path.endswith('.md') or any(c in path for c in '\\%:\x00'):
            return False
        if any(not part or part.startswith('.') for part in path.split('/')):
            return False
    if name == 'vault_write':
        return args.get('ifNoneMatch') == '*' and 'ifMatch' not in args
    if name == 'vault_patch':
        return (args.get('operation') in ('append', 'prepend', 'replace') and
                args.get('scope', 'content') == 'content' and bool(args.get('ifMatch')))
    return True


def filter_result(method, data, write):
    result = data.get('result')
    if method == 'tools/list' and result is not None:
        permitted = READ | WRITE if write else READ
        result['tools'] = [t for t in result['tools'] if t['name'] in permitted]
    if method == 'initialize' and result is not None:
        result['capabilities'] = {'tools': {}}
        result.pop('instructions', None)
    return data


def decode(mime, body):
    if mime == 'text/event-stream':
        # One finite RPC, never an unbounded subscription.
        frames = [line[5:] for line in body.splitlines() if line.startswith(b'data:')]
        if len(frames) != 1:
            raise ValueError('Unexpected SSE response')
        body = frames[0]
    return json.loads(body)


class Bridge(BaseHTTPRequestHandler):
    timeout = 25

    def log_message(self, *args):
        pass  # No URLs, tokens or note content in logs.

    def answer(self, code, body=b'', session=None):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        if session:
            self.send_header('Mcp-Session-Id', session)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(405)

    def do_DELETE(self):
        self.forward()

    def do_POST(self):
        self.forward()

    def forward(self):
        if self.path != '/mcp' or 'Origin' in self.headers or 'Transfer-Encoding' in self.headers:
            return self.answer(403)
        try:
            caller = Path('/caller/password').read_text().strip()
        except OSError:
            return self.answer(503)
        if not auth(self.headers.get('Authorization',''), caller):
            return self.answer(401)
        write = os.environ.get('WRITES') == 'true'
        method = None
        body = None
        if self.command == 'POST':
            try:
                n = int(self.headers.get('Content-Length', '0'))
                if not 0 < n <= MAX:
                    return self.answer(413)
                msg = json.loads(self.rfile.read(n))
                if not allowed(msg, write):
                    return self.answer(403)
                method = msg['method']
                body = json.dumps(msg, allow_nan=False).encode()
            except (ValueError, RecursionError):
                return self.answer(400)
        headers = {'Accept':'application/json, text/event-stream', 'Content-Type':'application/json',
                   'Authorization':'Bearer ' + Path('/runtime/key').read_text()}
        for field in ('Mcp-Session-Id', 'Mcp-Protocol-Version'):
            if field in self.headers:
                headers[field] = self.headers[field]
        if 'Mcp-Method' in self.headers and method:
            headers['Mcp-Method'] = method
            if method == 'tools/call':
                headers['Mcp-Name'] = msg['params']['name']
        conn = http.client.HTTPConnection('127.0.0.1', 27123, timeout=20)
        try:
            conn.request(self.command, '/mcp/', body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read(MAX + 1)
            if len(data) > MAX or resp.status >= 300:
                return self.answer(404 if resp.status == 404 else 502)
            if data:
                result = decode(resp.headers.get_content_type(), data)
                data = json.dumps(filter_result(method, result, write)).encode()
            return self.answer(resp.status, data, resp.getheader('Mcp-Session-Id'))
        except (OSError, ValueError, KeyError, AttributeError, TypeError, http.client.HTTPException):
            return self.answer(502)
        finally:
            conn.close()


if __name__ == '__main__':
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain('/tls/tls.crt', '/tls/tls.key')
    server = ThreadingHTTPServer(('0.0.0.0', 8443), Bridge)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
