import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'charts/obsidian/files'))
import bridge

class Access(unittest.TestCase):
    def call(self,name,args=None,write=False):
        return bridge.allowed({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args or {}}},write)

    def test_scope(self):
        for method in ['resources/read','prompts/get','other']:
            self.assertFalse(bridge.allowed({'jsonrpc':'2.0','id':1,'method':method},True))
        self.assertFalse(bridge.allowed([],True))
        for name in ['vault_delete','vault_move','command_execute','vault_get_download_url','vault_write','vault_patch','vault_append']:
            self.assertFalse(self.call(name))
        for name in ['vault_delete','command_execute','vault_get_download_url','vault_move']:
            self.assertFalse(self.call(name,write=True))
        self.assertTrue(self.call('search_simple',{'query':'fixture'}))
        self.assertTrue(self.call('vault_read',{'path':'Example.md'}))
        self.assertTrue(self.call('vault_append',{'path':'Inbox/Example.md','content':'note'},True))
        for path in ['.obsidian/plugins/x/data.json','../Example.md','/Example.md','.git/config','sub/../Example.md','sub/.hidden.md','sub\\Example.md','Example.js']:
            self.assertFalse(self.call('vault_append',{'path':path},True))
        self.assertFalse(self.call('vault_write',{'path':'Inbox/Example.md'},True))
        self.assertTrue(self.call('vault_write',{'path':'Inbox/Example.md','ifNoneMatch':'*'},True))
        self.assertFalse(self.call('vault_patch',{'path':'Example.md','operation':'delete'},True))

    def test_inventory(self):
        data = {'result':{'tools':[{'name':'vault_read'},{'name':'vault_append'},{'name':'command_execute'}]}}
        self.assertEqual(bridge.filter_result('tools/list',data,False)['result']['tools'],[{'name':'vault_read'}])
    def test_transport(self):
        value = {'jsonrpc':'2.0','id':1,'result':{}}
        body = json.dumps(value).encode()
        self.assertEqual(bridge.decode('text/event-stream',b'event: message\r\ndata: '+body+b'\r\n\r\n'),value)
        self.assertEqual(bridge.decode('application/json',body),value)
        for token in ['', 'short', 'x'*32]:
            self.assertFalse(bridge.auth('Bearer '+token, 'a'*32))
        self.assertFalse(bridge.auth('Bearer ',''))
        self.assertTrue(bridge.auth('Bearer '+'x'*32, 'x'*32))

if __name__ == '__main__':
    unittest.main()
