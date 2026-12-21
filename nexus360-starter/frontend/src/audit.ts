import {ApiError, type Api} from './api';

export const auditActions = {
  'tool.action.request': 'Préparation d’un rapport',
  'tool.action.execute': 'Validation d’un rapport',
  'tool.action.reject': 'Refus d’un rapport',
  'memory.create': 'Création d’une note privée',
  'memory.confirm': 'Confirmation d’une note privée',
  'memory.update': 'Modification d’une note privée',
  'memory.archive': 'Archivage d’une note privée',
  'memory.restore': 'Restauration d’une note privée',
  'ai.mission.create': 'Création d’une mission IA',
  'ai.mission.cancel': 'Demande d’annulation d’une mission IA',
  'ai.mission.complete': 'Fin d’une mission IA',
  'auth.register': 'Inscription',
  'auth.login': 'Connexion',
  'auth.logout': 'Déconnexion',
  'auth.password.reset': 'Réinitialisation locale du mot de passe',
  'auth.refresh': 'Renouvellement de session',
  'auth.refresh_replay': 'Rejeu d’un jeton de session',
  'workspace.create': 'Création d’un espace privé',
  'organization.create': 'Création de l’organisation',
  'organization.workspace.create': 'Création d’un espace partagé',
  'organization.invitation.create': 'Invitation d’un membre',
  'organization.invitation.accept': 'Acceptation d’une invitation',
  'organization.member.role_change': 'Modification d’un rôle',
  'organization.member.remove': 'Retrait d’un membre',
} as const;

export type AuditOutcome = 'success' | 'failure' | 'denied';
export const auditOutcomes: Record<AuditOutcome, string> = {
  success: 'Succès', failure: 'Échec', denied: 'Refusé',
};
export type AuditEvent = {
  id: string;
  occurred_at: string;
  actor_id: string | null;
  organization_id: string | null;
  action: string;
  outcome: AuditOutcome;
  correlation_id: string;
  target_id: string | null;
  details: {role?: string; previous_role?: string};
};
export type AuditPage = {items: AuditEvent[]; next_cursor: string | null};
export type AuditFilters = {
  action: string; outcome: string; since: string; until: string; actorId: string;
};
export const emptyAuditFilters = (): AuditFilters => ({
  action: '', outcome: '', since: '', until: '', actorId: '',
});

export function auditQuery(filters: AuditFilters, cursor: string | null = null): string {
  const query = new URLSearchParams({page_size: '25'});
  if (filters.action) query.set('action', filters.action);
  if (filters.outcome) query.set('outcome', filters.outcome);
  if (filters.actorId.trim()) query.set('actor_id', filters.actorId.trim());
  const dates: Partial<Record<'since' | 'until', Date>> = {};
  for (const key of ['since', 'until'] as const) {
    if (filters[key]) {
      const date = new Date(filters[key]);
      if (!Number.isFinite(date.valueOf())) throw new Error('La date indiquée est invalide.');
      dates[key] = date;
      query.set(key, date.toISOString());
    }
  }
  if (dates.since && dates.until && dates.since > dates.until) {
    throw new Error('La date de début doit précéder la date de fin.');
  }
  if (cursor) query.set('cursor', cursor);
  return query.toString();
}

export type AuditView = {
  items: AuditEvent[]; nextCursor: string | null; busy: boolean; loaded: boolean; error: string;
};
const emptyView = (): AuditView => ({items: [], nextCursor: null, busy: false, loaded: false, error: ''});

// A controller belongs to one mounted journal. Request generations also guard
// against API implementations that cannot cancel an already completed response.
export class AuditFeed {
  private generation = 0;
  private controller: AbortController | null = null;
  private key = '';
  private view = emptyView();
  private disposed = false;

  constructor(private readonly api: Api, private readonly update: (view: AuditView) => void) {}

  dispose(): void {
    this.disposed = true;
    this.generation++;
    this.controller?.abort();
  }

  private publish(view: AuditView): void {
    this.view = view;
    if (!this.disposed) this.update(view);
  }

  async load(endpoint: string, filters: AuditFilters, cursor: string | null = null): Promise<void> {
    if (this.disposed) return;
    const generation = ++this.generation;
    this.controller?.abort();
    this.controller = new AbortController();
    const previous = this.view;
    let key: string;
    let query: string;
    try {
      key = endpoint + '?' + auditQuery(filters);
      query = auditQuery(filters, cursor);
      if (cursor && key !== this.key) throw new Error('Les filtres ont changé. Actualisez le journal.');
    } catch (error) {
      this.key = '';
      this.publish({...emptyView(), error: error instanceof Error ? error.message : 'Filtres invalides.'});
      return;
    }
    this.key = key;
    this.publish({...cursor ? previous : emptyView(), busy: true, error: ''});
    try {
      const page = await this.api<AuditPage>(endpoint + '?' + query, {signal: this.controller.signal});
      if (this.disposed || generation !== this.generation) return;
      const items = cursor ? [...previous.items] : [];
      const ids = new Set(items.map(item => item.id));
      for (const item of page.items) {
        if (!ids.has(item.id)) { items.push(item); ids.add(item.id); }
      }
      this.publish({items, nextCursor: page.next_cursor, busy: false, loaded: true, error: ''});
    } catch (error) {
      if (this.disposed || generation !== this.generation) return;
      const forbidden = error instanceof ApiError && [401, 403, 404].includes(error.status);
      const state = forbidden || !cursor ? emptyView() : previous;
      const message = error instanceof ApiError && [403, 404].includes(error.status)
        ? 'Vous n’avez plus accès à ce journal.'
        : error instanceof ApiError && error.status === 422
          ? 'Les filtres ou la page ne sont plus valides. Actualisez le journal.'
          : error instanceof Error ? error.message : 'Le journal est indisponible.';
      this.publish({...state, busy: false, error: message});
    }
  }
}
