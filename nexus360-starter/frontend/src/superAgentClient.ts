import {ApiError, type Api} from './api';
import type {LiveState, WatchMission} from './missionEvents';
import type {PassageLocation} from './sourcePassage';

export type AgentKey = 'super_agent' | 'developer' | 'quality_control';
export type ExecutionMode = 'single' | 'orchestrated';
export type MissionStep = {
  reused_from_step_id: string | null;
  id: string; position: number; phase: 'plan' | 'execute' | 'review' | 'correct' | 'synthesize';
  agent_key: AgentKey; task_key: string | null; instruction: string; output: string | null;
  status: 'running' | 'succeeded' | 'failed' | 'cancelled'; started_at: string; finished_at: string | null;
};
export type MissionStatus = 'queued' | 'running' | 'cancel_requested' | 'cancelled' | 'succeeded' | 'failed';
export type AgentProfile = {
  key: AgentKey; name: string; description: string;
  status: 'available' | 'unavailable'; capabilities: string[]; tools: string[];
};
export type ProviderStatus = {
  available: boolean; provider: 'ollama';
  provider_status: 'ready' | 'unavailable' | 'model_missing' | 'unsafe_model' | 'misconfigured';
  worker_enabled: boolean; model: string;
  queue: {pending: number; running: number; global_limit: number; per_user_limit: number};
  limits: {parallelism: number; num_ctx: number; num_predict: number; timeout_seconds: number};
  loaded_models: string[];
};
export type Mission = {
  context_sources: (PassageLocation & {label: string; note_id: string; title: string; excerpt: string; content_hash: string;provenance?:import('./citations').Provenance|null;source_filename?:string|null;source_text_hash?:string|null})[];
  resume_of_id: string | null; resume_depth: number;
  workflow_signature: string | null;
  execution_mode: ExecutionMode;
  id: string; agent_key: AgentKey; model: string; prompt: string; status: MissionStatus;
  output: string | null; error_code: string | null;
  created_at: string; updated_at: string; started_at: string | null; finished_at: string | null;
  input_tokens: number | null; output_tokens: number | null; correlation_id: string;
};
export type SuperAgentView = {
  resuming: boolean;
  liveState: LiveState | 'idle' | 'polling';
  steps: MissionStep[]; stepsError: string;
  provider: ProviderStatus | null; agents: AgentProfile[]; missions: Mission[];
  selected: Mission | null; refreshing: boolean; creating: boolean; selecting: boolean;
  cancelling: boolean; loaded: boolean; error: string; diagnosticError: string; historyError: string;
};
type Scheduler = {schedule: (callback: () => void, delayMs: number) => unknown; cancel: (handle: unknown) => void};
const scheduler: Scheduler = {
  schedule: (callback, delayMs) => setTimeout(callback, delayMs),
  cancel: handle => clearTimeout(handle as ReturnType<typeof setTimeout>),
};
const base = '/super-agent';
export const MAX_PROMPT_LENGTH = 6000;
export const missionLabels: Record<MissionStatus, string> = {
  queued: 'En attente', running: 'En cours', cancel_requested: 'Annulation demandée',
  cancelled: 'Annulée', succeeded: 'Terminée', failed: 'Échec',
};
export const activeMission = (mission: Mission): boolean => ['queued', 'running', 'cancel_requested'].includes(mission.status);
export const resumableMission = (mission: Mission, steps: MissionStep[]): boolean =>
  mission.execution_mode === 'orchestrated' && mission.status === 'failed' && mission.error_code === 'interrupted'
    && mission.resume_depth < 2 && !!mission.workflow_signature && steps[0]?.status === 'succeeded';
