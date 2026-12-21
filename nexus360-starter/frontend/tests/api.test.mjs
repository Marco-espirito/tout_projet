import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {after, afterEach, test} from 'node:test';
import {fileURLToPath, pathToFileURL} from 'node:url';

// Compile only this browser-independent module with the project's existing tsc.
const frontend = fileURLToPath(new URL('../', import.meta.url));
const temporaryRoot = resolve(tmpdir());
const compilation = mkdtempSync(join(temporaryRoot, 'nexus-api-tests-'));
execFileSync(process.execPath, [
  join(frontend, 'node_modules/typescript/bin/tsc'), join(frontend, 'src/api.ts'),
  '--target', 'ES2022', '--lib', 'ES2022,DOM', '--module', 'ESNext',
  '--skipLibCheck', '--outDir', compilation,
]);
const modulePath = join(compilation, 'api.mjs');
writeFileSync(modulePath, readFileSync(join(compilation, 'api.js')));
let moduleNumber = 0;
const loadApi = () => import(pathToFileURL(modulePath).href + '?test=' + ++moduleNumber);
const savedFetch = globalThis.fetch;
const savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
const response = (status, body = {}, headers = {}) => new Response(JSON.stringify(body), {
  status, headers: {'Content-Type': 'application/json', ...headers},
});
const noLocks = () => Object.defineProperty(globalThis, 'navigator', {value: {}, configurable: true});

afterEach(() => {
  globalThis.fetch = savedFetch;
  if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
  else delete globalThis.navigator;
});
after(() => {
  // Restrict recursive cleanup to the directory created by mkdtemp above.
  assert.equal(dirname(compilation), temporaryRoot);
  assert.ok(compilation.startsWith(join(temporaryRoot, 'nexus-api-tests-')));
  rmSync(compilation, {recursive: true, force: true});
});

test('requests retain CSRF, same-origin cookies and no-store', async () => {
  const {api} = await loadApi();
  globalThis.fetch = async (url, init) => {
    assert.equal(url, '/api/v1/organizations');
    assert.equal(init.headers.get('X-Nexus-Request'), '1');
    assert.equal(init.credentials, 'same-origin');
    assert.equal(init.cache, 'no-store');
    return response(200, []);
  };
  assert.deepEqual(await api('/organizations'), []);
});

test('a terminal session failure notifies the shared expiration handler', async () => {
  noLocks();
  const {api, onSessionExpired} = await loadApi();
  const calls = [];
  let expired = 0;
  onSessionExpired(() => { expired++; });
  globalThis.fetch = async url => { calls.push(url); return response(401); };
  await assert.rejects(api('/organizations'), error => error.status === 401);
  assert.equal(expired, 1);
  assert.deepEqual(calls, ['/api/v1/organizations', '/api/v1/auth/me', '/api/v1/auth/refresh']);
});

test('concurrent requests in one tab share one refresh', async () => {
  noLocks();
  const {api} = await loadApi();
  let rotated = false;
  let refreshes = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/me')) return response(401);
    if (url.endsWith('/auth/refresh')) {
      refreshes++;
      await new Promise(resolve => setImmediate(resolve));
      rotated = true;
      return response(200);
    }
    return response(rotated ? 200 : 401, []);
  };
  assert.deepEqual(await Promise.all([api('/organizations'), api('/workspaces')]), [[], []]);
  assert.equal(refreshes, 1);
});

test('after acquiring the origin lock a valid session avoids extra rotation', async () => {
  let locks = 0;
  Object.defineProperty(globalThis, 'navigator', {configurable: true, value: {
    locks: {request: async (name, work) => {
      assert.equal(name, 'nexus-session-refresh');
      locks++;
      return work();
    }},
  }});
  const {api} = await loadApi();
  let originals = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/me')) return response(200, {id: 'member'});
    assert.ok(!url.endsWith('/auth/refresh'));
    return response(++originals === 1 ? 401 : 200, []);
  };
  assert.deepEqual(await api('/organizations'), []);
  assert.equal(locks, 1);
  assert.equal(originals, 2);
});

test('a grace-window conflict retries the protected request once', async () => {
  noLocks();
  const {api} = await loadApi();
  let originals = 0;
  let refreshes = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/me')) return response(401);
    if (url.endsWith('/auth/refresh')) { refreshes++; return response(409); }
    return response(++originals === 1 ? 401 : 200, []);
  };
  assert.deepEqual(await api('/workspaces'), []);
  assert.equal(originals, 2);
  assert.equal(refreshes, 1);
});

