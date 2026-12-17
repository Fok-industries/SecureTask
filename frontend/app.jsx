import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
async function api(path, options={}) {const r=await fetch('/api/'+path,options); if(!r.ok) throw Object.assign(new Error('HTTP '+r.status),{status:r.status}); return r.json();}
function App(){const [user,U]=useState(null),[tasks,T]=useState([]),[title,S]=useState(''),[error,E]=useState(''),[loading,L]=useState(true);
const load=async()=>T(await api('tasks'));
const fail=e=>{if(e.status===401){U(null);T([]);} E(e.message);};
useEffect(()=>{api('me').then(u=>{U(u);return load();}).catch(e=>{if(e.status!==401)fail(e);}).finally(()=>L(false));},[]);
async function create(e){e.preventDefault();try{await api('tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title})});S('');E('');await load();}catch(e){fail(e);}}
async function remove(id){try{await api('tasks/'+id,{method:'DELETE'});await load();}catch(e){fail(e);}}
async function logout(){try{const r=await api('logout',{method:'POST'});location.assign(r.url);}catch(e){fail(e);}}
return <main><small>KEYCLOAK / OIDC / BFF</small><h1>SecureTask</h1>{error&&<p role="alert">{error}</p>}{loading?<p>Загрузка…</p>:!user?<><p>Войдите через единый сервер авторизации.</p><a href="/api/login">Войти через Keycloak</a></>:<><p>Пользователь: <b>{user.username}</b> · {user.admin?'Администратор':'Пользователь'}</p><button onClick={logout}>Выйти</button><h2>{user.admin?'Все задачи':'Мои задачи'}</h2><form onSubmit={create}><input value={title} onChange={e=>S(e.target.value)} required maxLength={200} placeholder="Новая задача"/> <button>Добавить</button></form><ul>{tasks.map(t=><li key={t.id}>{t.title} {user.admin&&<button onClick={()=>remove(t.id)}>Удалить</button>}</li>)}</ul></>}</main>}
createRoot(document.getElementById('root')).render(<App/>);
