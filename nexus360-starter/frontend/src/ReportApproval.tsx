import {ArchiveApproval} from './ArchiveApproval';
import React,{useEffect,useState} from 'react';
import {apiResponse,type Api} from './api';
import {jsonRequest,usePrivateClient} from './usePrivateClient';

export type ReportAction={id:string;status:'pending'|'executed'|'rejected';fingerprint:string;preview:string;
  filename:string;artifact_id:string|null;expires_at:string};

export function ReportApproval({api,actionId,onChanged,onUnavailable}:{api:Api;actionId:string;
  onChanged?:()=>void;onUnavailable?:()=>void}) {
  const [action,setAction]=useState<ReportAction|null>(null),[message,setMessage]=useState(''),[now,setNow]=useState(Date.now);
  const {client,busy,error}=usePrivateClient(api,()=>{setAction(null);setMessage('');onUnavailable?.();});
  useEffect(()=>{void client.request<ReportAction>('/tools/actions/'+encodeURIComponent(actionId),{},setAction);},[client,actionId]);
  const expiry=action?Date.parse(action.expires_at):NaN;
  const expired=!Number.isFinite(expiry)||expiry<=now;
  useEffect(()=>{
    setNow(Date.now());
    if(action?.status!=='pending'||!Number.isFinite(expiry)||expiry<=Date.now())return;
    const timer=setTimeout(()=>setNow(Date.now()),expiry-Date.now()+25);return()=>clearTimeout(timer);
  },[action?.id,action?.status,expiry]);
  function decide(choice:'approve'|'reject'|'cancel'){if(action)void client.request<ReportAction>(`/tools/actions/${encodeURIComponent(action.id)}/${choice}`,
    jsonRequest({fingerprint:action.fingerprint}),value=>{setAction(value);onChanged?.();});}
  function download(){if(!action?.artifact_id)return;
    const current=action;
    void client.perform(async signal=>{
      const response=await apiResponse(`/tools/artifacts/${encodeURIComponent(current.artifact_id!)}/download`,{signal});
      const bytes=await response.arrayBuffer();if(bytes.byteLength>160000)throw new Error('Artifact too large');
      return new Blob([bytes],{type:'text/plain;charset=utf-8'});
    },blob=>{const url=URL.createObjectURL(blob);const link=document.createElement('a');
      link.href=url;link.download=current.filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      setMessage('Téléchargement demandé au navigateur.');});
  }
  return <section className="workbench" aria-label="Examen du rapport">
    <button className="secondary" disabled={busy} onClick={()=>void client.request<ReportAction>('/tools/actions/'+encodeURIComponent(actionId),{},setAction)}>Actualiser ce rapport</button>
    {busy&&!action&&<p role="status">Chargement du contenu à relire…</p>}
    {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
    {action&&<><p>Rapport privé · {action.filename} · {action.status==='executed'?'Créé':action.status==='rejected'?'Refusé':expired?'Délai expiré':'En attente de votre validation'}</p>
      <details open={action.status==='pending'}><summary>Contenu exact du rapport</summary><pre className="private-text">{action.preview}</pre></details>
      {action.status==='pending'&&<><p className="sa-caption">Relisez ce contenu avant de confirmer. Cet accord expire après dix minutes ; aucun envoi externe n’est effectué.</p>
        {expired&&<p role="status">Préparez un nouvel accord depuis la mission d’origine.</p>}
        <div className="sa-controls"><button disabled={busy||expired} onClick={()=>decide('approve')}>Valider et créer ce rapport</button>
          <button className="secondary" disabled={busy||expired} onClick={()=>decide('reject')}>Refuser ce rapport</button>
          <button className="secondary" disabled={busy||expired} onClick={()=>decide('cancel')}>Annuler la demande</button></div></>}
      {action.status==='executed'&&<ArchiveApproval api={api} actionId={action.id}/>}
      {action.status==='executed'&&<button disabled={busy} onClick={download}>Télécharger le rapport Markdown</button>}
    </>}
  </section>;
}
