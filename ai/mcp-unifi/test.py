import json, ssl, threading, http.server, time, uuid, httpx, uvicorn
from pathlib import Path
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
s=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8443,ssl_certfile='crt',ssl_keyfile='key',access_log=False,log_level='error'))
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
s.should_exit=True
mock.shutdown()
