import hmac, json, re, ssl, os
from pathlib import Path
from uuid import UUID
import uvicorn
from starlette.requests import Request
from starlette.responses import Response
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

HOST = 'mcp.mcp-unifi.svc.cluster.local:8443'
ROUTES = {
    'unifi_list_firewall_zones': 'firewall/zones',
    'unifi_list_firewall_policies': 'firewall/policies',
    'unifi_list_traffic_matching_lists': 'traffic-matching-lists',
    'unifi_get_firewall_policy_ordering': 'firewall/policies/ordering',
    'unifi_get_traffic_matching_list': 'traffic-matching-lists/{trafficMatchingListId}',
}


def build(site, key, caller, host, ca=None, port=443):
    if not re.fullmatch('[A-Za-z0-9]{48}', caller) or key == caller:
        raise ValueError('invalid caller')
    if not re.fullmatch('[!-~]{16,512}', key) or str(UUID(site)) != site:
        raise ValueError('invalid configuration')
    label = r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?'
    if len(host) > 253 or not all(re.fullmatch(label, part) for part in host.split('.')):
        raise ValueError('invalid console host')
    if type(port) is not int or not 1 <= port <= 65535 or ca == '':
        raise ValueError('invalid transport configuration')
    server = MCPServer('firewall', log_level='CRITICAL')
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False)

    import httpx
    tls = ssl.create_default_context(cafile=ca)

    async def read(name, args):
        path = ROUTES[name].format(**args)
        url = f'https://{host}:{port}/proxy/network/integration/v1/sites/{site}/{path}'
        params = {} if '{' in ROUTES[name] else args
        try:
            async with httpx.AsyncClient(verify=tls, trust_env=False, follow_redirects=False, timeout=6) as client:
                async with client.stream('GET', url, params=params, headers={'X-API-Key':key,'Accept-Encoding':'identity'}) as r:
                    if r.status_code != 200 or r.headers.get('content-encoding','identity') != 'identity':
                        raise ValueError
                    body = bytearray()
                    async for chunk in r.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 512000:
                            raise ValueError
                    data = json.loads(body)
                    if not isinstance(data, dict) or 'error' in data:
                        raise ValueError
                    if name.startswith('unifi_list'):
                        if not isinstance(data['data'], list) or not all(isinstance(row, dict) for row in data['data']):
                            raise ValueError
                        if any(type(data[k]) is not int for k in ('offset','count','totalCount')):
                            raise ValueError
                        if data['offset'] != args['offset'] or data['count'] != len(data['data']) or data['count'] > args['limit'] or data['totalCount'] < data['offset'] + data['count']:
                            raise ValueError
                    elif name.endswith('ordering'):
                        order = data['orderedFirewallPolicyIds']
                        if not all(isinstance(order[k], list) for k in ('beforeSystemDefined','afterSystemDefined')):
                            raise ValueError
                    elif data['id'] != args['trafficMatchingListId']:
                        raise ValueError
                    result = json.dumps(data, allow_nan=False)
                    if any(json.dumps(secret)[1:-1] in result for secret in (key, caller)):
                        raise ValueError
                    return result
        except Exception:
            raise ValueError('Firewall read failed; results incomplete') from None

    def register(name):
        async def page(offset: int = 0, limit: int = 25):
            return await read(name, dict(offset=offset, limit=limit))

        async def ordering(sourceFirewallZoneId: str, destinationFirewallZoneId: str):
            return await read(name, dict(sourceFirewallZoneId=sourceFirewallZoneId, destinationFirewallZoneId=destinationFirewallZoneId))

        async def group(trafficMatchingListId: str):
            return await read(name, dict(trafficMatchingListId=trafficMatchingListId))

        fn = page if name.startswith('unifi_list') else ordering if name.endswith('ordering') else group
        server.tool(name=name, annotations=hints, description=name.replace('_', ' '))(fn)

    for name in ROUTES:
        register(name)
    inner = server.streamable_http_app(stateless_http=True, json_response=True, max_request_body_size=16384,
        transport_security=TransportSecuritySettings(allowed_hosts=[HOST]))

    async def app(scope, receive, send):
        if scope['type'] != 'http':
            return await inner(scope, receive, send)
        request = Request(scope, receive)
        auth = request.headers.getlist('authorization')
        if len(auth) != 1 or not hmac.compare_digest(auth[0].encode(), ('Bearer '+caller).encode()):
            return await Response(status_code=401)(scope, receive, send)
        if request.method != 'POST' or scope['raw_path'] != b'/mcp' or scope['query_string'] or 'origin' in request.headers:
            return await Response(status_code=405)(scope, receive, send)
        try:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 16384:
                    raise ValueError
            def unique_object(pairs):
                obj = dict(pairs)
                if len(obj) != len(pairs):
                    raise ValueError
                return obj

            msg = json.loads(body.decode('utf-8'), object_pairs_hook=unique_object)
            method = msg['method']
            if method == 'tools/call':
                p = msg['params']
                name, args = p['name'], p.get('arguments', {})
                if name not in ROUTES or not isinstance(args, dict) or set(p) - {'name','arguments','_meta'}:
                    raise ValueError
                if name.startswith('unifi_list'):
                    if set(args) - {'offset','limit'} or any(type(v) != int for v in args.values()) or not 0 <= args.get('offset',0) <= 100000 or not 1 <= args.get('limit',25) <= 200:
                        raise ValueError
                else:
                    fields = {'sourceFirewallZoneId','destinationFirewallZoneId'} if name.endswith('ordering') else {'trafficMatchingListId'}
                    if set(args) != fields or any(type(v) != str or str(UUID(v)) != v for v in args.values()):
                        raise ValueError
            elif method not in ('initialize','notifications/initialized','tools/list','ping'):
                raise ValueError
            payload = json.dumps(msg, allow_nan=False).encode()
        except (ValueError, TypeError, KeyError, RecursionError):
            return await Response(status_code=400)(scope, receive, send)

        async def replay():
            nonlocal payload
            if payload is None:
                return await receive()
            content, payload = payload, None
            return {'type':'http.request', 'body':content, 'more_body':False}
        return await inner(scope, replay, send)
    return app


def rotating_tls(config, factory):
    # Kubernetes swaps the Secret directory symlink. Never mutate a live context.
    listener = factory()
    current = listener
    generation = None

    def select(conn, name, context):
        nonlocal current, generation
        try:
            paths = tuple(Path(p).resolve(strict=True) for p in (config.ssl_certfile, config.ssl_keyfile))
            if paths != generation:
                current = factory()
                generation = paths
            conn.context = current
        except OSError:
            return ssl.ALERT_DESCRIPTION_INTERNAL_ERROR

    listener.sni_callback = select
    return listener


if __name__ == '__main__':
    def field(name):
        return Path('/run/auth',name).read_text()
    app = build(field('UNIFI_SITE_ID'), field('UNIFI_API_KEY'), field('UNIFI_MCP_CALLER'), os.environ['CONSOLE_HOST'], os.getenv('CONSOLE_CA'))
    uvicorn.run(app, host='0.0.0.0', port=8443, ssl_context_factory=rotating_tls, ssl_certfile='/run/tls/tls.crt', ssl_keyfile='/run/tls/tls.key', access_log=False, log_level='critical', proxy_headers=False, ws='none', limit_concurrency=16)
