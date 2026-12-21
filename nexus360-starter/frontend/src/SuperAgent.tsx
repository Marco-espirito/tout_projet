import {CodeLab} from './CodeLab';
import {Reference} from './Research';
import {checkCitations} from './citations';
import React, {useEffect, useId, useRef, useState} from 'react';
import type {Api} from './api';
import {watchMission} from './missionEvents';
import {MissionReport} from './MissionReport';
import {passageLabel} from './sourcePassage';
import {MissionHistory} from './MissionHistory';
import {
  activeMission, resumableMission, emptySuperAgentView, MAX_PROMPT_LENGTH, missionFailureLabel, missionLabels,
  providerLabel, SuperAgentController, type AgentKey, type ExecutionMode, type SuperAgentView,
} from './superAgentClient';

const dateFormat = new Intl.DateTimeFormat('fr-FR', {dateStyle: 'medium', timeStyle: 'short'});
const displayDate = (date: string) => Number.isFinite(Date.parse(date)) ? dateFormat.format(new Date(date)) : 'Date inconnue';
const phaseLabels = {plan: 'Plan et dépendances', execute: 'Traitement', review: 'Relecture qualité', correct: 'Correction', synthesize: 'Synthèse'};
const profileLabels = {super_agent: 'Super Agent', developer: 'Developer Agent', quality_control: 'Quality Control'};
const stepLabels = {running: 'En cours', succeeded: 'Terminée', failed: 'Échec', cancelled: 'Annulée'};

