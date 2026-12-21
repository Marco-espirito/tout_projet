export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly retryAfterSeconds: number | null = null,
    message?: string,
  ) {
    super(message ?? (status === 429
      ? retryAfterSeconds === null
        ? 'Trop de tentatives. Patientez avant de réessayer.'
        : `Trop de tentatives. Réessayez dans ${retryAfterSeconds} seconde${retryAfterSeconds > 1 ? 's' : ''}.`
      : `Erreur API (${status})`));
    this.name = 'ApiError';
  }
}

export type Api = <T>(path: string, init?: RequestInit, retry?: boolean) => Promise<T>;
type Renewal = 'ready' | 'concurrent' | 'expired';
let refreshing: Promise<Renewal> | null = null;
let sessionExpiredHandler: (() => void) | null = null;

export function onSessionExpired(handler: () => void): () => void {
  sessionExpiredHandler = handler;
  return () => {
    if (sessionExpiredHandler === handler) sessionExpiredHandler = null;
  };
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('X-Nexus-Request', '1');
  return fetch(`/api/v1${path}`, {
    ...init, headers, credentials: 'same-origin', cache: 'no-store',
  });
}

function responseError(response: Response): ApiError {
  const retryAfter = response.headers.get('Retry-After');
  let seconds: number | null = null;
  if (retryAfter !== null) {
    const numeric = Number(retryAfter);
    const value = Number.isFinite(numeric)
      ? numeric
      : (Date.parse(retryAfter) - Date.now()) / 1000;
    if (Number.isFinite(value)) seconds = Math.max(1, Math.ceil(value));
  }
  return new ApiError(response.status, seconds);
}

async function rotateIfNeeded(): Promise<Renewal> {
  // An earlier request in another tab may already have renewed shared cookies.
  const current = await raw('/auth/me');
  if (current.ok) return 'ready';
  if (current.status !== 401) throw responseError(current);
  const response = await raw('/auth/refresh', {method: 'POST'});
  if (response.ok) return 'ready';
  if (response.status === 409) return 'concurrent';
  if (response.status === 401) return 'expired';
  throw responseError(response);
}

function renew(): Promise<Renewal> {
  if (!refreshing) {
    // Web Locks coordinate all tabs of this origin. The promise handles callers
    // within this tab; browsers without Web Locks use the server's grace window.
    const rotation = typeof navigator !== 'undefined' && navigator.locks
      ? navigator.locks.request('nexus-session-refresh', rotateIfNeeded)
      : rotateIfNeeded();
    refreshing = rotation.finally(() => { refreshing = null; });
  }
  return refreshing;
}

const authMutations = new Set(['/auth/register', '/auth/login', '/auth/refresh', '/auth/logout']);

export async function apiResponse(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const canRenew = retry && !authMutations.has(path);
  let response = await raw(path, init);
  if (response.status === 401 && canRenew) {
    const renewal = await renew();
    if (renewal !== 'expired') {
      if (renewal === 'concurrent') await new Promise(resolve => setTimeout(resolve, 200));
      response = await raw(path, init);
      if (renewal === 'concurrent' && response.status === 401) {
        // Do not sign the user out because a winning tab's response is delayed.
        throw new ApiError(409, null, 'Votre session est en cours de renouvellement. Réessayez dans un instant.');
      }
    }
  }
  if (!response.ok) {
    if (response.status === 401 && canRenew) sessionExpiredHandler?.();
    throw responseError(response);
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  return (await apiResponse(path, init, retry)).json() as Promise<T>;
}

function sessionRenewing(): ApiError {
  return new ApiError(409, null, 'Votre session est en cours de renouvellement. Réessayez dans un instant.');
}

export async function loadSessionProfile<T>(probeOnly = false): Promise<T> {
  if (probeOnly) {
    try {
      // Manual recovery after a known grace conflict never rotates an old token.
      return await api<T>('/auth/me', {}, false);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) throw sessionRenewing();
      throw error;
    }
  }
  try {
    return await api<T>('/auth/me');
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 409) throw error;
    // A slow winning tab may still be delivering the shared cookies. Try one
    // later read, without sending another refresh or invalidating the session.
    await new Promise(resolve => setTimeout(resolve, 500));
    return loadSessionProfile<T>(true);
  }
}
