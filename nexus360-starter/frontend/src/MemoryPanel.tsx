import {Research,Reference,type Provenance} from './Research';
import React,{useEffect,useState} from 'react';
import type {Api} from './api';
import {jsonRequest,usePrivateClient} from './usePrivateClient';
import {readTextDocument} from './textDocument';
import {passageLabel,type PassageLocation} from './sourcePassage';

type Summary=PassageLocation & {id:string;title:string;excerpt:string;confirmed:boolean;archived:boolean;content_hash:string};
export type Note={provenance?:Provenance|null;id:string;title:string;content:string;content_hash:string;confirmed_hash:string|null;archived:boolean;origin:string;source_filename:string|null;source_text_hash:string|null};

function Editor({api,note,onChange}:{api:Api;note:Note;onChange:(note:Note)=>void}) {
  const [title,setTitle]=useState(note.title),[content,setContent]=useState(note.content),[current,setCurrent]=useState<Note|null>(note);
  const {client,busy,error}=usePrivateClient(api,()=>setCurrent(null));
  if(!current)return <p>Cette note n’est plus disponible.</p>;
  const row=current;const changed=title!==row.title||content!==row.content;
  const update=(value:Note)=>{setCurrent(value);setTitle(value.title);setContent(value.content);onChange(value);};
  return <div className="workbench"><h3>{row.title}</h3>
    <p>{row.archived?'Archivée':row.confirmed_hash===row.content_hash?'Contenu confirmé par vous':'Brouillon à relire'} · {row.origin==='mission'?'Extrait de réponse IA, non vérifié':row.origin==='document'?'Document texte importé':'Note personnelle'}</p>
    <Reference data={row.provenance} hash={row.content_hash}/>
    {row.source_filename&&<details><summary>Provenance du texte importé</summary><p>{row.source_filename}</p><p className="sa-caption">Empreinte du texte normalisé à l’import : {row.source_text_hash}. Les modifications de cette note conservent cette provenance.</p></details>}
    <label>Titre<input value={title} maxLength={120} disabled={busy} onChange={event=>setTitle(event.target.value)}/></label>
    <label>Contenu<textarea rows={6} value={content} maxLength={12000} disabled={busy} onChange={event=>setContent(event.target.value)}/></label>
    <p className="sa-caption">Confirmer signifie que vous avez relu cette version. Cela ne prouve pas l’exactitude des affirmations. Toute modification retire la confirmation.</p>
    <div className="sa-controls"><button disabled={busy||!changed||!title.trim()||!content.trim()} onClick={()=>void client.request<Note>(`/memory/notes/${row.id}`,
      jsonRequest({title,content,expected_hash:row.content_hash},'PATCH'),update)}>Enregistrer les modifications</button>
      <button className="secondary" disabled={busy||changed||row.archived||row.confirmed_hash===row.content_hash} onClick={()=>void client.request<Note>(`/memory/notes/${row.id}/confirm`,jsonRequest({expected_hash:row.content_hash}),update)}>Confirmer cette version</button>
      <button className="secondary" disabled={busy||changed} onClick={()=>void client.request<Note>(`/memory/notes/${row.id}/archive`,jsonRequest({expected_hash:row.content_hash,archived:!row.archived}),update)}>{row.archived?'Restaurer la note':'Archiver la note'}</button>
    </div>{error&&<p role="alert" className="error">{error}</p>}
  </div>;
}

