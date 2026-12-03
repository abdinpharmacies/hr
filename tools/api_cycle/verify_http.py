import concurrent.futures
import json
from pathlib import Path
from uuid import uuid4
import requests
import time
import xmlrpc.client
c=json.loads(Path('/tmp/api-cycle-work/connection.json').read_text())
assert c['database'].startswith('codex_api_'), 'Use an isolated codex_api_ destination'
headers={'Authorization':'Bearer '+c['key'],'X-Odoo-Database':c['database'],'X-Branch-Replica':str(c['replica_serial'])}
def call(action,payload,json2=False):
 payload=dict(payload,origin=c['origin'])
 url=c['url']+('/json/2/ab_central_sync_gateway/execute' if json2 else '/ab_central_sync/v4/'+action)
 for attempt in range(10):
  response=requests.post(url,headers=headers,json={'action':action,'payload':payload} if json2 else payload,timeout=30)
  if response.status_code != 503:break
  time.sleep(0.05*(attempt+1))
 assert response.status_code==200,(response.status_code,response.text[:200])
 return response.json()
assert call('connection',{},True)['version']==4
request_id=str(uuid4())
body={'version':4,'request_id':request_id,'model':'ab_doctor','operation':'create','source_reference':request_id,'values':{'name':'HTTP Doctor','code':'H'+uuid4().hex[:8],'specialty':'General'}}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
 results=list(executor.map(lambda _:call('submit',body),range(4)))
assert all(r['state']=='pending_replication' for r in results),results
assert len({r['result']['id'] for r in results})==1
query={'request_id':request_id}
assert call('status',query)['state']=='pending_replication'
batch=call('replication',query)['replication']
assert results[0]['replication_revision'] == batch['revision']
assert call('acknowledge',dict(query,revision=batch['revision']))['state']=='completed'
assert call('submit',body)['state']=='completed'
response=requests.post(c['url']+'/json/2/ab_doctor/search_read',headers=headers,json={'domain':[]},timeout=20)
assert response.status_code in (401,403),response.status_code
spoof=requests.post(c['url']+'/ab_central_sync/v4/connection',headers=headers,json={'origin':str(uuid4())},timeout=20)
assert spoof.status_code==403
print('PASS: HTTP and JSON-2, four simultaneous retries, status recovery, acknowledgment, direct-RPC rejection, branch spoof rejection')

stock_headers=dict(headers, **{'X-Branch-Replica':str(c['replica_serial'])})
stock=requests.post(c['url']+'/ab_central_sync/v3/connection',headers=stock_headers,json={'origin':c['origin'],'allow_legacy_ledger':True},timeout=30)
assert stock.status_code==200,(stock.status_code,stock.text[:200])
stock_headers['X-Branch-Replica']=str(c['replica_serial']+1)
assert requests.post(c['url']+'/ab_central_sync/v3/connection',headers=stock_headers,json={'origin':c['origin'],'allow_legacy_ledger':True},timeout=30).status_code==403
print('PASS: one Central key serves the existing inventory API and model gateway; inventory branch spoofing rejected')

other_headers=dict(headers, **{'X-Branch-Replica':str(c['other_replica_serial'])})
other=requests.post(c['url']+'/json/2/ab_central_sync_gateway/execute',headers=other_headers,json={'action':'connection','payload':{'origin':c['other_origin']}},timeout=20)
assert other.status_code==200 and other.json()['version']==4
other=requests.post(c['url']+'/ab_central_sync/v4/status',headers=other_headers,json={'origin':c['other_origin'],'request_id':request_id},timeout=20)
assert other.status_code==200 and other.json()['state']=='not_found'
for scoped_headers,origin,store_code in [(headers,c['origin'],c['store_code']),(other_headers,c['other_origin'],c['other_store_code'])]:
    response=requests.post(c['url']+'/ab_central_sync/v3/connection',headers=scoped_headers,json={'origin':origin,'allow_legacy_ledger':True},timeout=20)
    assert response.status_code==200 and response.json()['stores']==[store_code]
print('PASS: one Central key connects two branch serials; inventory scopes and model request histories remain separate')

missing_serial={k:v for k,v in headers.items() if k!='X-Branch-Replica'}
response=requests.post(c['url']+'/ab_central_sync/v4/connection',headers=missing_serial,json={'origin':c['origin']},timeout=20)
assert response.status_code==403
rpc_args=[c['database'],c['user_id'],c['key'],'ab_doctor','search_read',[[]],{'fields':['name']}]
response=requests.post(c['url']+'/jsonrpc',json={'jsonrpc':'2.0','method':'call','params':{'service':'object','method':'execute_kw','args':rpc_args},'id':1},timeout=20)
assert response.status_code in (401,403) or response.json().get('error')
xml_body=xmlrpc.client.dumps(tuple(rpc_args),methodname='execute_kw',allow_none=True)
response=requests.post(c['url']+'/xmlrpc/2/object',data=xml_body,headers={'Content-Type':'text/xml'},timeout=20)
if response.status_code==200:
    try:xmlrpc.client.loads(response.content)
    except xmlrpc.client.Fault:pass
    else:raise AssertionError('Direct XML-RPC accepted the Central synchronization key')
else:assert response.status_code in (401,403,500)
response=requests.post(c['url']+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':c['database'],'login':c['login'],'password':c['key']},'id':2},timeout=20)
assert response.status_code in (401,403) or response.json().get('error') or not (response.json().get('result') or {}).get('uid')
print('PASS: missing serial, direct JSON-2, JSON-RPC, XML-RPC and API-key login cannot bypass the synchronization gateway')
