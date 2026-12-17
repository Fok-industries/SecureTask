"""Run against localhost only. Standard library, Python >=3.10."""
import json,uuid,time,sys
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.request import build_opener,HTTPCookieProcessor,ProxyHandler,Request
from urllib.parse import urlencode,urljoin,urlsplit
from urllib.error import HTTPError,URLError
root='http://localhost:8080'
discovery='/auth/realms/securetask/.well-known/openid-configuration'
def browser():
    return build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
class Form(HTMLParser):
    action=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form' and a.get('id')=='kc-form-login':
            self.action=a['action']
def api(b,path,status=200,method='GET',data=None):
    req=Request(root+'/api/'+path,data=json.dumps(data).encode() if data else None,method=method,headers={'Origin':root,'Content-Type':'application/json'})
    try:
        r=b.open(req,timeout=20)
    except HTTPError as e:
        r=e
    assert r.code==status,(path,r.code,status)
    return json.load(r)
def login(user):
    b=browser()
    page=b.open(root+'/api/login',timeout=20)
    f=Form()
    f.feed(page.read().decode())
    assert f.action,'Expected Keycloak login page'
    url=urljoin(page.url,f.action)
    assert urlsplit(url).netloc=='localhost:8080' and url.startswith(root+'/auth/')
    data=urlencode(dict(username=user,password=user.capitalize()+'-demo-123')).encode()
    b.open(url,data,timeout=30).read()
    assert api(b,'me')['username']==user
    return b
nodes=set()
for _ in range(30):
    try:
        r=browser().open(root+discovery,timeout=5)
        assert json.load(r)['issuer']==root+'/auth/realms/securetask'
        nodes.add(r.headers['X-Keycloak-Upstream'].split(',')[-1].strip())
        if len(nodes)>=(1 if '--single' in sys.argv else 2):
            break
    except (URLError,TimeoutError):
        pass
    time.sleep(2)
else:
    raise RuntimeError('Check Nginx and replica readiness')
print('OIDC upstreams:',sorted(nodes))
api(browser(),'tasks',401)
alice=login('alice')
tid=api(alice,'tasks',201,'POST',{'title':'CI '+uuid.uuid4().hex})['id']
path=f'tasks/{tid}'
api(alice,path,403,'DELETE')
assert tid not in [t['id'] for t in api(login('bob'),'tasks')]
admin=login('manager')
assert tid in [t['id'] for t in api(admin,'tasks')]
api(admin,path,200,'DELETE')
print('PASS: new logins, role checks and task isolation')
