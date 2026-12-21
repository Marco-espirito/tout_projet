import React, {useEffect,useState} from 'react';
import {AuditLog} from './AuditLog';
type Role='owner'|'admin'|'member'|'viewer';
type Org={id:string;name:string;role:Role};
type Member={user_id:string;email:string;role:Role};
type Workspace={id:string;name:string};
type Api=<T>(path:string,init?:RequestInit,retry?:boolean)=>Promise<T>;
const json=(method:string,body:unknown):RequestInit=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
export function Organizations({api}:{api:Api}){
  const [orgs,setOrgs]=useState<Org[]>([]),[selected,setSelected]=useState(''),[name,setName]=useState(''),[workspace,setWorkspace]=useState('');
  const [spaces,setSpaces]=useState<Workspace[]>([]),[members,setMembers]=useState<Member[]>([]),[email,setEmail]=useState(''),[role,setRole]=useState<Exclude<Role,'owner'>>('member');
  const [token,setToken]=useState(''),[issued,setIssued]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const org=orgs.find(o=>o.id===selected),manage=org?.role==='owner'||org?.role==='admin',base='/organizations',path=base+'/'+selected;
  async function reload(){const list=await api<Org[]>(base);setOrgs(list);if(!list.some(o=>o.id===selected))setSelected('');return list;}
  async function details(o:Org){setSpaces(await api<Workspace[]>(base+'/'+o.id+'/workspaces'));setMembers(o.role==='owner'||o.role==='admin'?await api<Member[]>(base+'/'+o.id+'/members'):[]);}
  async function run(f:()=>Promise<void>){setBusy(true);setError('');try{await f();}catch(e){setError(e instanceof Error?e.message:'Erreur');}finally{setBusy(false);}}
  useEffect(()=>{void run(async()=>{await reload();});},[]);
  useEffect(()=>{setSpaces([]);setMembers([]);setIssued('');setRole('member');setEmail('');setWorkspace('');if(org)void run(()=>details(org));},[selected,org?.role]);
  return <section className="panel"><h2>Organisations</h2><p>Créez ou rejoignez un espace d’entreprise.</p>
    <form onSubmit={e=>{e.preventDefault();void run(async()=>{const o=await api<Org>(base,json('POST',{name}));setOrgs(old=>[...old,o]);setSelected(o.id);setName('');});}}><label htmlFor="org-name">Nom de l’organisation</label><div className="formrow"><input id="org-name" value={name} onChange={e=>setName(e.target.value)} minLength={2} maxLength={100} required/><button disabled={busy}>Créer</button></div></form>
    <form onSubmit={e=>{e.preventDefault();void run(async()=>{const r=await api<{organization_id:string}>(base+'/accept-invitation',json('POST',{token:token.trim()}));setToken('');await reload();setSelected(r.organization_id);});}}><label htmlFor="invite-token">Code d’invitation reçu</label><div className="formrow"><input id="invite-token" type="password" value={token} onChange={e=>setToken(e.target.value)} required autoComplete="off"/><button disabled={busy}>Rejoindre</button></div></form>
    <label htmlFor="org-select">Organisation active</label><select id="org-select" value={selected} disabled={busy} onChange={e=>setSelected(e.target.value)}><option value="">Sélectionner…</option>{orgs.map(o=><option key={o.id} value={o.id}>{o.name} — {o.role}</option>)}</select>
    <button className="secondary" disabled={busy} onClick={()=>void run(async()=>{const list=await reload();const o=list.find(x=>x.id===selected);if(o)await details(o);else{setSpaces([]);setMembers([]);}})}>Actualiser</button>
    {org&&<><h3>Espaces partagés — {org.name}</h3>{org.role!=='viewer'&&<form onSubmit={e=>{e.preventDefault();void run(async()=>{await api(path+'/workspaces',json('POST',{name:workspace}));setWorkspace('');await details(org);});}}><label htmlFor="shared-name">Nom de l’espace partagé</label><div className="formrow"><input id="shared-name" value={workspace} onChange={e=>setWorkspace(e.target.value)} minLength={2} maxLength={100} required/><button disabled={busy}>Ajouter</button></div></form>}
    {spaces.length?<ul>{spaces.map(w=><li key={w.id}>{w.name}</li>)}</ul>:<p>Aucun espace partagé.</p>}
    {manage&&<><h3>Inviter un membre</h3><form onSubmit={e=>{e.preventDefault();setIssued('');void run(async()=>{const r=await api<{token:string}>(path+'/invitations',json('POST',{email,role}));setIssued(r.token);setEmail('');});}}><label htmlFor="invite-email">Adresse e-mail</label><input id="invite-email" type="email" value={email} onChange={e=>setEmail(e.target.value)} required/><label htmlFor="invite-role">Rôle</label><select id="invite-role" value={role} onChange={e=>setRole(e.target.value as Exclude<Role,'owner'>)}>{org.role==='owner'&&<option value="admin">Admin</option>}<option value="member">Member</option><option value="viewer">Viewer</option></select><button disabled={busy}>Générer un code</button></form>
    {issued&&<div><p>Code confidentiel à transmettre au destinataire uniquement. Valable 24 h, usage unique.</p><input aria-label="Code généré" readOnly value={issued} onFocus={e=>e.target.select()}/><button className="secondary" onClick={()=>setIssued('')}>Masquer</button></div>}
    <h3>Membres</h3><ul>{members.map(m=><li key={m.user_id}>{m.email} — {m.role}{org.role==='owner'&&m.role!=='owner'&&<div className="formrow"><select aria-label={'Rôle de '+m.email} value={m.role} disabled={busy} onChange={e=>{const r=e.target.value;void run(async()=>{await api(path+'/members/'+m.user_id,json('PATCH',{role:r}));await details(org);});}}><option value="admin">Admin</option><option value="member">Member</option><option value="viewer">Viewer</option></select><button disabled={busy} onClick={()=>{if(window.confirm('Retirer ce membre ?'))void run(async()=>{await api(path+'/members/'+m.user_id,{method:'DELETE'});await details(org);});}}>Retirer</button></div>}</li>)}</ul></>}
    {manage&&<AuditLog key={org.id + ':' + org.role} api={api} endpoint={path+'/audit-events'} title="Journal de l’organisation" organization/>}
    </>}{error&&<p role="alert" className="error">{error}</p>}</section>;
}