test('a delayed winning response does not cause false sign-out or endless retry', async () => {
  noLocks();
  const {api, onSessionExpired} = await loadApi();
  let expired = 0;
  let calls = 0;
  onSessionExpired(() => { expired++; });
  globalThis.fetch = async url => { calls++; return response(url.endsWith('/auth/refresh') ? 409 : 401); };
  await assert.rejects(api('/organizations'), error => error.status === 409 && error.message.includes('renouvellement'));
  assert.equal(expired, 0);
  assert.equal(calls, 4);
});

test('login rate limits expose Retry-After and never retry the mutation', async () => {
  const {api} = await loadApi();
  let calls = 0;
  globalThis.fetch = async () => { calls++; return response(429, {}, {'Retry-After': '17'}); };
  await assert.rejects(api('/auth/login', {method: 'POST'}), error =>
    error.status === 429 && error.retryAfterSeconds === 17 && error.message.includes('17 secondes'));
  assert.equal(calls, 1);
});

test('invalid credentials do not renew or invalidate a different session', async () => {
  const {api, onSessionExpired} = await loadApi();
  let calls = 0;
  let expired = 0;
  onSessionExpired(() => { expired++; });
  globalThis.fetch = async () => { calls++; return response(401); };
  await assert.rejects(api('/auth/login', {method: 'POST'}), error => error.status === 401);
  assert.equal(calls, 1);
  assert.equal(expired, 0);
});

test('a rate-limited refresh preserves the session and its Retry-After', async () => {
  noLocks();
  const {api, onSessionExpired} = await loadApi();
  let expired = 0;
  onSessionExpired(() => { expired++; });
  globalThis.fetch = async url => url.endsWith('/auth/refresh')
    ? response(429, {}, {'Retry-After': '9'}) : response(401);
  await assert.rejects(api('/workspaces'), error => error.status === 429 && error.retryAfterSeconds === 9);
  assert.equal(expired, 0);
});

test('a network error during renewal releases single-flight state for a later attempt', async () => {
  noLocks();
  const {api} = await loadApi();
  let failProbe = true;
  let rotated = false;
  let refreshes = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/me')) {
      if (failProbe) { failProbe = false; throw new TypeError('Network unavailable'); }
      return response(401);
    }
    if (url.endsWith('/auth/refresh')) { refreshes++; rotated = true; return response(200); }
    return response(rotated ? 200 : 401, []);
  };
  await assert.rejects(api('/workspaces'), error => error instanceof TypeError);
  assert.deepEqual(await api('/workspaces'), []);
  assert.equal(refreshes, 1);
});

test('bootstrap recovers a delayed winning response with one later profile probe', async () => {
  noLocks();
  const {loadSessionProfile} = await loadApi();
  let profiles = 0;
  let refreshes = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/refresh')) { refreshes++; return response(409); }
    assert.ok(url.endsWith('/auth/me'));
    profiles++;
    return profiles < 4 ? response(401) : response(200, {id: 'member'});
  };
  assert.deepEqual(await loadSessionProfile(), {id: 'member'});
  assert.equal(refreshes, 1);
  assert.equal(profiles, 4);
});

test('bootstrap keeps an unresolved grace conflict pending after its bounded probe', async () => {
  noLocks();
  const {loadSessionProfile, onSessionExpired} = await loadApi();
  let refreshes = 0;
  let profiles = 0;
  let expired = 0;
  onSessionExpired(() => { expired++; });
  globalThis.fetch = async url => {
    if (url.endsWith('/auth/refresh')) { refreshes++; return response(409); }
    profiles++;
    return response(401);
  };
  await assert.rejects(loadSessionProfile(), error => error.status === 409);
  assert.equal(refreshes, 1);
  assert.equal(profiles, 4);
  assert.equal(expired, 0);
  await assert.rejects(loadSessionProfile(true), error => error.status === 409);
  assert.equal(refreshes, 1);
  assert.equal(profiles, 5);
  assert.equal(expired, 0);
});


test('stream responses use the shared authenticated renewal without decoding the body as JSON', async () => {
  noLocks();
  const {apiResponse} = await loadApi();
  let reads = 0, refreshes = 0;
  globalThis.fetch = async (url, init) => {
    assert.equal(new Headers(init.headers).get('X-Nexus-Request'), '1');
    assert.equal(init.credentials, 'same-origin');assert.equal(init.cache, 'no-store');
    if (url.endsWith('/auth/me')) return response(401);
    if (url.endsWith('/auth/refresh')) {refreshes++;return response(200);}
    if (++reads === 1) return response(401);
    assert.equal(new Headers(init.headers).get('Last-Event-ID'), 'a'.repeat(64));
    return new Response('event: mission\ndata: {}\n\n', {headers:{'Content-Type':'text/event-stream'}});
  };
  const streamed = await apiResponse('/super-agent/missions/test/events', {headers:{Accept:'text/event-stream','Last-Event-ID':'a'.repeat(64)}});
  assert.match(await streamed.text(), /event: mission/);assert.equal(refreshes, 1);
});
