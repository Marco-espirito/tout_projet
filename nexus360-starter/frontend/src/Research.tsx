import React, {useState} from 'react';
import {type Api, ApiError} from './api';
import {jsonRequest, usePrivateClient} from './usePrivateClient';
import type {Note} from './MemoryPanel';

import type {Provenance} from './citations';
export type {Provenance} from './citations';
type Hit = ({language:string; page:number}|{signature:string; expires:number}) & { title:string; excerpt:string; consulted:string; url:string};

export function Reference({data,hash}:{data?:Provenance|null;hash:string}) {
  if (!data) return null;
  return <div className="sa-caption">
    {data.url && <a href={data.url} target="_blank" rel="noreferrer">Ouvrir la source · {data.url}</a>}
    <p>{data.format.toUpperCase()} · {new Date(data.consulted).toLocaleString()} · Fragment {data.part}/{data.parts}
      {data.ocr && ' · OCR à vérifier'}{data.original !== hash && ' · Note modifiée après import'}</p>
  </div>;
}

export function Research({api, onImport}:{api:Api;onImport:(rows:Note[])=>void}) {
  const [web,setWeb] = useState(false);
  const [query,setQuery] = useState('');
  const [language,setLanguage] = useState('fr');
  const [hits,setHits] = useState<Hit[]|null>(null);
  const [message,setMessage] = useState('');
  const [file,setFile] = useState<File|null>(null);
  const {client,busy,error} = usePrivateClient(api,()=>{setHits(null);setMessage('');setFile(null);});
  function search(event:React.FormEvent) {
    event.preventDefault();
    setHits(null);
    setMessage('');
    void client.request<Hit[]>(web?'/research/web':'/research/search',jsonRequest({language,query:query.trim()}),setHits);
  }
  function importSource(path:string, init:RequestInit) {
    setMessage('');
    void client.perform(async signal=>{
      try { return await api<Note[]>('/research/'+path,{...init,signal}); }
      catch (err) {
        if (!signal.aborted && err instanceof ApiError && [413,422,502].includes(err.status))
          setMessage('Extraction impossible ou source trop longue. Vérifiez le format ou essayez un extrait plus court.');
        throw err;
      }
    },rows=>{
      onImport(rows);
      setMessage(rows.length+' fragment(s) en brouillon. Relisez et confirmez chaque fragment utile dans la mémoire.');
    });
  }
  return <section className="workbench" aria-label="Recherche et documents">
    <h3>Recherche Internet</h3>
    <form onSubmit={search}>
      <label>Source de recherche<select disabled={busy} value={web?'web':'wiki'} onChange={event=>{
        setWeb(event.target.value==='web');setHits(null);setMessage('');
      }}>
        <option value="wiki">Wikipédia</option>
        <option value="web">Web multisite · Bing</option>
      </select></label>
      <label>Langue<select disabled={busy} value={language} onChange={event=>{setLanguage(event.target.value);setHits(null);}}>
        <option value="fr">Français</option><option value="en">Anglais</option>
      </select></label>
      <label>Requête envoyée à {web?'Bing':'Wikipédia'}<input required minLength={2} maxLength={120} value={query} disabled={busy}
        onChange={event=>{setQuery(event.target.value);setHits(null);}}/></label>
      <button disabled={busy||query.trim().length<2}>{web?'Rechercher sur le Web':'Rechercher sur Wikipédia'}</button>
    </form>
    {web && !!hits?.length && <p className="sa-caption">Importer contacte le site indiqué. Les liens d’import sont valables dix minutes. Les pages avec redirection ou nécessitant JavaScript peuvent être indisponibles.</p>}
    {hits?.length===0 && <p>Aucune page trouvée.</p>}
    {hits?.map(hit=><article key={hit.url}>
      <h4><a href={hit.url} target="_blank" rel="noreferrer">{hit.title}</a></h4>
      <small>{new URL(hit.url).hostname} · {new Date(hit.consulted).toLocaleString()}</small>
      {'signature' in hit && <p className="sa-caption" style={{overflowWrap:'anywhere'}}>{hit.url}</p>}
      <p>{hit.excerpt}</p>
      <button className="secondary" disabled={busy} onClick={()=>'signature' in hit
        ? importSource('page',jsonRequest({url:hit.url,signature:hit.signature,expires:hit.expires}))
        : importSource('article',jsonRequest({language:hit.language,page:hit.page}))}>Importer le texte de la page</button>
    </article>)}
    <h3>Analyser un document local</h3>
    <p className="sa-caption">PDF jusqu’à 40 pages, DOCX, ODT, XLSX, PPTX, CSV, TXT, MD, PNG et JPEG. OCR français et anglais sur les images et les pages PDF sans texte. Limites de 8 Mio et 120 000 caractères extraits.</p>
    <label>Fichier à extraire<input type="file" accept=".pdf,.docx,.odt,.xlsx,.pptx,.csv,.txt,.md,.png,.jpg,.jpeg"
      disabled={busy} onChange={event=>{setFile(event.target.files?.[0]??null);setMessage('');}}/></label>
    {file && file.size>8388608 && <p role="alert">Le fichier dépasse 8 Mio.</p>}
    <button disabled={busy||!file?.size||file.size>8388608} onClick={()=>file&&importSource('document',
      {method:'POST',headers:{'X-Document-Name':encodeURIComponent(file.name)},body:file})}>Extraire en brouillons</button>
    {busy&&<p role="status">Lecture en cours…</p>}
    {message&&<p role="status">{message}</p>}
    {error&&!message&&<p role="alert">{error}</p>}
  </section>;
}