export function providerLabel(provider: ProviderStatus | null): string {
  if (!provider) return 'État d’Ollama non vérifié';
  if (provider.provider_status === 'unavailable') return 'Ollama indisponible';
  if (provider.provider_status === 'model_missing') return 'Le modèle configuré est absent d’Ollama';
  if (provider.provider_status === 'unsafe_model') return 'Ce modèle n’est pas autorisé pour cette configuration';
  if (provider.provider_status === 'misconfigured') return 'La connexion à Ollama doit être configurée';
  if (!provider.worker_enabled) return 'Ollama connecté · Exécution des missions désactivée';
  return provider.available ? 'Ollama connecté · Prêt' : 'Le service IA n’est pas prêt';
}
export function missionFailureLabel(code: string | null): string {
  if (code === 'invalid_plan') return 'Le modèle a produit un plan invalide. Aucune sous-tâche de ce plan n’a été exécutée.';
  if (code === 'quality_rejected') return 'La relecture reste défavorable après une correction. Consultez les étapes ; aucune synthèse validée n’a été produite.';
  if (code === 'budget_exceeded') return 'Le budget de la mission a été atteint. Consultez les étapes exécutées.';
  if (code === 'timeout' || code === 'provider_timeout') return 'Le délai de génération a été dépassé.';
  if (code === 'provider_unavailable' || code === 'ollama_unavailable') return 'Ollama n’a pas pu être joint pendant l’exécution.';
  if (code === 'model_missing' || code === 'model_unavailable') return 'Le modèle demandé n’était pas disponible.';
  if (code === 'interrupted' || code === 'worker_interrupted' || code === 'worker_restarted') return 'L’exécution a été interrompue. Les étapes terminées sont conservées.';
  return 'La mission n’a pas abouti. Vérifiez le service IA avant de réessayer.';
}
export function missionRequest(prompt: string, agentKey: AgentKey, mode: ExecutionMode = 'single', contextQuery = ''): RequestInit {
  const text = prompt.trim();
  if (!text || text.length > MAX_PROMPT_LENGTH) throw new Error('La mission doit contenir de 1 à 6 000 caractères.');
  if (!['super_agent', 'developer', 'quality_control'].includes(agentKey)) throw new Error('Ce profil n’est pas disponible.');
  if (!['single', 'orchestrated'].includes(mode)) throw new Error('Ce mode n’est pas disponible.');
  if (mode === 'orchestrated' && (agentKey !== 'super_agent' || text.length > 1200)) throw new Error('La collaboration utilise Super Agent et une demande de 1 à 1 200 caractères.');
  const query = contextQuery.trim();
  if (query && (query.length < 2 || query.length > 80)) throw new Error('La recherche mémoire doit contenir de 2 à 80 caractères.');
  return {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({prompt: text, agent_key: agentKey,
      ...(query ? {context_query: query} : {}), ...(mode === 'orchestrated' ? {execution_mode: mode} : {})})};
}
const initialView = (): SuperAgentView => ({
  resuming: false,
  liveState: 'idle',
  steps: [], stepsError: '',
  provider: null, agents: [], missions: [], selected: null, refreshing: false, creating: false,
  selecting: false, cancelling: false, loaded: false, error: '', diagnosticError: '', historyError: '',
});
const privateFailure = (error: unknown) => error instanceof ApiError && [401, 403, 404].includes(error.status);
function errorLabel(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) return error.message;
  if (error instanceof ApiError && error.status === 409) return 'Une opération est déjà en cours. Actualisez la mission dans un instant.';
  if (error instanceof ApiError && error.status === 422) return 'La demande n’est pas valide. Vérifiez le texte et le profil sélectionné.';
  if (error instanceof ApiError && error.status === 503) return 'Le service IA n’est pas disponible pour le moment.';
  return 'La connexion au service IA a échoué. Réessayez dans un instant.';
}

// One controller belongs to one authenticated account component. Its requests,
// selection and polling are discarded together when that component unmounts.
export class SuperAgentController {
  private view = initialView();
  private disposed = false;
  private refreshGeneration = 0;
  private missionGeneration = 0;
  private refreshAbort: AbortController | null = null;
  private missionAbort: AbortController | null = null;
  private mutationAbort: AbortController | null = null;
  private pollHandle: unknown = null;
  private liveAbort: AbortController | null = null;
  private pollingFallback = false;
  private pollErrors = 0;

