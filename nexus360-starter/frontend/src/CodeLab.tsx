import React, {useState} from 'react';
import {ApiError, type Api} from './api';
import {jsonRequest, usePrivateClient} from './usePrivateClient';
import type {Mission} from './superAgentClient';

type Project = {original:string; code:string; cases:{input:unknown;expected:unknown}[]};
type Review = {id:string; fingerprint:string; expires:string; diff:string; project:Project};
type Outcome = {passed:boolean; actual:unknown; error:string|null};
const sample = 'function solve(n) {\n  return n * 2;\n}';
const sampleCases = '[\n  {"input": 3, "expected": 6},\n  {"input": -1, "expected": -2}\n]';

function download(filename:string, text:string) {
  const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  const link=document.createElement('a');
  link.href=url;
  link.download=filename;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

type Props = {api:Api;mission:Mission|null;disabled:boolean;propose:(message:string)=>Promise<boolean>};

export function CodeLab({api,mission,disabled,propose}:Props) {
  const [original,setOriginal]=useState(sample);
  const [code,setCode]=useState(sample);
  const [tests,setTests]=useState(sampleCases);
  const [task,setTask]=useState('');
  const [review,setReview]=useState<Review|null>(null);
  const [results,setResults]=useState<Outcome[]|null>(null);
  const [notice,setNotice]=useState('');
  const {client,busy,error}=usePrivateClient(api,()=>{
    setReview(null);setResults(null);setCode('');setOriginal('');setTests('');setTask('');setNotice('');
  });
  const proposal = mission?.agent_key==='developer' && mission.status==='succeeded'
    ? mission.output?.trim().replace(/^`{3}(?:javascript|js)?\s*|\s*`{3}$/gi,'') : null;
  const instruction='/code '+task.trim()+'\nFichier solution.js à modifier :\n'+code;
  function reset(){
    setReview(null);setResults(null);setNotice('');
  }
  async function load(file:File) {
    reset();
    if(!/^[^.][^/\\]*\.js$/i.test(file.name)||file.size>48000){
      setNotice('Choisissez un fichier .js UTF-8 de 48 000 octets maximum.');return;
    }
    await client.perform(async ()=>{
      const source=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(source.length>12000 || source.includes('\0'))throw new Error();
      return source.replace(/\r\n?/g,'\n');
    },source=>{setOriginal(source);setCode(source);setTests('[]');setNotice('Définissez les cas de test de ce fichier.');});
  }
  function preview(){
    reset();
    let cases:Project['cases'];
    try {
      cases=JSON.parse(tests);
      if(!Array.isArray(cases)||!cases.length||cases.length>8||
         cases.some(row=>!row||typeof row!=='object'||!('input' in row)||!('expected' in row)))throw new Error();
    } catch {setNotice('Indiquez de 1 à 8 cas JSON avec input et expected.');return;}
    const project={original,code,cases};
    void client.request<Omit<Review,'project'>>('/lab/preview',jsonRequest(project),data=>setReview({...data,project}));
  }
  async function decide(choice:'run'|'cancel'){
    if(!review)return;
    setNotice('');
    const {id,fingerprint,project}=review;
    await client.perform(async signal=>{
      try {
        return await api<Outcome[]>('/lab/'+id+'/'+choice,{...jsonRequest({fingerprint,project}),signal});
      } catch(err) {
        if(!signal.aborted && err instanceof ApiError && [409,503].includes(err.status)){
          setReview(null);
          setNotice('Exécution indisponible ou accord expiré. Préparez une nouvelle revue.');
        }
        throw err;
      }
    },rows=>{
      if(choice==='cancel'){reset();setNotice('Demande annulée.');}
      else setResults(rows);
    });
  }
  return <section className="workbench code-lab" aria-label="Atelier JavaScript">
    <h3>Atelier JavaScript</h3>
    <p className="sa-caption">Un fichier local, une fonction synchrone <code>solve(input)</code> et des résultats JSON. Chaque test dispose de 200 ms de calcul et de 16 Mio, hors réseau.</p>
    <label>Ouvrir une copie d’un fichier .js<input type="file" accept=".js" disabled={busy}
      onChange={event=>{const file=event.target.files?.[0];event.target.value='';if(file)void load(file);}}/></label>
    <label>Modification à proposer au Developer Agent<input value={task} maxLength={700} disabled={busy}
      placeholder="Ex. Gérer aussi les nombres négatifs" onChange={e=>setTask(e.target.value)}/></label>
    <p className="sa-caption">La demande et le code transmis à Ollama seront conservés dans votre historique privé. Retirez les secrets du code avant l’envoi.</p>
    {instruction.length>6000 && <p>Raccourcissez la demande ou le code pour passer sous 6 000 caractères.</p>}
    <div className="sa-controls">
      <button className="secondary" disabled={busy||disabled||!task.trim()||instruction.length>6000}
        onClick={async()=>{if(await propose(instruction))setNotice('Mission envoyée. Suivez sa progression au-dessus de l’atelier.');}}>Proposer une modification</button>
      {proposal && <button className="secondary" disabled={busy||proposal.length>12000}
        onClick={()=>{reset();setCode(proposal);}}>Charger la réponse Developer sélectionnée</button>}
    </div>
    <label>solution.js · copie modifiable<textarea spellCheck={false} rows={8} value={code} maxLength={12000} disabled={busy}
      onChange={e=>{reset();setCode(e.target.value);}}/></label>
    <label>Tests JSON · entrée et résultat attendu<textarea spellCheck={false} rows={5} value={tests} maxLength={16000}
      disabled={busy} onChange={e=>{reset();setTests(e.target.value);}}/></label>
    <div className="sa-controls">
      <button disabled={busy||!code.trim()} onClick={preview}>Examiner avant exécution</button>
      <button className="secondary" disabled={busy} onClick={()=>{reset();setCode(original);}}>Restaurer la copie initiale</button>
    </div>
    {notice&&<p role="status">{notice}</p>}
    {error&&!notice&&<p className="error" role="alert">{error}</p>}
    {review&&<div>
      <h4>Modifications de solution.js</h4>
      <pre className="private-text">{review.diff||'Le code correspond au fichier initial.'}</pre>
      {!results && <>
        <p>Exécuter le code affiché avec les {review.project.cases.length} cas ci-dessous. Accord valable jusqu’à {new Date(review.expires).toLocaleTimeString()}.</p>
        <pre className="private-text">{JSON.stringify(review.project.cases,null,2)}</pre>
        <div className="sa-controls">
          <button disabled={busy} onClick={()=>void decide('run')}>Autoriser et tester dans la sandbox</button>
          <button className="secondary" disabled={busy} onClick={()=>void decide('cancel')}>Annuler</button>
        </div>
      </>}
      {results&&<>
        <h4 role="status">{results.filter(row=>row.passed).length} / {results.length} tests réussis</h4>
        <ol>{results.map((row,i)=><li key={i}>
          <strong>{row.passed?'Réussi':row.error==='timeout'?'Temps dépassé':row.error||'Écart détecté'}</strong>
          <pre className="private-text">{JSON.stringify({attendu:review.project.cases[i].expected,obtenu:row.actual},null,2)}</pre>
        </li>)}</ol>
        <div className="sa-controls">
          <button onClick={()=>download('solution.js',review.project.code)}>Télécharger la copie .js</button>
          <button className="secondary" onClick={()=>download('resultats.json',JSON.stringify({cases:review.project.cases,results},null,2))}>Exporter les résultats</button>
          {review.diff&&<button className="secondary" onClick={()=>download('solution.diff',review.diff+'\n')}>Exporter le diff</button>}
        </div>
      </>}
    </div>}
  </section>;
}
