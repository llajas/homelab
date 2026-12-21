import json, ssl, threading, http.server, time, uuid, httpx, uvicorn
from pathlib import Path
import runpy
from unittest.mock import patch

if not __debug__:
    raise SystemExit('assertions required')
site, a, b = [str(uuid.uuid4()) for _ in range(3)]
key, token = 'K'*40, 'A'*48
seen = []
class Mock(http.server.BaseHTTPRequestHandler):
    status = 200
    extra = {}
    def log_message(self,*args): pass
    def do_GET(self):
        seen.append((self.command,self.path,self.headers.get('X-API-Key'),self.headers.get('Authorization')))
        self.send_response(self.status)
        self.send_header('Location','/forbidden')
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'data':[{'id':a}],'offset':0,'limit':25,'count':1,'totalCount':1,'id':a,'orderedFirewallPolicyIds':{'beforeSystemDefined':[a],'afterSystemDefined':[b]},**self.extra}).encode() if self.status==200 else b'private failure')
mock=http.server.HTTPServer(('127.0.0.1',0),Mock)
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain('crt','key')
mock.socket=ctx.wrap_socket(mock.socket,server_side=True)
threading.Thread(target=mock.serve_forever,daemon=True).start()
assert Path('chart/server.py').exists(), 'missing five-tool gateway'
from chart.server import build
fields = {'UNIFI_SITE_ID':site, 'UNIFI_API_KEY':key, 'UNIFI_MCP_CALLER':token}
for missing in fields:
    def fixture(path):
        assert path.parent == Path('/run/auth')
        if path.name == missing:
            raise FileNotFoundError(missing)
        return fields[path.name]
    with patch.object(Path,'read_text',fixture), patch.object(uvicorn,'run') as serve:
        try:
            runpy.run_path('chart/server.py',run_name='__main__')
        except FileNotFoundError as exc:
            assert str(exc) == missing
        else:
            raise AssertionError('missing credential accepted')
        serve.assert_not_called()
print('missing projected fields fail before listen')
for bad in ['', ' ', 'a'*47, key, '!'*48]:
    try: build(site,key,bad,'localhost','crt',mock.server_port)
    except ValueError: continue
    raise AssertionError('invalid caller')
for bad in ['', 'https://localhost', 'localhost@other', 'localhost/path', 'localhost:443', 'localhost?', 'a..b', '-bad.example']:
    try: build(site,key,token,bad,'crt',mock.server_port)
    except ValueError: continue
    raise AssertionError('invalid console host accepted')
for bad_site,bad_key in [('',key),('default',key),(site,''),(site,token),(site,key+'\n')]:
    try: build(bad_site,bad_key,token,'localhost','crt',mock.server_port)
    except ValueError: continue
    raise AssertionError('invalid backend configuration accepted')
app=build(site,key,token,'localhost','crt',mock.server_port)
from chart.server import rotating_tls
import tempfile, subprocess
rotation = tempfile.TemporaryDirectory(dir='.')
root = Path(rotation.name).resolve()
live = root/'live'
live.symlink_to(Path.cwd())
s=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8443,ssl_context_factory=rotating_tls,ssl_certfile=str(live/'crt'),ssl_keyfile=str(live/'key'),access_log=False,log_level='error'))
threading.Thread(target=s.run,daemon=True).start()
for _ in range(100):
    if s.started: break
    time.sleep(.02)
client=httpx.Client(verify=ssl.create_default_context(cafile='crt'),trust_env=False,headers={'Host':'mcp.mcp-unifi.svc.cluster.local:8443','Accept':'application/json, text/event-stream'})
url='https://localhost:8443/mcp'
def rpc(method,params,auth=token):
    return client.post(url,headers={'Authorization':'Bearer '+auth} if auth else {},json={'jsonrpc':'2.0','id':1,'method':method,'params':params})
for bad in ['',key]: assert rpc('tools/list',{},bad).status_code==401
names=['unifi_list_firewall_zones','unifi_list_firewall_policies','unifi_list_traffic_matching_lists','unifi_get_firewall_policy_ordering','unifi_get_traffic_matching_list']
assert sorted(t['name'] for t in rpc('tools/list',{}).json()['result']['tools'])==sorted(names)
print('auth and discovery passed')
def call(i,args):
    return rpc('tools/call',dict(name=names[i] if type(i)==int else i,arguments=args))
for i,args in [('unifi_get_wifi',{}),('unifi_delete_firewall_policy',{}),(0,{'siteId':b}),(0,{'method':'PUT'}),(1,{'limit':True}),(1,{'limit':201}),(1,{'offset':-1}),(4,{'trafficMatchingListId':'../wifi'}),(3,{}),(2,{'filter':'x'})]:
    assert call(i,args).status_code==400,(i,args)
for method in ['resources/read','prompts/list','tools/other']:
    assert rpc(method,{}).status_code==400
assert not seen
pair={'sourceFirewallZoneId':a,'destinationFirewallZoneId':b}
for i,args in enumerate([{}, {}, {}, pair, {'trafficMatchingListId':a}]):
    response=call(i,args).json()
    assert not response['result'].get('isError'),response
prefix=f'/proxy/network/integration/v1/sites/{site}/'
paths=['firewall/zones','firewall/policies','traffic-matching-lists']
expected=[p+'?offset=0&limit=25' for p in paths]+[f'firewall/policies/ordering?sourceFirewallZoneId={a}&destinationFirewallZoneId={b}',f'traffic-matching-lists/{a}']
assert seen==[('GET',prefix+p,key,None) for p in expected],seen
for status in [302,403,500]:
    Mock.status=status
    r=call(0,{})
    assert r.json()['result']['isError'] and 'private failure' not in r.text and key not in r.text