  constructor(private readonly api: Api, private readonly update: (view: SuperAgentView) => void,
    private readonly clock: Scheduler = scheduler, private readonly events?: WatchMission,
    private readonly loadLegacyHistory = true) {}

  private publish(patch: Partial<SuperAgentView>): void {
    this.view = {...this.view, ...patch};
    if (!this.disposed) this.update(this.view);
  }
  private stopPolling(): void {
    if (this.pollHandle !== null) this.clock.cancel(this.pollHandle);
    this.pollHandle = null;
  }
  private stopLive(): void {
    this.liveAbort?.abort();this.liveAbort = null;
  }
  private clearPrivate(): void {
    this.stopPolling();
    this.stopLive();
    this.refreshGeneration++;
    this.missionGeneration++;
    this.refreshAbort?.abort();this.missionAbort?.abort();this.mutationAbort?.abort();
    this.publish({missions: [], selected: null, selecting: false, cancelling: false,
      steps: [], stepsError: '',
      liveState: 'idle',
      creating: false, resuming: false, refreshing: false, error: 'Vous n’avez plus accès à ces missions.'});
  }
  dispose(): void {
    this.disposed = true;
    this.refreshGeneration++;
    this.missionGeneration++;
    this.stopPolling();
    this.stopLive();
    this.refreshAbort?.abort();this.missionAbort?.abort();this.mutationAbort?.abort();
    this.view = initialView();
  }
  async refresh(): Promise<void> {
    if (this.disposed || this.view.creating || this.view.cancelling || this.view.resuming) return;
    const generation = ++this.refreshGeneration;
    this.refreshAbort?.abort();
    this.refreshAbort = new AbortController();
    const init = {signal: this.refreshAbort.signal};
    this.publish({refreshing: true, diagnosticError: '', historyError: '', error: ''});
    const [status, agents, history] = await Promise.allSettled([
      this.api<ProviderStatus>(base + '/status', init),
      this.api<{items: AgentProfile[]}>(base + '/agents', init),
      this.loadLegacyHistory ? this.api<{items: Mission[]}>(base + '/missions?limit=25', init)
        : Promise.resolve({items: this.view.missions}),
    ]);
    if (this.disposed || generation !== this.refreshGeneration) return;
    const failures = [status, agents, history].filter((item): item is PromiseRejectedResult => item.status === 'rejected');
    if (failures.some(item => privateFailure(item.reason))) {
      this.clearPrivate();
      this.publish({provider: null, agents: [], refreshing: false, loaded: true});
      return;
    }
    this.publish({
      provider: status.status === 'fulfilled' ? status.value : null,
      agents: agents.status === 'fulfilled' ? agents.value.items : [],
      missions: history.status === 'fulfilled' ? history.value.items.slice(0, 25) : [],
      diagnosticError: status.status === 'rejected' || agents.status === 'rejected' ? 'Le diagnostic IA n’a pas pu être actualisé.' : '',
      historyError: history.status === 'rejected' ? 'L’historique n’a pas pu être chargé.' : '',
      refreshing: false, loaded: true,
    });
  }
  private acceptMission(mission: Mission): void {
    if (this.view.selected?.id !== mission.id) this.publish({steps: [], stepsError: ''});
    const existing = this.view.missions.some(item => item.id === mission.id);
    const missions = existing
      ? this.view.missions.map(item => item.id === mission.id ? mission : item)
      : [mission, ...this.view.missions].slice(0, 25);
    this.publish({selected: mission, missions, selecting: false});
  }
  private schedulePoll(mission: Mission, generation: number, delay = 2000): void {
    this.stopPolling();
    if (activeMission(mission) && !this.disposed) {
      this.pollHandle = this.clock.schedule(() => {
        this.pollHandle = null;
        void this.readMission(mission.id, generation);
      }, delay);
    }
  }
  private trackMission(mission: Mission, generation: number): void {
    if (!activeMission(mission)) {
      this.stopPolling();this.stopLive();this.publish({liveState: 'idle'});return;
    }
    if (!this.events || this.pollingFallback) {
      this.publish({liveState: 'polling'});this.schedulePoll(mission, generation);return;
    }
    if (this.liveAbort) return;
    this.stopPolling();
    const abort = new AbortController();this.liveAbort = abort;
    const current = () => !this.disposed && !abort.signal.aborted && generation === this.missionGeneration;
    const fallback = () => {
      if (!current()) return;
      this.stopLive();this.pollingFallback = true;
      if (this.view.selected && activeMission(this.view.selected)) {
        this.publish({liveState: 'polling'});this.schedulePoll(this.view.selected, generation);
      }
    };
    this.publish({liveState: 'connecting'});
    void this.events(mission.id, abort.signal, async () => {
      if (!current()) return;
      if (!await this.readMission(mission.id, generation)) throw new Error('Mission refresh unavailable');
    }, liveState => {if (current()) this.publish({liveState});}).then(fallback).catch(error => {
      if (!current()) return;
      if (privateFailure(error)) this.clearPrivate();
      else fallback();
    });
  }
  private async readMission(id: string, generation: number): Promise<boolean> {
    this.missionAbort?.abort();
    this.missionAbort = new AbortController();
    const abort = this.missionAbort;
    try {
      const mission = await this.api<Mission>(base + '/missions/' + encodeURIComponent(id), {signal: this.missionAbort.signal});
      if (this.disposed || generation !== this.missionGeneration) return false;
      this.pollErrors = 0;
      this.acceptMission(mission);
      let stepsLoaded = true;
      if (mission.execution_mode === 'orchestrated') {
        try {
          const result = await this.api<{items: MissionStep[]}>(base + '/missions/' + encodeURIComponent(id) + '/steps', {signal: abort.signal});
          if (this.disposed || generation !== this.missionGeneration) return false;
          this.publish({steps: result.items.slice(0, 7), stepsError: ''});
        } catch (error) {
          if (this.disposed || generation !== this.missionGeneration) return false;
          if (privateFailure(error)) {this.clearPrivate();return false;}
          this.publish({stepsError: 'Les étapes n’ont pas pu être actualisées. Les informations affichées peuvent être anciennes.'});
          stepsLoaded = false;
        }
      }
      this.trackMission(mission, generation);
      return stepsLoaded;
    } catch (error) {
      if (this.disposed || generation !== this.missionGeneration) return false;
      this.stopPolling();
      if (privateFailure(error)) this.clearPrivate();
      else {
        this.publish({selecting: false, error: errorLabel(error)});
        if (!this.liveAbort && this.view.selected && activeMission(this.view.selected)) {
          const delay = error instanceof ApiError && error.retryAfterSeconds !== null
            ? Math.max(2000, error.retryAfterSeconds * 1000)
            : Math.min(15000, 2000 * 2 ** Math.min(++this.pollErrors, 3));
          this.schedulePoll(this.view.selected, generation, delay);
        }
      }
      return false;
    }
  }
  async select(id: string): Promise<void> {
    if (this.disposed || this.view.creating || this.view.cancelling || this.view.resuming) return;
    const generation = ++this.missionGeneration;
    this.stopPolling();this.stopLive();this.missionAbort?.abort();this.pollingFallback = false;
    this.publish({selected: null, steps: [], stepsError: '', liveState: 'idle', selecting: true, error: ''});
    await this.readMission(id, generation);
  }
  async create(prompt: string, agentKey: AgentKey, mode: ExecutionMode = 'single', contextQuery = ''): Promise<boolean> {
    if (this.disposed || this.view.creating || this.view.cancelling || this.view.resuming || this.view.refreshing) return false;
    let request: RequestInit;
    try { request = missionRequest(prompt, agentKey, mode, contextQuery); }
    catch (error) { this.publish({error: error instanceof Error ? error.message : 'Mission invalide.'});return false; }
    const available = this.view.agents.some(agent => agent.key === agentKey && agent.status === 'available');
    if (!this.view.provider?.available || !this.view.provider.worker_enabled || !available) {
      this.publish({error: 'Actualisez le diagnostic : Ollama et le profil doivent être disponibles.'});return false;
    }
    this.mutationAbort = new AbortController();
    this.publish({creating: true, error: ''});
    try {
      const mission = await this.api<Mission>(base + '/missions', {...request, signal: this.mutationAbort.signal});
      if (this.disposed) return false;
      const generation = ++this.missionGeneration;
      this.stopPolling();this.stopLive();this.missionAbort?.abort();this.pollingFallback = false;
      this.acceptMission(mission);
      this.trackMission(mission, generation);
      return true;
    } catch (error) {
      if (this.disposed) return false;
      if (privateFailure(error)) this.clearPrivate();
      else this.publish({error: error instanceof ApiError ? errorLabel(error)
        : 'Le résultat de l’envoi est inconnu. Actualisez l’historique avant de soumettre à nouveau la mission.'});
      return false;
    } finally { if (!this.disposed) this.publish({creating: false}); }
  }
  async cancel(): Promise<void> {
    const selected = this.view.selected;
    if (this.disposed || !selected || !activeMission(selected) || selected.status === 'cancel_requested' || this.view.cancelling || this.view.creating || this.view.resuming) return;
    const generation = ++this.missionGeneration;
    this.stopPolling();this.stopLive();this.missionAbort?.abort();this.pollingFallback = false;
    this.mutationAbort = new AbortController();
    this.publish({cancelling: true, error: ''});
    try {
      const mission = await this.api<Mission>(base + '/missions/' + encodeURIComponent(selected.id) + '/cancel', {
        method: 'POST', signal: this.mutationAbort.signal,
      });
      if (this.disposed || generation !== this.missionGeneration) return;
      this.acceptMission(mission);
      this.trackMission(mission, generation);
    } catch (error) {
      if (this.disposed || generation !== this.missionGeneration) return;
      if (privateFailure(error)) this.clearPrivate();
      else {
        this.publish({error: 'L’annulation n’a pas pu être confirmée. Actualisez cette mission.'});
        this.trackMission(selected, generation);
      }
    } finally { if (!this.disposed) this.publish({cancelling: false}); }
  }
  async resume(): Promise<boolean> {
    const source = this.view.selected;
    if (this.disposed || !source || this.view.creating || this.view.cancelling || this.view.resuming || this.view.selecting) return false;
    if (!resumableMission(source, this.view.steps)) {
      this.publish({error: 'Cette mission ne dispose pas d’une reprise disponible.'});return false;
    }
    const generation = ++this.missionGeneration;
    this.stopPolling();this.stopLive();this.missionAbort?.abort();this.pollingFallback = false;
    this.mutationAbort = new AbortController();
    this.publish({resuming: true, error: ''});
    try {
      const child = await this.api<Mission>(base + '/missions/' + encodeURIComponent(source.id) + '/resume', {
        method: 'POST', signal: this.mutationAbort.signal,
      });
      if (this.disposed || generation !== this.missionGeneration) return false;
      this.acceptMission(child);
      await this.readMission(child.id, generation);
      return true;
    } catch (error) {
      if (this.disposed || generation !== this.missionGeneration) return false;
      if (privateFailure(error)) this.clearPrivate();
      else this.publish({error: error instanceof ApiError
        ? error.status === 409 ? 'Reprise refusée : limite atteinte ou étapes incompatibles avec la configuration actuelle.' : errorLabel(error)
        : 'Résultat de la reprise inconnu. Actualisez l’historique ; une nouvelle demande sur la même source retrouve la même reprise.'});
      return false;
    } finally {if (!this.disposed && generation === this.missionGeneration) this.publish({resuming: false});}
  }
}

export {initialView as emptySuperAgentView};
