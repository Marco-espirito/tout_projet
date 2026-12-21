'use client';

import { useEffect, useState } from 'react';
import * as I from 'lucide-react';

type PooledCandidate = {
  candidateProfileId: string;
  organizationId: string;
  name: string;
  email: string;
  headline: string | null;
  location: string | null;
  skills: string[];
  primaryDocumentId: string | null;
  createdAt: string;
};
type ClientOrganization = {
  organizationId: string;
  name: string;
  plan: string;
  seatsUsed: number;
  createdAt: string;
};
type Opportunity = { id: string; title: string; companyName: string };

async function request(path: string, init?: RequestInit) {
  const response = await fetch(path, init);
  const result = await response.json();
  if (!response.ok)
    throw new Error(result.error?.message ?? 'Opération impossible');
  return result;
}

function ProposeForm({
  candidate,
  organizations,
  onDone,
  onCancel,
  toast,
}: {
  candidate: PooledCandidate;
  organizations: ClientOrganization[];
  onDone: () => void;
  onCancel: () => void;
  toast: (message: string) => void;
}) {
  const [targetOrganizationId, setTargetOrganizationId] = useState('');
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [opportunityId, setOpportunityId] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!targetOrganizationId) return;
    void request(
      `/api/agency/organizations/${targetOrganizationId}/opportunities`,
    )
      .then((result) => setOpportunities(result.opportunities))
      .catch(() => setOpportunities([]));
  }, [targetOrganizationId]);

  async function submit() {
    if (!targetOrganizationId) return;
    setPending(true);
    setError('');
    try {
      const result = await request('/api/agency/propose', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          candidateProfileId: candidate.candidateProfileId,
          sourceOrganizationId: candidate.organizationId,
          targetOrganizationId,
          opportunityId: opportunityId || undefined,
        }),
      });
      toast(
        result.applicationCreated && result.duplicate
          ? `${candidate.name} ajouté au poste sélectionné`
          : result.duplicate
            ? 'Déjà proposé à ce client'
            : `${candidate.name} proposé avec succès`,
      );
      onDone();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Erreur inattendue');
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="settings-card">
      <h3>Proposer {candidate.name}</h3>
      {error && <div className="auth-alert">{error}</div>}
      <select
        value={targetOrganizationId}
        onChange={(event) => {
          setTargetOrganizationId(event.target.value);
          setOpportunities([]);
          setOpportunityId('');
        }}
      >
        <option value="">Choisir un client…</option>
        {organizations.map((org) => (
          <option key={org.organizationId} value={org.organizationId}>
            {org.name}
          </option>
        ))}
      </select>
      {targetOrganizationId && (
        <select
          value={opportunityId}
          onChange={(event) => setOpportunityId(event.target.value)}
        >
          <option value="">Sans poste précis</option>
          {opportunities.map((opportunity) => (
            <option key={opportunity.id} value={opportunity.id}>
              {opportunity.title} — {opportunity.companyName}
            </option>
          ))}
        </select>
      )}
      <div className="actions-row">
        <button
          className="action primary"
          disabled={pending || !targetOrganizationId}
          onClick={() => void submit()}
        >
          {pending ? 'Envoi…' : 'Confirmer la proposition'}
        </button>
        <button className="action" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </div>
  );
}

function AgencyCandidatesTab({ toast }: { toast: (message: string) => void }) {
  const [candidates, setCandidates] = useState<PooledCandidate[]>([]);
  const [organizations, setOrganizations] = useState<ClientOrganization[]>([]);
  const [error, setError] = useState('');
  const [proposingId, setProposingId] = useState('');

  const load = () =>
    void Promise.all([
      request('/api/agency/candidates'),
      request('/api/agency/organizations'),
    ])
      .then(([candidateResult, organizationResult]) => {
        setCandidates(candidateResult.candidates);
        setOrganizations(organizationResult.organizations);
      })
      .catch((cause: Error) => setError(cause.message));
  useEffect(load, []);

  return (
    <div>
      <div className="module-head">
        <div>
          <h1>Candidats</h1>
          <p>Vivier des candidats auto-inscrits, à proposer aux clients.</p>
        </div>
      </div>
      {error && <div className="auth-alert">{error}</div>}
      {candidates.length === 0 && !error && (
        <div className="empty">Aucun candidat inscrit pour le moment.</div>
      )}
      <div className="panel settings-grid">
        {candidates.map((candidate) =>
          proposingId === candidate.candidateProfileId ? (
            <ProposeForm
              key={candidate.candidateProfileId}
              candidate={candidate}
              organizations={organizations}
              toast={toast}
              onCancel={() => setProposingId('')}
              onDone={() => setProposingId('')}
            />
          ) : (
            <div className="settings-card" key={candidate.candidateProfileId}>
              <I.UserRound />
              <h3>{candidate.name}</h3>
              <p>{candidate.headline || 'Sans intitulé'}</p>
              <p>{candidate.location || 'Localisation non renseignée'}</p>
              <p>
                {candidate.skills.slice(0, 6).join(', ') ||
                  'Aucune compétence renseignée'}
              </p>
              {candidate.primaryDocumentId && (
                <a
                  className="action"
                  href={`/api/agency/candidates/${candidate.candidateProfileId}/cv?organizationId=${candidate.organizationId}`}
                >
                  Télécharger le CV
                </a>
              )}
              <button
                className="action primary"
                onClick={() => setProposingId(candidate.candidateProfileId)}
              >
                Proposer
              </button>
            </div>
          ),
        )}
      </div>
    </div>
  );
}

function AgencyClientsTab() {
  const [organizations, setOrganizations] = useState<ClientOrganization[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    void request('/api/agency/organizations')
      .then((result) => setOrganizations(result.organizations))
      .catch((cause: Error) => setError(cause.message));
  }, []);
  return (
    <div>
      <div className="module-head">
        <div>
          <h1>Clients</h1>
          <p>Organisations clientes actives.</p>
        </div>
      </div>
      {error && <div className="auth-alert">{error}</div>}
      <section className="admin-kpis">
        {organizations.map((org) => (
          <div key={org.organizationId}>
            <I.Building2 />
            <span>
              <small>{org.plan}</small>
              <b>{org.name}</b>
              <em>{org.seatsUsed} membre(s)</em>
            </span>
          </div>
        ))}
      </section>
    </div>
  );
}

export function LiveAgencyPage({
  tab,
  toast,
}: {
  tab: string;
  toast: (message: string) => void;
}) {
  if (tab === 'Clients') return <AgencyClientsTab />;
  return <AgencyCandidatesTab toast={toast} />;
}
