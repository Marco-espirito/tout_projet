import React,{useState} from 'react';
import type {Api} from './api';
import {jsonRequest,usePrivateClient} from './usePrivateClient';
import {ReportApproval,type ReportAction} from './ReportApproval';

export function MissionReport({api,missionId}:{api:Api;missionId:string}) {
  const [review,setReview]=useState<{id:string;version:number}|null>(null),[message,setMessage]=useState('');
  const {client,busy,error}=usePrivateClient(api,()=>{setReview(null);setMessage('');});
  function prepare(){void client.request<ReportAction>('/tools/actions',jsonRequest({tool_key:'mission.report',mission_id:missionId}),
    action=>setReview(old=>({id:action.id,version:(old?.version??0)+1})));}
  return <section className="workbench"><h4>Rapport et mémoire</h4>
    <p className="sa-caption">Ces actions sont déclenchées par vous. Les agents n’utilisent aucun outil.</p>
    <div className="sa-controls"><button className="secondary" disabled={busy} onClick={prepare}>Préparer un rapport</button>
      <button className="secondary" disabled={busy} onClick={()=>void client.request('/memory/notes/from-mission',jsonRequest({mission_id:missionId}),()=>setMessage('Extrait enregistré en brouillon. Relisez-le puis confirmez-le dans la mémoire privée.'))}>Garder un extrait en mémoire</button></div>
    {error&&<p role="alert" className="error">{error}</p>}{message&&<p role="status">{message}</p>}
    {review&&<ReportApproval key={review.id+'-'+review.version} api={api} actionId={review.id} onUnavailable={()=>{setReview(null);setMessage('Ce rapport n’est plus accessible. Actualisez la mission.');}}/>}
  </section>;
}
