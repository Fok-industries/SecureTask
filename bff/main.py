import os, secrets, hashlib, base64, time
from contextlib import asynccontextmanager
from urllib.parse import urlencode
import httpx, jwt, psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field

PUBLIC = 'http://localhost:8080'
ISSUER = PUBLIC + '/auth/realms/securetask'
INTERNAL = 'http://nginx/auth/realms/securetask/protocol/openid-connect'
CLIENT = 'securetask-bff'
CALLBACK = PUBLIC + '/api/callback'
SECRET = os.environ['CLIENT_SECRET']
DB = os.environ['DATABASE_URL']

def conn():
    return psycopg.connect(DB, row_factory=dict_row)

@asynccontextmanager
async def lifespan(app):
    with conn() as c:
        c.execute('CREATE TABLE IF NOT EXISTS tasks (id bigserial PRIMARY KEY, owner text NOT NULL, title text NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS sessions (sid text PRIMARY KEY, sub text NOT NULL, username text NOT NULL, admin boolean NOT NULL, expires bigint NOT NULL)')
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.environ['SESSION_SECRET'], session_cookie='oauth_state', max_age=600, same_site='lax', https_only=False)

def session(request):
    sid = request.cookies.get('sid', '')
    with conn() as c:
        user = c.execute('SELECT sub, username, admin FROM sessions WHERE sid=%s AND expires>%s', (sid, int(time.time()))).fetchone()
    if not user:
        raise HTTPException(401, 'Login required')
    return user

def csrf(request):
    if request.headers.get('origin') != PUBLIC:
        raise HTTPException(403, 'Invalid origin')

@app.get('/api/login')
def login(request: Request):
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    request.session.update(state=state, nonce=nonce, verifier=verifier)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    return RedirectResponse(ISSUER + '/protocol/openid-connect/auth?' + urlencode(dict(client_id=CLIENT, redirect_uri=CALLBACK, response_type='code', scope='openid profile', state=state, nonce=nonce, code_challenge=challenge, code_challenge_method='S256')))

@app.get('/api/callback')
async def callback(request: Request, code: str, state: str):
    saved = dict(request.session)
    request.session.clear()
    if not saved.get('state') or not secrets.compare_digest(state, saved['state']):
        raise HTTPException(400, 'Invalid state')
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=15, headers={'Host':'localhost:8080'}) as h:
            r = await h.post(INTERNAL + '/token', data=dict(grant_type='authorization_code', client_id=CLIENT, client_secret=SECRET, code=code, redirect_uri=CALLBACK, code_verifier=saved['verifier']))
            r.raise_for_status()
            tokens = r.json()
            keys = await h.get(INTERNAL + '/certs')
            keys.raise_for_status()
        token = tokens['id_token']
        header = jwt.get_unverified_header(token)
        jwk = next(k for k in keys.json()['keys'] if k['kid'] == header['kid'] and k.get('use') == 'sig')
        claims = jwt.decode(token, jwt.PyJWK.from_dict(jwk).key, algorithms=['RS256'], audience=CLIENT, issuer=ISSUER, options={'require':['exp','iat','sub','nonce']})
        if claims['nonce'] != saved['nonce'] or claims.get('azp', CLIENT) != CLIENT:
            raise ValueError('Invalid nonce or authorized party')
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, StopIteration, ValueError) as e:
        raise HTTPException(502, 'OIDC exchange or validation failed') from e
    sid = secrets.token_urlsafe(48)
    expires = min(int(claims['exp']), int(time.time()) + 300)
    roles = claims.get('task_roles', [])
    if not {'task-user', 'task-admin'}.intersection(roles):
        raise HTTPException(403, 'Application role required')
    with conn() as c:
        c.execute('DELETE FROM sessions WHERE expires<=%s OR sid=%s', (int(time.time()), request.cookies.get('sid','')))
        c.execute('INSERT INTO sessions VALUES (%s,%s,%s,%s,%s)', (sid, claims['sub'], claims.get('preferred_username', claims['sub']), 'task-admin' in roles, expires))
    response = RedirectResponse('/', status_code=303)
    response.set_cookie('sid', sid, httponly=True, samesite='lax', secure=False, max_age=max(0,expires-int(time.time())))
    return response

@app.get('/api/me')
def me(request: Request):
    return session(request)

@app.get('/api/tasks')
def tasks(request: Request):
    u = session(request)
    with conn() as c:
        return c.execute('SELECT * FROM tasks ORDER BY id' if u['admin'] else 'SELECT * FROM tasks WHERE owner=%s ORDER BY id', () if u['admin'] else (u['sub'],)).fetchall()

class Task(BaseModel):
    title: str = Field(min_length=1, max_length=200)

@app.post('/api/tasks', status_code=201)
def create(task: Task, request: Request):
    csrf(request)
    u = session(request)
    if not task.title.strip():
        raise HTTPException(422, 'Empty title')
    with conn() as c:
        return c.execute('INSERT INTO tasks(owner,title) VALUES (%s,%s) RETURNING *', (u['sub'], task.title.strip())).fetchone()

@app.delete('/api/tasks/{task_id}')
def delete(task_id: int, request: Request):
    csrf(request)
    if not session(request)['admin']:
        raise HTTPException(403, 'Admin role required')
    with conn() as c:
        if not c.execute('DELETE FROM tasks WHERE id=%s RETURNING id', (task_id,)).fetchone():
            raise HTTPException(404, 'Task not found')
    return {'ok': True}

@app.post('/api/logout')
def logout(request: Request):
    csrf(request)
    with conn() as c:
        c.execute('DELETE FROM sessions WHERE sid=%s', (request.cookies.get('sid',''),))
    from fastapi.responses import JSONResponse
    r = JSONResponse({'url': ISSUER+'/protocol/openid-connect/logout?'+urlencode({'client_id':CLIENT,'post_logout_redirect_uri':PUBLIC+'/'})})
    r.delete_cookie('sid')
    return r
