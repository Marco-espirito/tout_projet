import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import {Organizations} from './Organizations';
import {AgentWorkspace} from './AgentWorkspace';
import {MemoryPanel} from './MemoryPanel';
import {ResourceMonitor} from './ResourceMonitor';
import {AuditLog} from './AuditLog';
import {api, ApiError, loadSessionProfile, onSessionExpired} from './api';

type Workspace = {id: string; name: string; created_at: string};
type User = {id:string; email:string};
type StartupIssue = 'renewing' | 'unavailable';
const modules = [['AI','Agents intelligents'],['DATA','Pipelines & analytics'],['SEC','Sécurité'],['BUSINESS','Gestion d’entreprise'],['AFRICA','Services spécialisés'],['ONE','Super application']];
function StartupStatus({issue,onRetry,onReconnect}:{issue:StartupIssue;onRetry:()=>void;onReconnect:()=>void}){
  return <section className="panel auth">
    <h2>{issue==='renewing'?'Renouvellement de la session':'Vérification de la session'}</h2>
    <p role="status">{issue==='renewing'
      ?'Un autre onglet renouvelle votre session. Réessayez dans un instant.'
      :'Votre session ne peut pas être vérifiée pour le moment. Réessayez lorsque le service est disponible.'}</p>
    <button onClick={onRetry}>Réessayer</button>
    {issue==='renewing'&&<button className="secondary" onClick={onReconnect}>Se reconnecter</button>}
  </section>;
}
function App(){
  const hadSession=useRef(false);
  const [user,setUser]=useState<User|null>(null),[loading,setLoading]=useState(true);
  const [startupIssue,setStartupIssue]=useState<StartupIssue|null>(null);
  const [mode,setMode]=useState<'login'|'register'>('login');
  const [email,setEmail]=useState(''),[password,setPassword]=useState('');
  const [workspaces,setWorkspaces]=useState<Workspace[]>([]),[name,setName]=useState('');
  const [health,setHealth]=useState('Vérification…'),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>onSessionExpired(()=>{
    setUser(null);setWorkspaces([]);setPassword('');setStartupIssue(null);
    if(hadSession.current)setError('Session expirée. Reconnectez-vous.');
    hadSession.current=false;
  }),[]);
  function fail(e:unknown){if(e instanceof ApiError&&e.status===401){setUser(null);setWorkspaces([]);setError('Session expirée. Reconnectez-vous.');}else setError(e instanceof Error?e.message:'Erreur inconnue');}
  async function refresh(){setError('');setBusy(true);try{await api('/health/ready',{},false);setHealth('API et base connectées');setWorkspaces(await api<Workspace[]>('/workspaces'));}catch(e){fail(e);}finally{setBusy(false);}}
  async function bootstrap(probeOnly=false){
    setLoading(true);setError('');
    try{
      await api('/health/ready',{},false);setHealth('API et base connectées');
      const u=await loadSessionProfile<User>(probeOnly);
      const spaces=await api<Workspace[]>('/workspaces');
      hadSession.current=true;setUser(u);setWorkspaces(spaces);setStartupIssue(null);
    }catch(e){
      if(e instanceof ApiError&&e.status===409)setStartupIssue('renewing');
      else if(e instanceof ApiError&&e.status===401){
        hadSession.current=false;setUser(null);setWorkspaces([]);setStartupIssue(null);
      }else{
        setStartupIssue('unavailable');setError(e instanceof ApiError&&e.status===429?e.message:'Service indisponible.');
      }
    }finally{setLoading(false);}
  }
  useEffect(()=>{void bootstrap();},[]);
  async function authenticate(e:React.FormEvent){e.preventDefault();setBusy(true);setError('');try{const init={method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})};if(mode==='register')await api('/auth/register',init,false);const u=await api<User>('/auth/login',init,false);hadSession.current=true;setUser(u);setPassword('');setWorkspaces(await api<Workspace[]>('/workspaces'));}catch(e){setError(e instanceof ApiError&&e.status===429?e.message:e instanceof ApiError&&e.status===401?'Identifiants incorrects.':e instanceof ApiError&&e.status===409&&mode==='register'?'Création impossible. Si vous avez déjà un compte avec cette adresse, utilisez « Déjà un compte ? Se connecter » ci-dessous.':e instanceof ApiError&&e.status===422?'Vérifiez votre adresse e-mail et utilisez un mot de passe de 12 à 128 caractères.': 'Impossible de continuer. Vérifiez les informations et la connexion.');}finally{setBusy(false);}}
  async function logout(){setBusy(true);setError('');try{await api('/auth/logout',{method:'POST'},false);hadSession.current=false;setUser(null);setWorkspaces([]);setMode('login');}catch(e){setError(e instanceof ApiError&&e.status===429?e.message:'Déconnexion impossible. Réessayez.');}finally{setBusy(false);}}
  async function create(e:React.FormEvent){e.preventDefault();setBusy(true);setError('');try{const w=await api<Workspace>('/workspaces',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});setWorkspaces(old=>[w,...old]);setName('');}catch(e){fail(e);}finally{setBusy(false);}}
  return <main><header><div className="brand"><span className="logo">N</span> NEXUS <span>360</span></div><small>NEXUS / Super Agent - collaboration locale</small></header><section className="hero"><p className="eyebrow">CENTRE DE COMMANDE</p><h1>Construisons l’avenir.</h1><p>Le socle commun de votre écosystème numérique.</p><div className="health" role="status">{health}</div></section>{loading?<p>Chargement…</p>:startupIssue?<StartupStatus issue={startupIssue} onRetry={()=>void bootstrap(startupIssue === "renewing")} onReconnect={()=>{setStartupIssue(null);setMode("login");setError("");}}/>:!user?<section className="panel auth"><h2>{mode==='login'?'Connexion':'Créer un compte'}</h2><form onSubmit={authenticate} aria-describedby={error?"auth-error":undefined}><label htmlFor="email">Adresse e-mail</label><input id="email" type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} required maxLength={254}/><label htmlFor="password">Mot de passe (12 caractères minimum)</label><input id="password" type="password" autoComplete={mode==='login'?'current-password':'new-password'} minLength={12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)} required/><button disabled={busy}>{busy?'Patientez…':mode==='login'?'Se connecter':'Créer mon compte'}</button></form>{error&&<p id="auth-error" role="alert" className="error">{error}</p>}<button className="secondary" disabled={busy} onClick={()=>{setMode(mode==='login'?'register':'login');setError('');setPassword('');}}>{mode==='login'?'Créer un compte':'Déjà un compte ? Se connecter'}</button></section>:<><section className="panel"><div className="formrow account"><div><small>COMPTE CONNECTÉ</small><p>{user.email}</p></div><button disabled={busy} onClick={()=>void logout()}>Déconnexion</button></div></section><AgentWorkspace key={"agents-"+user.id} api={api}/><MemoryPanel key={"memory-"+user.id} api={api}/><ResourceMonitor key={"monitor-"+user.id} api={api}/><section className="panel"><h2>Espaces de travail privés</h2><p>Seul votre compte peut accéder à ces espaces.</p><form onSubmit={create}><label htmlFor="name">Nom de l’espace</label><div className="formrow"><input id="name" value={name} onChange={e=>setName(e.target.value)} placeholder="Ex. NEXUS AI" maxLength={100} required/><button disabled={busy||name.trim().length<2}>Créer</button></div></form><button className="secondary" disabled={busy} onClick={()=>void refresh()}>Actualiser</button>{workspaces.length===0?<p>Aucun espace pour le moment.</p>:<ul>{workspaces.map(w=><li key={w.id}>{w.name}<small>{w.id}</small></li>)}</ul>}</section><Organizations key={"organizations-"+user.id} api={api}/><section className="panel"><AuditLog key={user.id} api={api} endpoint="/auth/audit-events" title="Journal de mon compte"/></section><h2>Écosystème</h2><div className="grid">{modules.map(([key,desc])=><article key={key}><small>À venir</small><h3>NEXUS {key}</h3><p>{desc}</p></article>)}</div></>}{error&&(user||startupIssue)&&<p role="alert" className="error">{error}</p>}<footer>Prototype local • Ne pas exposer publiquement.</footer></main>
}
createRoot(document.getElementById('root')!).render(<App/>);
