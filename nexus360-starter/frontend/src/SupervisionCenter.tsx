import React,{useEffect,useState} from 'react';
import type {Api} from './api';
import {usePrivateClient} from './usePrivateClient';
import {ReportApproval} from './ReportApproval';
import {missionLabels,missionFailureLabel,type MissionStatus} from './superAgentClient';

type ReportState='pending'|'expired'|'executed'|'rejected';
type Overview={measured_at:string;missions:Record<MissionStatus,number>;reports:Record<ReportState,number>;
  draft_notes:number;artifacts:number;followed_missions:{id:string;agent_key:string;status:MissionStatus;error_code:string|null;created_at:string}[]};
type Summary={id:string;mission_id:string;filename:string;effective_status:ReportState;created_at:string;expires_at:string};
type Page={items:Summary[];measured_at:string};
const reportLabels:Record<ReportState,string>={pending:'À valider',expired:'Expirés',executed:'Créés',rejected:'Refusés'};
const profiles:Record<string,string>={super_agent:'Super Agent',developer:'Developer',quality_control:'Quality Control'};
const date=(value:string)=>new Date(value).toLocaleString('fr-FR');

export function SupervisionCenter({api,onMission}:{api:Api;onMission:(id:string)=>void}) {
  const [overview,setOverview]=useState<Overview|null>(null),[page,setPage]=useState<Page|null>(null);
  const [state,setState]=useState<ReportState>('pending'),[review,setReview]=useState<{id:string;version:number}|null>(null);
  const [notice,setNotice]=useState('');
  const clear=()=>{setOverview(null);setPage(null);setReview(null);};
  const {client,busy,error}=usePrivateClient(api,clear,state);
  function refresh(){void client.perform(async signal=>{
    const [overview,page]=await Promise.all([
      api<Overview>('/supervision/overview',{signal}),api<Page>('/tools/actions?state='+state+'&limit=20',{signal})]);
    return {overview,page};
  },value=>{setOverview(value.overview);setPage(value.page);});}
  useEffect(()=>{
    setPage(null);refresh();
    const timer=setInterval(()=>{if(!document.hidden)refresh();},15000);
    return()=>clearInterval(timer);
  },[client,state]);
  return <section className="panel" aria-label="Centre de supervision"><h2>Mon centre de supervision</h2>
    <p>Relevé privé de vos missions et rapports. Les chiffres décrivent l’état enregistré, sans notification externe.</p>
    <button className="secondary" disabled={busy} onClick={refresh}>{busy?'Actualisation…':'Actualiser la supervision'}</button>
    {error&&<p role="alert" className="error">{error} Les chiffres affichés peuvent être anciens.</p>}
    {notice&&<p role="status">{notice}</p>}
    {overview&&<><div className="metrics-grid">
      <div><small>Missions en attente</small><p>{overview.missions.queued}</p></div>
      <div><small>Missions actives</small><p>{overview.missions.running+overview.missions.cancel_requested}</p></div>
      <div><small>Missions en échec</small><p>{overview.missions.failed}</p></div>
      <div><small>Rapports à valider</small><p>{overview.reports.pending}</p></div>
      <div><small>Brouillons actifs</small><p>{overview.draft_notes}</p></div>
      <div><small>Rapports conservés</small><p>{overview.artifacts}</p></div>
    </div><p className="sa-caption">Relevé : {date(overview.measured_at)} · Actualisation toutes les 15 secondes lorsque l’onglet est visible.</p>
    <h3>Missions à suivre</h3><p className="sa-caption">Dix missions maximum ; les missions actives passent avant les échecs. Un échec reste affiché tant que son historique est conservé.</p>
    {!overview.followed_missions.length?<p>Aucune mission active ou en échec.</p>:<ul>{overview.followed_missions.map(mission=><li key={mission.id}>
      <p>{profiles[mission.agent_key]??'Profil IA'} · {date(mission.created_at)} · {missionLabels[mission.status]}</p>
      {mission.status==='failed'&&<p className="sa-caption">{missionFailureLabel(mission.error_code)}</p>}
      <button className="secondary" onClick={()=>onMission(mission.id)}>Ouvrir cette mission</button>
    </li>)}</ul>}</>}
    <h3>Centre de validation des rapports</h3>
    <label>État des rapports<select value={state} disabled={busy} onChange={event=>{
      const next=event.target.value as ReportState;if(next!==state){client.dispose();setState(next);}
    }}>
      {(Object.keys(reportLabels) as ReportState[]).map(value=><option key={value} value={value}>{reportLabels[value]}{overview?` (${overview.reports[value]})`:''}</option>)}
    </select></label>
    <p className="sa-caption">Les vingt plus récents pour cet état. Examiner ouvre la prévisualisation ; seule votre validation explicite crée un rapport.</p>
    {page&&!page.items.length&&<p>Aucun rapport dans cet état.</p>}
    <ul>{page?.items.map(action=><li key={action.id}><p>{action.filename} · {reportLabels[action.effective_status]}</p>
      <p className="sa-caption">Préparé le {date(action.created_at)} · Accord valable jusqu’au {date(action.expires_at)}</p>
      <div className="sa-controls"><button className="secondary" disabled={busy} onClick={()=>setReview(old=>({id:action.id,version:(old?.version??0)+1}))}>Examiner ce rapport</button>
        <button className="secondary" onClick={()=>onMission(action.mission_id)}>Voir la mission d’origine</button></div></li>)}</ul>
    {review&&<><button className="secondary" onClick={()=>setReview(null)}>Fermer l’examen</button>
      <ReportApproval key={review.id+'-'+review.version} api={api} actionId={review.id} onChanged={refresh} onUnavailable={()=>{clear();setNotice('Ce rapport n’est plus accessible. Actualisez la supervision.');}}/></>}
  </section>;
}