assert len(seen)==8
print('five GETs, scope, errors, redirects passed')
from starlette.testclient import TestClient
Mock.status=200
for host,ca in [('127.0.0.1','crt'),('localhost',None)]:
    with TestClient(build(site,key,token,host,ca,mock.server_port)) as c:
        r=c.post('/mcp',headers={**dict(client.headers),'Authorization':'Bearer '+token},json={'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':names[0],'arguments':{}}})
        assert r.json()['result']['isError']
assert len(seen)==8
print('hostname mismatch and untrusted root rejected')
import asyncio, httpx2
from mcp.client.streamable_http import streamable_http_client
from mcp import ClientSession
async def smoke():
    async with httpx2.AsyncClient(verify=ssl.create_default_context(cafile='crt'),trust_env=False,headers={'Host':'mcp.mcp-unifi.svc.cluster.local:8443','Authorization':'Bearer '+token}) as c:
        async with streamable_http_client(url,http_client=c) as streams:
            async with ClientSession(streams[0],streams[1]) as session:
                await session.initialize()
                assert sorted(t.name for t in (await session.list_tools()).tools)==sorted(names)
                assert not (await session.call_tool(names[0],{})).is_error
                print('SDK handshake and zone read passed')
asyncio.run(smoke())
for extra in [{'error':key}, {'note':token}, {'count':True}, {'data':'x'}]:
    Mock.extra=extra
    r=call(0,{})
    assert r.json()['result'].get('isError') and key not in r.text and token not in r.text, 'unsafe upstream success'
# Capture every HTTP method, including ones without a do_* handler.
Mock.extra = {}
wire = []
parse = Mock.parse_request
def record(self):
    ok = parse(self)
    if ok:
        wire.append((self.command, self.path, self.headers.get_all('X-API-Key'),
                     self.headers.get('Authorization'), self.headers.get('Cookie')))
    return ok
Mock.parse_request = record
headers = {'Authorization':'Bearer '+token}
params = {'name':names[0], 'arguments':{}}
message = {'jsonrpc':'2.0','id':3,'method':'tools/call','params':params}
for bad in ['', key, 'B'*48]:
    assert rpc('tools/call',params,bad).status_code == 401
assert client.post(url,headers=list(headers.items())*2,json=message).status_code == 401
for method in ['GET','PUT','DELETE','PATCH','OPTIONS']:
    assert client.request(method,url,headers=headers,json=message).status_code == 405
for suffix in ['/other','?siteId='+b]:
    assert client.post(url+suffix,headers=headers,json=message).status_code == 405
assert client.post(url,headers={**headers,'Origin':'https://example.invalid'},json=message).status_code == 405
for i,valid in enumerate([{}, {}, {}, pair, {'trafficMatchingListId':a}]):
    for field,value in [('siteId',b),('path','/clients'),('method','DELETE'),('includeSecrets',True)]:
        assert call(i,{**valid,field:value}).status_code == 400
for bad in [None, [], {'offset':100001}, {'limit':1.5}, {'limit':'1'}, {'offset':False}]:
    assert call(0,bad).status_code == 400
for raw in [b'{', b'[]', b'x'*16385, json.dumps(message).replace('"arguments": {}','"arguments":{"siteId":"other"},"arguments":{}').encode()]:
    status = client.post(url,headers={**headers,'Content-Type':'application/json'},content=raw).status_code
    assert status == 400, (status, raw.count(b'"arguments"'), len(wire))
assert not wire
for i,valid in enumerate([{}, {}, {}, pair, {'trafficMatchingListId':a}]):
    assert not call(i,valid).json()['result'].get('isError')
assert wire == [('GET',prefix+p,[key],None,None) for p in expected]
for status in [301,307,308,401,403,429,503]:
    Mock.status = status
    r = call(0,{})
    assert r.json()['result']['isError'] and not any(v in r.text for v in (key,token,'private failure'))
Mock.status = 200
for extra in [{'data':[{'name':key}]}, {'data':[{'note':token}]}, {'data':[{'name':'x'*512001}]}]:
    Mock.extra = extra
    r = call(0,{})
    assert r.json()['result']['isError'] and key not in r.text and token not in r.text
assert wire[5:] == [('GET',prefix+expected[0],[key],None,None)]*10
for target,context in [(url,ssl.create_default_context()), (url.replace('localhost','127.0.0.1'),ssl.create_default_context(cafile='crt'))]:
    try:
        httpx.post(target,verify=context,trust_env=False,json=message)
    except httpx.ConnectError as exc:
        assert 'CERTIFICATE_VERIFY_FAILED' in str(exc)
    else:
        raise AssertionError('invalid service certificate accepted')
print('authorization, malformed inputs, wire allowlist, error redaction and service TLS passed')
subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout','key','-out','crt','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],cwd=root,check=True,stderr=subprocess.DEVNULL)
(root/'next').symlink_to(root)
(root/'next').replace(live)
for trust in ['crt',str(root/'crt')]:
    try:
        r = httpx.post(url,verify=ssl.create_default_context(cafile=trust),trust_env=False,headers={'Host':'mcp.mcp-unifi.svc.cluster.local:8443'},json=message)
    except httpx.ConnectError as exc:
        assert trust == 'crt' and 'CERTIFICATE_VERIFY_FAILED' in str(exc)
    else:
        assert trust != 'crt' and r.status_code == 401
print('projected TLS replacement passed without restart')
s.should_exit=True
mock.shutdown()