export function SuperAgent({api,requestedMission}: {api: Api;requestedMission?:{id:string;version:number}|null}) {
  const prefix = useId();
  const controller = useRef<SuperAgentController | null>(null);
  const panel=useRef<HTMLElement|null>(null),openedRequest=useRef<number|null>(null);
  const executionPanel=useRef<HTMLElement|null>(null),focusHistorySelection=useRef(false);
  const [view, setView] = useState<SuperAgentView>(emptySuperAgentView);
  const [prompt, setPrompt] = useState('');
  const [contextQuery, setContextQuery] = useState('');
  const [agentKey, setAgentKey] = useState<AgentKey>('super_agent');
  const [mode, setMode] = useState<ExecutionMode>('single');
  const [historyRevision,setHistoryRevision]=useState(0);
  const checking = /^\s*\/verifier(?:\s|$)/.test(prompt);
  const claim = prompt.trim().slice('/verifier'.length).trim();
  const invalidCheck = checking && (mode !== 'single' || agentKey !== 'super_agent' ||
    contextQuery.trim().length < 2 || claim.length < 3 || claim.length > 500);
  const promptLimit = mode === 'orchestrated' ? 1200 : MAX_PROMPT_LENGTH;
  useEffect(() => {
    // The paginated history component loads summaries; do not prefetch full results.
    const current = new SuperAgentController(api, setView, undefined, watchMission, false);
    controller.current = current;
    void current.refresh();
    return () => {current.dispose();if (controller.current === current) controller.current = null;};
  }, [api]);

  const ready = view.provider?.available && view.provider.worker_enabled
    && view.agents.some(agent => agent.key === agentKey && agent.status === 'available');
  const mutationBusy = view.creating || view.cancelling || view.resuming;
  useEffect(()=>{
    if(!requestedMission||openedRequest.current===requestedMission.version||mutationBusy||view.refreshing||view.selecting)return;
    openedRequest.current=requestedMission.version;
    focusHistorySelection.current=false;
    void controller.current?.select(requestedMission.id);
    panel.current?.scrollIntoView({behavior:'smooth',block:'start'});panel.current?.focus({preventScroll:true});
  },[requestedMission,mutationBusy,view.refreshing,view.selecting]);
  useEffect(()=>{
    if(view.selecting||!focusHistorySelection.current)return;
    focusHistorySelection.current=false;
    const target=executionPanel.current??panel.current;
    target?.scrollIntoView({behavior:'smooth',block:'start'});target?.focus({preventScroll:true});
  },[view.selecting,view.selected?.id]);
  const mission = view.selected;
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (invalidCheck) return;
    if (await controller.current?.create(prompt, agentKey, mode, contextQuery)){setPrompt('');setHistoryRevision(value=>value+1);}
  }
  async function refreshHistoryAfter(action:()=>Promise<unknown>|undefined){await action();setHistoryRevision(value=>value+1);}

  return <section ref={panel} tabIndex={-1} className="panel super-agent" aria-labelledby={prefix + '-title'}>
    <div className="sa-heading"><div><small>NEXUS AI · COLLABORATION LOCALE</small><h2 id={prefix + '-title'}>Super Agent</h2></div>
      <button className="secondary" type="button" disabled={view.refreshing || mutationBusy} onClick={() => void refreshHistoryAfter(()=>controller.current?.refresh())}>
        {view.refreshing ? 'Vérification…' : 'Actualiser le service IA'}
      </button>
    </div>
    <p>Rédaction et analyse de texte · Sans action externe.</p>
    <div className="sa-diagnostic" role="status">
      <strong>{providerLabel(view.provider)}</strong>
      {view.provider && <><span>Modèle partagé : {view.provider.model}</span>
        <span>{view.provider.limits.parallelism} génération{view.provider.limits.parallelism > 1 ? 's' : ''} à la fois · Contexte limité à {view.provider.limits.num_ctx.toLocaleString('fr-FR')} tokens</span>
        <span>File au dernier relevé : {view.provider.queue.pending} en attente · {view.provider.queue.running} en cours</span></>}
    </div>
    {view.diagnosticError && <p className="error" role="alert">{view.diagnosticError}</p>}
    <form className="sa-form" onSubmit={submit}>
      <label htmlFor={prefix + '-mode'}>Mode de travail</label>
      <select id={prefix + '-mode'} value={mode} disabled={mutationBusy} onChange={event => {
        const next = event.target.value as ExecutionMode;setMode(next);if (next === 'orchestrated') setAgentKey('super_agent');
      }}>
        <option value="single">Réponse simple</option>
        <option value="orchestrated">Collaboration · Plan, traitement, contrôle et synthèse</option>
      </select>
      {mode === 'orchestrated' && <p className="sa-caption">Jusqu’à deux sous-tâches textuelles et une correction. Sept générations maximum, une à la fois, dans un délai total de 180 secondes. La relecture par modèle ne remplace pas une vérification humaine.</p>}
      <label htmlFor={prefix + '-profile'}>Profil de réponse</label>
      <select id={prefix + '-profile'} value={agentKey} onChange={event => setAgentKey(event.target.value as AgentKey)} disabled={mode === 'orchestrated' || mutationBusy || !view.agents.length}>
        {!view.agents.length && <option value="super_agent">Super Agent</option>}
        {view.agents.map(agent => <option key={agent.key} value={agent.key} disabled={agent.status !== 'available'}>{agent.name}</option>)}
      </select>
      {agentKey === 'super_agent' && mode === 'single' && <p className="sa-caption">Pour recevoir un aperçu à valider dans le centre de supervision, commencez votre mission par /rapport, ou par /archive pour proposer aussi son archivage local.</p>}
      {mode==='single' && agentKey==='super_agent' && <button type="button" className="secondary"
        disabled={mutationBusy} onClick={()=>setPrompt(checking?claim:'/verifier '+prompt)}>
        {checking?'Revenir à la mission simple':'Vérifier une affirmation'}
      </button>}
      {checking && <p className="sa-caption">Écrivez une affirmation de 3 à 500 caractères après /verifier et indiquez les mots-clés des sources confirmées ci-dessous. Utilisez le Super Agent en mode simple.</p>}
      <label htmlFor={prefix + '-prompt'}>Votre mission</label>
      <textarea id={prefix + '-prompt'} rows={5} value={prompt} onChange={event => setPrompt(event.target.value)} maxLength={promptLimit}
        placeholder="Ex. Aide-moi à structurer un projet Data Engineering et propose un premier plan de travail."
        required disabled={view.creating} aria-describedby={prefix + '-limits'}/>
      <label htmlFor={prefix + '-context'}>Mémoire privée · Recherche facultative</label>
      <input id={prefix + '-context'} value={contextQuery} maxLength={80} disabled={mutationBusy} onChange={event => setContextQuery(event.target.value)} placeholder="Mots présents dans vos notes confirmées"/>
      <p className="sa-caption">Deux extraits au maximum, issus de vos notes confirmées et non archivées. Recherche par mots ; vérifiez les citations du modèle.</p>
      <div className="sa-submit"><span id={prefix + '-limits'} className="sa-caption">{prompt.length.toLocaleString('fr-FR')} / {promptLimit.toLocaleString('fr-FR')} caractères</span>
        <button disabled={invalidCheck || !ready || !prompt.trim() || prompt.length > promptLimit || mutationBusy || view.refreshing}>{view.creating ? 'Envoi en cours…' : 'Lancer la mission'}</button>
      </div>
    </form>
    {view.error && <p className="error" role="alert">{view.error}</p>}
    {view.selecting && <p role="status">Chargement de la mission…</p>}
    {mission && <section ref={executionPanel} tabIndex={-1} className="sa-execution" aria-labelledby={prefix + '-execution'}>
      <div className="sa-heading"><h3 id={prefix + '-execution'}>Mission sélectionnée</h3><span className={'sa-status sa-' + mission.status} role="status">{missionLabels[mission.status]}</span></div>
      <p className="sa-caption">{displayDate(mission.created_at)} · {mission.model}</p>
      {mission.resume_depth > 0 && <p className="sa-caption">Reprise {mission.resume_depth} / 2 · Les étapes marquées réutilisées proviennent de l’exécution précédente.</p>}
      {activeMission(mission) && <p className="sa-caption" role="status">{
        view.liveState === 'live' ? 'Suivi en direct connecté.' :
        view.liveState === 'polling' ? 'Suivi par actualisation périodique · Flux direct indisponible.' :
        view.liveState === 'reconnecting' ? 'Reconnexion au suivi en direct…' : 'Connexion au suivi en direct…'
      }</p>}
      {mission.execution_mode === 'orchestrated' && <div className="sa-steps">
        <h4>Collaboration des agents</h4>
        <p className="sa-caption">Plan → Developer → Quality Control → Synthèse · {view.steps.length} / 7 étapes démarrées</p>
        {view.stepsError && <p className="error" role="alert">{view.stepsError}</p>}
        {!view.steps.length && <p>Aucune étape confirmée pour le moment.</p>}
        <ol>{view.steps.map(step => <li key={step.id}><details>
          <summary>{step.position}. {phaseLabels[step.phase]} · {profileLabels[step.agent_key]} · {step.reused_from_step_id ? 'Réutilisée' : stepLabels[step.status]}</summary>
          <p className="sa-caption">{step.task_key && `Sous-tâche ${step.task_key} · `}{displayDate(step.started_at)}</p>
          <h5>Consigne transmise</h5><pre>{step.instruction}</pre>
          {step.output !== null && <><h5>Résultat de l’étape</h5><pre>{step.output}</pre></>}
        </details></li>)}</ol>
      </div>}
      <p className="sa-prompt">{mission.prompt}</p>
      {!!mission.context_sources?.length && <details><summary>Sources privées figées à la création</summary>{mission.context_sources.map(source => <div key={source.label}><h5>[{source.label}] {source.title}</h5><Reference data={source.provenance} hash={source.content_hash}/>{source.source_filename&&<p className="sa-caption">Document importé : {source.source_filename}</p>}<p className="sa-caption">{passageLabel(source)}</p><pre>{source.excerpt}</pre></div>)}</details>}
      {mission.output !== null && <div className="sa-output"><h4>Réponse</h4><pre>{mission.output}</pre></div>}
      {mission.output && !!mission.context_sources?.length && <section>
        <h4>Contrôle des citations</h4>
        {!/\[S\d+\]/.test(mission.output)&&<p>Aucune référence détectée dans la réponse.</p>}
        <ul>{checkCitations(mission.output,mission.context_sources).map((text,index)=><li key={index}>{text}</li>)}</ul>
        <p className="sa-caption">Comparez chaque affirmation aux passages figés. Une correspondance textuelle ne prouve pas sa véracité.</p>
      </section>}
      {mission.status === 'succeeded' && <MissionReport key={mission.id} api={api} missionId={mission.id}/>}
      {mission.status === 'failed' && <p className="error" role="status">{missionFailureLabel(mission.error_code)}</p>}
      {mission.status === 'queued' && <p role="status">La mission attend qu’une place se libère dans la file.</p>}
      {mission.status === 'running' && <p role="status">Génération locale en cours. Le résultat apparaîtra à la fin de l’exécution.</p>}
      {mission.status === 'cancel_requested' && <p role="status">L’annulation est demandée ; son arrêt sera confirmé par le serveur.</p>}
      {mission.status === 'cancelled' && <p role="status">Mission annulée.</p>}
      {(mission.input_tokens !== null || mission.output_tokens !== null) && <p className="sa-caption">
        Tokens {mission.resume_depth > 0 ? 'des nouveaux appels' : ''} : {mission.input_tokens ?? '—'} en entrée · {mission.output_tokens ?? '—'} en sortie
      </p>}
      <div className="sa-controls"><button className="secondary" type="button" disabled={mutationBusy || view.selecting} onClick={() => void controller.current?.select(mission.id)}>Actualiser cette mission</button>
        {mission.resume_of_id && <button className="secondary" type="button" disabled={mutationBusy || view.selecting} onClick={() => void controller.current?.select(mission.resume_of_id!)}>Voir l’exécution d’origine</button>}
        {resumableMission(mission, view.steps) && <button className="secondary" type="button" disabled={mutationBusy || view.selecting} onClick={() => void refreshHistoryAfter(()=>controller.current?.resume())}>{view.resuming ? 'Reprise…' : 'Reprendre depuis les étapes terminées'}</button>}
        {activeMission(mission) && mission.status !== 'cancel_requested' && <button className="secondary" type="button" disabled={mutationBusy} onClick={() => void refreshHistoryAfter(()=>controller.current?.cancel())}>{view.cancelling ? 'Annulation…' : 'Annuler la mission'}</button>}
      </div>
      {resumableMission(mission, view.steps) && <p className="sa-caption">Les étapes terminées seront vérifiées et réutilisées. L’étape interrompue peut être régénérée. Deux reprises maximum par chaîne ; l’historique d’origine est conservé.</p>}
    </section>}
    <CodeLab api={api} mission={mission} disabled={mutationBusy||!ready}
      propose={async (message)=>{
        const sent=await controller.current?.create(message,'developer','single','');
        if(sent)setHistoryRevision(value=>value+1);
        return !!sent;
      }}/>
    <MissionHistory api={api} selectedId={mission?.id} blocked={mutationBusy} revision={historyRevision} onSelect={id=>{focusHistorySelection.current=true;void controller.current?.select(id);}}/>
    <details className="sa-profiles"><summary>Profils disponibles dans cette phase</summary><ul>
      {view.agents.map(agent => <li key={agent.key}><strong>{agent.name}</strong> · {agent.status === 'available' ? 'Disponible' : 'Indisponible'}<p>{agent.description}</p></li>)}
    </ul><p className="sa-caption">Ces profils partagent le même modèle. Le Developer Agent propose du code. Vous décidez de son exécution dans l’atelier JavaScript.</p></details>
  </section>;
}
