import React,{useEffect,useMemo,useRef,useState} from 'react';
import type {Api} from './api';
import {missionLabels,type AgentKey,type ExecutionMode,type MissionStatus} from './superAgentClient';
import {emptyHistoryFilters,emptyHistoryView,MissionHistoryController,type HistoryFilters} from './missionHistoryClient';

const profiles={super_agent:'Super Agent',developer:'Developer',quality_control:'Quality Control'};
export function MissionHistory({api,onSelect,selectedId,blocked,revision}:{api:Api;onSelect:(id:string)=>void;
  selectedId?:string;blocked:boolean;revision:number}) {
  const [view,setView]=useState(emptyHistoryView),[draft,setDraft]=useState<HistoryFilters>(emptyHistoryFilters);
  const controller=useMemo(()=>new MissionHistoryController(api,setView),[api]);
  const previousRevision=useRef(revision);
  useEffect(()=>{void controller.refresh();return()=>controller.dispose();},[controller]);
  useEffect(()=>{if(previousRevision.current!==revision){previousRevision.current=revision;void controller.refresh();}},[controller,revision]);
  return <section className="sa-history" aria-label="Historique privé des missions"><h3>Historique privé des missions</h3>
    <form className="audit-filters" onSubmit={event=>{event.preventDefault();void controller.refresh(draft);}}>
      <label>État de la mission<select value={draft.state} onChange={event=>setDraft({...draft,state:event.target.value as MissionStatus|''})}>
        <option value="">Tous les états</option>{(Object.keys(missionLabels) as MissionStatus[]).map(value=><option key={value} value={value}>{missionLabels[value]}</option>)}
      </select></label>
      <label>Profil de la mission<select value={draft.agent_key} onChange={event=>setDraft({...draft,agent_key:event.target.value as AgentKey|''})}>
        <option value="">Tous les profils</option>{(Object.keys(profiles) as AgentKey[]).map(value=><option key={value} value={value}>{profiles[value]}</option>)}
      </select></label>
      <label>Mode de la mission<select value={draft.execution_mode} onChange={event=>setDraft({...draft,execution_mode:event.target.value as ExecutionMode|''})}>
        <option value="">Tous les modes</option><option value="single">Réponse simple</option><option value="orchestrated">Collaboration</option>
      </select></label>
      <label>Créée depuis<input type="datetime-local" value={draft.since} onChange={event=>setDraft({...draft,since:event.target.value})}/></label>
      <label>Créée jusqu’au<input type="datetime-local" value={draft.until} onChange={event=>setDraft({...draft,until:event.target.value})}/></label>
      <div className="audit-buttons"><button disabled={blocked}>Appliquer les filtres de missions</button>
        <button className="secondary" type="button" disabled={blocked||view.busy} onClick={()=>void controller.refresh()}>Actualiser l’historique</button></div>
    </form>
    <p className="sa-caption">Filtres appliqués : {view.filters.state?missionLabels[view.filters.state]:'Tous les états'} · {view.filters.agent_key?profiles[view.filters.agent_key]:'Tous les profils'} · {view.filters.execution_mode==='single'?'Réponse simple':view.filters.execution_mode==='orchestrated'?'Collaboration':'Tous les modes'}</p>
    {(view.filters.since||view.filters.until)&&<p className="sa-caption">Dates appliquées : {view.filters.since?new Date(view.filters.since).toLocaleString('fr-FR'):'Sans début'} → {view.filters.until?new Date(view.filters.until).toLocaleString('fr-FR'):'Sans fin'}</p>}
    {view.busy&&<p role="status">Chargement de l’historique…</p>}
    {view.error&&<p role="alert" className="error">{view.error}</p>}
    {view.loaded&&!view.items.length&&!view.error&&<p>Aucune mission pour ces filtres.</p>}
    <ul>{view.items.map(item=><li key={item.id}><button className="sa-history-button" disabled={blocked} aria-pressed={selectedId===item.id} onClick={()=>onSelect(item.id)}>
      <span>{item.prompt_excerpt}</span><span className="sa-caption">{new Date(item.created_at).toLocaleString('fr-FR')} · {profiles[item.agent_key]} · {missionLabels[item.status]}{item.resume_depth?` · Reprise ${item.resume_depth}/2`:''}</span>
    </button></li>)}</ul>
    <p className="sa-caption">{view.items.length} missions affichées. Les états sont relevés par page ; ouvrez une mission pour son suivi actuel.</p>
    {view.startedAt&&<p className="sa-caption">Premier chargement : {new Date(view.startedAt).toLocaleString('fr-FR')} · Dernière page : {new Date(view.lastLoadedAt!).toLocaleString('fr-FR')}</p>}
    {view.capped?<p role="status">Limite d’affichage de 500 missions atteinte. Affinez notamment les dates pour retrouver d’autres exécutions.</p>:
      view.nextCursor&&<button className="secondary" disabled={blocked||view.busy} onClick={()=>void controller.more()}>Charger les missions suivantes</button>}
  </section>;
}
