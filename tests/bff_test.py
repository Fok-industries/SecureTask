"""Use an isolated PostgreSQL test DB. No Keycloak needed."""
import os,sys,time,json,base64,hashlib
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from unittest.mock import patch
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt,httpx
os.environ.update(DATABASE_URL=os.environ['TEST_DATABASE_URL'],CLIENT_SECRET='test',SESSION_SECRET='test-signing')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bff'))
import main
key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
jwk.update(kid='test',use='sig')
origin={'Origin':main.PUBLIC}
def login(c,name,roles,expected=303,bad=False):
    q=parse_qs(urlparse(c.get('/api/login',follow_redirects=False).headers['location']).query)
    async def exchange(self,url,data):
        assert base64.urlsafe_b64encode(hashlib.sha256(data['code_verifier'].encode()).digest()).decode().rstrip('=')==q['code_challenge'][0]
        claims=dict(iss=main.ISSUER,aud=main.CLIENT,iat=int(time.time()),exp=int(time.time())+300,nonce='invalid' if bad else q['nonce'][0],sub=name,preferred_username=name,task_roles=roles)
        token=jwt.encode(claims,key,algorithm='RS256',headers={'kid':'test'})
        return httpx.Response(200,json={'id_token':token},request=httpx.Request('POST',url))
    async def keys(self,url):
        return httpx.Response(200,json={'keys':[jwk]},request=httpx.Request('GET',url))
    with patch.object(httpx.AsyncClient,'post',exchange),patch.object(httpx.AsyncClient,'get',keys):
        r=c.get('/api/callback',params={'state':q['state'][0],'code':'test'},follow_redirects=False)
        assert r.status_code==expected,r.text
with TestClient(main.app) as c:
    assert c.get('/api/tasks').status_code==401
    assert c.get('/api/callback?state=bad&code=x').status_code==400
    login(c,'alice',[],403)
    login(c,'alice',['task-user'],502,True)
    login(c,'alice',['task-user'])
    print('PASS 401, state, missing role, nonce, PKCE, RS256 callback')
    assert c.post('/api/tasks',json={'title':'test'}).status_code==403
    r=c.post('/api/tasks',headers=origin,json={'title':'test'})
    assert r.status_code==201
    tid=r.json()['id']
    url='/api/tasks/'+str(tid)
    assert c.delete(url,headers=origin).status_code==403
    assert c.post('/api/logout',headers=origin).status_code==200
    assert c.get('/api/me').status_code==401
    login(c,'bob',['task-user'])
    assert tid not in [x['id'] for x in c.get('/api/tasks').json()]
    login(c,'manager',['task-admin'])
    assert tid in [x['id'] for x in c.get('/api/tasks').json()]
    assert c.delete(url,headers=origin).status_code==200
    assert c.delete(url,headers=origin).status_code==404
    print('PASS Origin, creation, 403, logout, isolation, admin list/delete, 404')