export function MemoryPanel({api}:{api:Api}) {
  const [items,setItems]=useState<Summary[]>([]),[selected,setSelected]=useState<Note|null>(null);
  const [query,setQuery]=useState(''),[archived,setArchived]=useState(false),[title,setTitle]=useState(''),[content,setContent]=useState('');
  const [file,setFile]=useState<File|null>(null),[fileError,setFileError]=useState('');
  const [fileKey,setFileKey]=useState(0);
  const {client,busy,error}=usePrivateClient(api,()=>{setItems([]);setSelected(null);setFile(null);setFileError('');setFileKey(key=>key+1);});
  function load(){void client.request<{items:Summary[]}>(`/memory/notes?q=${encodeURIComponent(query)}&archived=${archived}`,{},result=>{setItems(result.items);setSelected(null);});}
  useEffect(()=>{void client.request<{items:Summary[]}>('/memory/notes',{},value=>setItems(value.items));},[client]);
  function update(note:Note){setSelected(note);setItems(rows=>rows.map(row=>row.id===note.id?{
    ...row,title:note.title,confirmed:note.confirmed_hash===note.content_hash,archived:note.archived,content_hash:note.content_hash,
    ...(row.content_hash!==note.content_hash?{excerpt:note.content.slice(0,350),excerpt_start:undefined,excerpt_end:undefined,
      excerpt_total_chars:undefined,excerpt_version:undefined}:{})}:row));}
  async function create(event:React.FormEvent){event.preventDefault();await client.request<Note>('/memory/notes',jsonRequest({title,content}),note=>{
    setTitle('');setContent('');setSelected(note);setItems(rows=>[{id:note.id,title:note.title,excerpt:note.content.slice(0,500),confirmed:false,archived:false,content_hash:note.content_hash},...rows].slice(0,20));
  });}
  async function importDocument(event:React.FormEvent){event.preventDefault();if(!file)return;setFileError('');
    await client.perform(async signal=>{
      let payload;try{payload=await readTextDocument(file,signal);}catch(error){
        if(!signal.aborted)setFileError(error instanceof Error?error.message:'Lecture impossible.');throw error;}
      return api<Note>('/memory/notes/from-document',{...jsonRequest(payload),signal});
    },note=>{setSelected(note);setFile(null);setFileKey(key=>key+1);setItems(rows=>[{id:note.id,title:note.title,excerpt:note.content.slice(0,500),confirmed:false,archived:false,content_hash:note.content_hash},...rows].slice(0,20));});
  }
  return <section className="panel"><h2>Mémoire privée</h2><p>Notes personnelles et extraits de missions. Seules les versions confirmées et non archivées peuvent fournir du contexte.</p>
    <Research api={api} onImport={rows=>{
      setArchived(false);
      setQuery('');
      setSelected(rows[0]);
      setItems(rows.map(note=>({id:note.id,title:note.title,excerpt:note.content.slice(0,350),
        confirmed:false,archived:false,content_hash:note.content_hash})));
    }}/>
    <form onSubmit={create}><label>Titre de la nouvelle note<input value={title} maxLength={120} required onChange={event=>setTitle(event.target.value)}/></label>
      <label>Contenu de la nouvelle note<textarea rows={4} value={content} maxLength={12000} required onChange={event=>setContent(event.target.value)}/></label>
      <button disabled={busy||!title.trim()||!content.trim()}>Enregistrer un brouillon</button></form>
    <form className="workbench" onSubmit={event=>void importDocument(event)}><h3>Importer un document texte</h3>
      <p className="sa-caption">Fichier .txt ou .md UTF-8 · 48 000 octets et 12 000 caractères maximum. Le texte entre en brouillon ; relisez-le avant de le confirmer. Aucun PDF ni document bureautique à ce stade.</p>
      <label>Document à importer<input key={fileKey} type="file" accept=".txt,.md,text/plain,text/markdown" disabled={busy} onChange={event=>{setFile(event.target.files?.[0]??null);setFileError('');}}/></label>
      {file&&<p>{file.name} · {file.size} octets</p>}<button disabled={busy||!file}>Importer en brouillon</button>
      {fileError&&<p role="alert" className="error">{fileError}</p>}</form>
    <form className="workbench" onSubmit={event=>{event.preventDefault();load();}}><label>Rechercher par mots-clés<input value={query} maxLength={80} onChange={event=>setQuery(event.target.value)}/></label>
      <label className="inline-choice"><input type="checkbox" checked={archived} onChange={event=>setArchived(event.target.checked)}/> Afficher les notes archivées</label>
      <button className="secondary" disabled={busy}>Actualiser la mémoire</button></form>
    <p className="sa-caption">Après une modification de note, actualisez la recherche pour recalculer ses passages.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    <ul>{items.map(row=><li key={row.id}><button className="secondary" disabled={busy} onClick={()=>void client.request<Note>(`/memory/notes/${row.id}`,{},setSelected)}>{row.title} · {row.archived?'Archivée':row.confirmed?'Confirmée':'Brouillon'}</button>{row.excerpt_version&&<p className="sa-caption">{passageLabel(row)}</p>}<p className="sa-caption">{row.excerpt}</p></li>)}</ul>
    {!items.length&&<p>Aucune note dans cette sélection.</p>}
    {selected&&<Editor key={selected.id} api={api} note={selected} onChange={update}/>}
  </section>;
}
