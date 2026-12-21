import React, {useEffect, useId, useRef, useState} from 'react';
import type {Api} from './api';
import {AuditFeed, auditActions, auditOutcomes, emptyAuditFilters, type AuditFilters, type AuditView} from './audit';

type Props = {api: Api; endpoint: string; title: string; organization?: boolean};
const dateFormat = new Intl.DateTimeFormat('fr-FR', {dateStyle: 'medium', timeStyle: 'short'});

export function AuditLog({api, endpoint, title, organization = false}: Props) {
  const prefix = useId();
  const [draft, setDraft] = useState<AuditFilters>(emptyAuditFilters);
  const [applied, setApplied] = useState<AuditFilters>(emptyAuditFilters);
  const [view, setView] = useState<AuditView>({items: [], nextCursor: null, busy: false, loaded: false, error: ''});
  const feed = useRef<AuditFeed | null>(null);
  useEffect(() => {
    const current = new AuditFeed(api, setView);
    feed.current = current;
    setDraft(emptyAuditFilters());setApplied(emptyAuditFilters());
    void current.load(endpoint, emptyAuditFilters());
    return () => { current.dispose(); if (feed.current === current) feed.current = null; };
  }, [api, endpoint]);

  const change = (key: keyof AuditFilters, value: string) => setDraft(old => ({...old, [key]: value}));
  function apply(event: React.FormEvent) {
    event.preventDefault();
    const filters = {...draft, actorId: organization ? draft.actorId : ''};
    setApplied(filters);
    void feed.current?.load(endpoint, filters);
  }
  const choices = Object.entries(auditActions).filter(([action]) => organization
    ? action.startsWith('organization.') : !action.startsWith('organization.'));

  return <section className="audit-log" aria-labelledby={prefix + '-heading'}>
    <h3 id={prefix + '-heading'}>{title}</h3>
    <form className="audit-filters" onSubmit={apply}>
      <div><label htmlFor={prefix + '-action'}>Action</label><select id={prefix + '-action'} value={draft.action} onChange={e => change('action', e.target.value)}>
        <option value="">Toutes les actions</option>{choices.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
      </select></div>
      <div><label htmlFor={prefix + '-outcome'}>Résultat</label><select id={prefix + '-outcome'} value={draft.outcome} onChange={e => change('outcome', e.target.value)}>
        <option value="">Tous les résultats</option>{Object.entries(auditOutcomes).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
      </select></div>
      <div><label htmlFor={prefix + '-since'}>Depuis</label><input id={prefix + '-since'} type="datetime-local" value={draft.since} onChange={e => change('since', e.target.value)}/></div>
      <div><label htmlFor={prefix + '-until'}>Jusqu’au</label><input id={prefix + '-until'} type="datetime-local" value={draft.until} onChange={e => change('until', e.target.value)}/></div>
      {organization && <div className="audit-actor-filter"><label htmlFor={prefix + '-actor'}>Acteur (identifiant)</label><input id={prefix + '-actor'} value={draft.actorId} onChange={e => change('actorId', e.target.value)} placeholder="Tous les acteurs" maxLength={36}/></div>}
      <div className="audit-buttons"><button disabled={view.busy}>Appliquer</button><button className="secondary" type="button" disabled={view.busy} onClick={() => void feed.current?.load(endpoint, applied)}>Actualiser le journal</button></div>
    </form>
    {view.error && <p className="error" role="alert">{view.error}</p>}
    {view.busy && <p role="status">Chargement du journal…</p>}
    {view.loaded && !view.items.length && !view.busy && <p>Aucun événement pour ces filtres.</p>}
    <ol className="audit-events">
      {view.items.map(item => <li key={item.id}>
        <div className="audit-event-heading"><strong>{auditActions[item.action as keyof typeof auditActions] ?? item.action}</strong><span className={'audit-outcome audit-' + item.outcome}>{auditOutcomes[item.outcome]}</span></div>
        <p className="audit-event-meta"><time dateTime={item.occurred_at}>{Number.isFinite(Date.parse(item.occurred_at)) ? dateFormat.format(new Date(item.occurred_at)) : 'Date inconnue'}</time> · Acteur : {item.actor_id ?? 'Non identifié'}</p>
        <details><summary>Détails de l’événement</summary><dl>
          <dt>Corrélation</dt><dd>{item.correlation_id}</dd>
          {item.target_id && <><dt>Élément concerné</dt><dd>{item.target_id}</dd></>}
          {item.details.previous_role && <><dt>Rôle précédent</dt><dd>{item.details.previous_role}</dd></>}
          {item.details.role && <><dt>Rôle</dt><dd>{item.details.role}</dd></>}
        </dl></details>
      </li>)}
    </ol>
    {view.nextCursor && <button className="secondary" type="button" disabled={view.busy} onClick={() => void feed.current?.load(endpoint, applied, view.nextCursor)}>Charger la suite</button>}
  </section>;
}
