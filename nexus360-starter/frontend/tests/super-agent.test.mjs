import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {createRequire} from 'node:module';
import {after, test} from 'node:test';
import {fileURLToPath} from 'node:url';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const temporaryRoot = resolve(tmpdir());
const compilation = mkdtempSync(join(temporaryRoot, 'nexus-super-agent-tests-'));
execFileSync(process.execPath, [
  join(frontend, 'node_modules/typescript/bin/tsc'), join(frontend, 'src/superAgentClient.ts'),
  '--target', 'ES2022', '--lib', 'ES2022,DOM', '--module', 'CommonJS', '--strict',
  '--skipLibCheck', '--outDir', compilation,
]);
writeFileSync(join(compilation, 'package.json'), '{"type":"commonjs"}');
const require = createRequire(import.meta.url);
const {SuperAgentController, missionRequest, providerLabel, activeMission, resumableMission} = require(join(compilation, 'superAgentClient.js'));
const {ApiError} = require(join(compilation, 'api.js'));

test('the paginated UI can skip legacy full-result prefetch while keeping selection usable',async()=>{
  const calls=[],updates=[];
  const controller=new SuperAgentController(async path=>{calls.push(path);
    if(path.endsWith('/status'))return provider;
    if(path.endsWith('/agents'))return profiles;
    if(path.endsWith('/older'))return mission('older','succeeded');
    throw new Error('Full history must not be prefetched');
  },view=>updates.push(view),undefined,undefined,false);
  await controller.refresh();await controller.select('older');
  assert.equal(updates.at(-1).selected.id,'older');assert.ok(calls.every(path=>!path.includes('limit=25')));
  controller.dispose();
});

test('private context is explicit, bounded and absent by default', () => {
  assert.equal(JSON.parse(missionRequest('Une demande','super_agent').body).context_query,undefined);
  assert.equal(JSON.parse(missionRequest('Une demande','super_agent','single',' repere ').body).context_query,'repere');
  assert.throws(()=>missionRequest('Une demande','super_agent','single','x'));
  assert.throws(()=>missionRequest('Une demande','super_agent','single','x'.repeat(81)));
});
after(() => {
  assert.equal(dirname(compilation), temporaryRoot);
  assert.ok(compilation.startsWith(join(temporaryRoot, 'nexus-super-agent-tests-')));
  rmSync(compilation, {recursive: true, force: true});
});

const provider = {
  available: true, provider: 'ollama', provider_status: 'ready', worker_enabled: true, model: 'qwen2.5:3b',
  queue: {pending: 0, running: 0, global_limit: 20, per_user_limit: 5},
  limits: {parallelism: 1, num_ctx: 2048, num_predict: 384, timeout_seconds: 180}, loaded_models: [],
};
const profiles = {items: [{key: 'super_agent', name: 'Super Agent', description: 'Analyse de texte', status: 'available', capabilities: ['text_generation'], tools: []}]};
const mission = (id, status = 'queued') => ({
  id, status, agent_key: 'super_agent', model: 'qwen2.5:3b', prompt: 'Mission ' + id,
  output: status === 'succeeded' ? 'Résultat du modèle' : null, error_code: null,
  created_at: '2026-12-11T12:00:00Z', updated_at: '2026-12-11T12:00:00Z', started_at: null,
  finished_at: null, input_tokens: null, output_tokens: null, correlation_id: 'correlation',
});
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((accept, fail) => {resolve = accept;reject = fail;});
  return {promise, resolve, reject};
};
function timers() {
  let sequence = 0;
  const tasks = new Map();
  return {
    tasks,
    schedule(callback, delay) {const id = ++sequence;tasks.set(id, {callback, delay});return id;},
    cancel(id) {tasks.delete(id);},
    run() {const first = tasks.entries().next().value;assert.ok(first);tasks.delete(first[0]);first[1].callback();},
  };
}
const settle = () => new Promise(resolve => setImmediate(resolve));
function harness(handler = () => {throw new Error('Unexpected request');}, events) {
  const updates = [];
  const requests = [];
  const clock = timers();
  const api = async (path, init = {}) => {
    requests.push({path, init});
    if (path === '/super-agent/status') return provider;
    if (path === '/super-agent/agents') return profiles;
    if (path === '/super-agent/missions?limit=25') return {items: []};
    return handler(path, init);
  };
  const controller = new SuperAgentController(api, view => updates.push(view), clock, events);
  return {controller, updates, requests, clock, view: () => updates.at(-1)};
}

test('mission submission validates the prompt and sends only bounded text and a known profile', () => {
  const init = missionRequest('  Analyse mes idées.  ', 'developer');
  assert.equal(init.method, 'POST');
  assert.equal(init.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(init.body), {prompt: 'Analyse mes idées.', agent_key: 'developer'});
  assert.throws(() => missionRequest('  ', 'super_agent'), /1 à 6/);
  assert.throws(() => missionRequest('x'.repeat(6001), 'super_agent'), /1 à 6/);
  assert.throws(() => missionRequest('Bonjour', 'unrestricted_shell'), /profil/);
});

test('diagnostics do not invent availability or metrics and mission history remains usable when Ollama is offline', async () => {
  const updates = [];
  const controller = new SuperAgentController(async path => {
    if (path.endsWith('/status')) return {...provider, available: false, provider_status: 'unavailable'};
    if (path.endsWith('/agents')) return {items: profiles.items.map(profile => ({...profile, status: 'unavailable'}))};
    if (path.endsWith('?limit=25')) return {items: [mission('history', 'succeeded')]};
    throw new Error('No mission should be posted');
  }, view => updates.push(view), timers());
  await controller.refresh();
  assert.equal(providerLabel(updates.at(-1).provider), 'Ollama indisponible');
  assert.equal(updates.at(-1).missions[0].id, 'history');
  assert.equal(await controller.create('Bonjour', 'super_agent'), false);
  assert.equal(updates.at(-1).creating, false);
  controller.dispose();
});

test('a provider diagnostic failure does not hide an available personal history', async () => {
  const updates = [];
  const controller = new SuperAgentController(async path => {
    if (path.endsWith('/status')) throw new ApiError(503);
    if (path.endsWith('/agents')) return profiles;
    return {items: [mission('saved', 'succeeded')]};
  }, view => updates.push(view), timers());
  await controller.refresh();
  assert.equal(updates.at(-1).provider, null);
  assert.match(updates.at(-1).diagnosticError, /diagnostic/);
  assert.equal(updates.at(-1).missions[0].id, 'saved');
  controller.dispose();
});

test('double submit creates only one mission and does not retry POST automatically', async () => {
  const pending = deferred();
  let posts = 0;
  const h = harness(async (path, init) => {
    assert.equal(path, '/super-agent/missions');assert.equal(init.method, 'POST');
    posts++;return pending.promise;
  });
  await h.controller.refresh();
  const first = h.controller.create('Une mission', 'super_agent');
  assert.equal(await h.controller.create('Une mission', 'super_agent'), false);
  pending.resolve(mission('created'));
  assert.equal(await first, true);
  assert.equal(posts, 1);
  assert.equal(h.view().selected.id, 'created');
  assert.equal(h.clock.tasks.size, 1);
  h.controller.dispose();
});

test('unknown network submission outcome asks for history refresh instead of resubmission or fabricated success', async () => {
  let posts = 0;
  const h = harness(async () => {posts++;throw new TypeError('Network interrupted');});
  await h.controller.refresh();
  assert.equal(await h.controller.create('Une mission', 'super_agent'), false);
  assert.equal(posts, 1);
  assert.equal(h.view().selected, null);
  assert.equal(h.view().creating, false);
  assert.match(h.view().error, /résultat de l’envoi est inconnu/);
  h.controller.dispose();
});

test('late response for an older selected mission is aborted and ignored', async () => {
  const first = deferred();
  let firstSignal;
  const h = harness(async (path, init) => {
    if (path.endsWith('/first')) {firstSignal = init.signal;return first.promise;}
    return mission('second', 'succeeded');
  });
  await h.controller.refresh();
  const older = h.controller.select('first');
  await h.controller.select('second');
  assert.equal(firstSignal.aborted, true);
  first.resolve(mission('first', 'succeeded'));
  await older;
  assert.equal(h.view().selected.id, 'second');
  h.controller.dispose();
});

test('only active missions poll, every two seconds, and a final result stops polling', async () => {
  let calls = 0;
  const h = harness(async () => mission('active', ++calls === 1 ? 'running' : 'succeeded'));
  await h.controller.refresh();
  await h.controller.select('active');
  assert.equal(h.clock.tasks.size, 1);
  assert.equal([...h.clock.tasks.values()][0].delay, 2000);
  h.clock.run();await settle();
  assert.equal(h.view().selected.status, 'succeeded');
  assert.equal(h.view().selected.output, 'Résultat du modèle');
  assert.equal(h.clock.tasks.size, 0);
  assert.equal(calls, 2);
  assert.equal(activeMission(mission('done', 'cancelled')), false);
  h.controller.dispose();
});

test('cancel renders the server-confirmed cancel_requested state and polls until cancelled', async () => {
  let reads = 0;
  let cancellation;
  const h = harness(async (path, init) => {
    if (path.endsWith('/cancel')) {cancellation = init;return mission('active', 'cancel_requested');}
    return mission('active', ++reads === 1 ? 'running' : 'cancelled');
  });
  await h.controller.refresh();await h.controller.select('active');
  await h.controller.cancel();
  assert.equal(cancellation.method, 'POST');
  assert.equal(h.view().selected.status, 'cancel_requested');
  assert.equal(h.clock.tasks.size, 1);
  h.clock.run();await settle();
  assert.equal(h.view().selected.status, 'cancelled');
  assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});

for (const status of [401, 403, 404]) test(`mission access failure ${status} clears private data and stops polling`, async () => {
  let reads = 0;
  const h = harness(async () => {
    if (++reads === 1) return mission('private', 'running');
    throw new ApiError(status);
  });
  await h.controller.refresh();await h.controller.select('private');
  h.clock.run();await settle();
  assert.equal(h.view().selected, null);
  assert.deepEqual(h.view().missions, []);
  assert.equal(h.clock.tasks.size, 0);
  assert.match(h.view().error, /plus accès/);
  h.controller.dispose();
});

test('unmount aborts detail requests and prevents a late result or poll from repopulating a different account', async () => {
  const pending = deferred();
  let signal;
  const h = harness(async (_path, init) => {signal = init.signal;return pending.promise;});
  await h.controller.refresh();
  const reading = h.controller.select('private');
  h.controller.dispose();
  const before = h.updates.length;
  assert.equal(signal.aborted, true);
  pending.resolve(mission('private', 'succeeded'));
  await reading;
  assert.equal(h.updates.length, before);
  assert.equal(h.clock.tasks.size, 0);
});

test('queue saturation preserves a truthful failure and the server retry delay', async () => {
  const h = harness(async () => {throw new ApiError(429, 5);});
  await h.controller.refresh();
  assert.equal(await h.controller.create('Une mission', 'super_agent'), false);
  assert.match(h.view().error, /5 secondes/);
  assert.equal(h.view().selected, null);
  assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});


test('orchestration request stays within server mode, profile and context limits', () => {
  const request = missionRequest('Une mission courte', 'super_agent', 'orchestrated');
  assert.deepEqual(JSON.parse(request.body), {prompt: 'Une mission courte', agent_key: 'super_agent', execution_mode: 'orchestrated'});
  assert.throws(() => missionRequest('x'.repeat(1201), 'super_agent', 'orchestrated'));
  assert.throws(() => missionRequest('Texte', 'developer', 'orchestrated'));
  assert.throws(() => missionRequest('Texte', 'super_agent', 'arbitrary'));
});

test('orchestrated mission loads persisted steps and stops polling after completion', async () => {
  const steps = [{id: 'step1', position: 1, phase: 'plan', status: 'succeeded', output: 'Plan privé'}];
  const h = harness(async path => path.endsWith('/steps') ? {items: steps} : {...mission('flow', 'succeeded'), execution_mode: 'orchestrated'});
  await h.controller.refresh();await h.controller.select('flow');
  assert.deepEqual(h.view().steps, steps);
  assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});

test('late steps from an older mission cannot replace the newly selected mission', async () => {
  const late = deferred();
  let signal;
  const h = harness(async (path, init) => {
    if (path.endsWith('/old/steps')) {signal = init.signal;return late.promise;}
    return {...mission(path.includes('/old') ? 'old' : 'new', 'succeeded'), execution_mode: path.includes('/old') ? 'orchestrated' : 'single'};
  });
  await h.controller.refresh();
  const old = h.controller.select('old');await settle();
  await h.controller.select('new');
  assert.equal(signal.aborted, true);
  late.resolve({items: [{id: 'private-old-step'}]});await old;
  assert.equal(h.view().selected.id, 'new');assert.deepEqual(h.view().steps, []);
  h.controller.dispose();
});

test('loss of step access clears all private mission state', async () => {
  const h = harness(async path => {
    if (path.endsWith('/steps')) throw new ApiError(404);
    return {...mission('private', 'running'), execution_mode: 'orchestrated'};
  });
  await h.controller.refresh();await h.controller.select('private');
  assert.equal(h.view().selected, null);assert.deepEqual(h.view().steps, []);
  assert.deepEqual(h.view().missions, []);assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});

test('temporary step failure is explicit while active mission polling continues', async () => {
  const h = harness(async path => {
    if (path.endsWith('/steps')) throw new ApiError(503);
    return {...mission('active', 'running'), execution_mode: 'orchestrated'};
  });
  await h.controller.refresh();await h.controller.select('active');
  assert.equal(h.view().selected.id, 'active');assert.match(h.view().stepsError, /anciennes/);
  assert.equal(h.clock.tasks.size, 1);
  h.controller.dispose();
});


test('live events refresh committed details without simultaneous polling and stop at completion', async () => {
  let connection, state = 'running';
  const events = (id, signal, changed, status) => new Promise(resolve => {
    connection = {id, signal, changed};status('live');signal.addEventListener('abort', resolve, {once:true});
  });
  const h = harness(async () => mission('live', state), events);
  await h.controller.refresh();await h.controller.select('live');
  assert.equal(h.view().liveState, 'live');assert.equal(h.clock.tasks.size, 0);
  state = 'succeeded';await connection.changed();
  assert.equal(h.view().selected.status, 'succeeded');assert.equal(h.view().liveState, 'idle');
  assert.equal(connection.signal.aborted, true);assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});

test('stream failure switches to polling for this selection without reconnect loops', async () => {
  let fail, starts = 0;
  const events = () => {starts++;return new Promise((_resolve, reject) => {fail = reject;});};
  const h = harness(async () => mission('active', 'running'), events);
  await h.controller.refresh();await h.controller.select('active');
  fail(new Error('Disconnected'));await settle();
  assert.equal(h.view().liveState, 'polling');assert.equal(h.clock.tasks.size, 1);
  h.clock.run();await settle();
  assert.equal(starts, 1);assert.equal(h.clock.tasks.size, 1);
  h.controller.dispose();
});

test('stream access loss clears private state and a previous stream cannot update a new selection', async () => {
  const connections = [];
  const events = (id, signal, changed, status) => new Promise((_resolve, reject) => {
    connections.push({id, signal, changed, status, reject});status('live');
  });
  const h = harness(async path => mission(path.endsWith('/old') ? 'old' : 'new', 'running'), events);
  await h.controller.refresh();await h.controller.select('old');await h.controller.select('new');
  assert.equal(connections[0].signal.aborted, true);
  const requests = h.requests.length;
  await connections[0].changed();connections[0].status('reconnecting');
  assert.equal(h.requests.length, requests);assert.equal(h.view().selected.id, 'new');
  connections[1].reject(new ApiError(404));await settle();
  assert.equal(h.view().selected, null);assert.deepEqual(h.view().steps, []);
  assert.equal(h.view().liveState, 'idle');assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});


test('fallback polling respects Retry-After and recovers after a transient read failure', async () => {
  let reads = 0;
  const h = harness(async () => {
    if (++reads === 2) throw new ApiError(429, 12);
    return mission('active', reads === 1 ? 'running' : 'succeeded');
  });
  await h.controller.refresh();await h.controller.select('active');
  h.clock.run();await settle();
  assert.equal(h.clock.tasks.size, 1);
  assert.equal(h.clock.tasks.values().next().value.delay, 12000);
  h.clock.run();await settle();
  assert.equal(h.view().selected.status, 'succeeded');assert.equal(h.clock.tasks.size, 0);
  h.controller.dispose();
});


test('resume selects one linked continuation and loads reused steps without resubmitting its prompt', async () => {
  const source = {...mission('source', 'failed'), execution_mode:'orchestrated', error_code:'interrupted', resume_depth:0,workflow_signature:'a'.repeat(64), resume_of_id:null};
  const child = {...mission('child', 'succeeded'), execution_mode:'orchestrated', resume_depth:1, resume_of_id:'source'};
  const originalSteps = [{id:'original',position:1,status:'succeeded',phase:'plan',reused_from_step_id:null}];
  const copied = [{...originalSteps[0],id:'copy',reused_from_step_id:'original'}];
  let posts = 0;
  const pending = deferred();
  const h = harness(async (path, init) => {
    if (path.endsWith('/resume')) {posts++;assert.equal(init.method,'POST');assert.equal(init.body,undefined);return pending.promise;}
    if (path.endsWith('/source/steps')) return {items:originalSteps};
    if (path.endsWith('/child/steps')) return {items:copied};
    return path.endsWith('/source') ? source : child;
  });
  await h.controller.refresh();await h.controller.select('source');
  const first = h.controller.resume();
  assert.equal(await h.controller.resume(), false);assert.equal(h.view().resuming,true);
  pending.resolve(child);assert.equal(await first,true);
  assert.equal(posts,1);assert.equal(h.view().selected.id,'child');assert.deepEqual(h.view().steps,copied);
  assert.equal(h.view().resuming,false);assert.equal(h.clock.tasks.size,0);
  h.controller.dispose();
});

test('resume refuses cancelled missions, exhausted chains and missing checkpoints before POST', async () => {
  const original = {...mission('source','failed'), execution_mode:'orchestrated', error_code:'interrupted', resume_depth:0,workflow_signature:'a'.repeat(64)};
  const steps = [{id:'plan',status:'succeeded'}];
  assert.equal(resumableMission(original,steps),true);
  for (const candidate of [{...original,status:'cancelled'}, {...original,resume_depth:2}, {...original,execution_mode:'single'}]) {
    assert.equal(resumableMission(candidate,steps),false);
  }
  assert.equal(resumableMission(original,[]),false);
  const h = harness(async () => original);
  await h.controller.refresh();await h.controller.select('source');
  assert.equal(await h.controller.resume(),false);
  assert.equal(h.requests.filter(row=>row.init.method==='POST').length,0);
  h.controller.dispose();
});

test('late resume response cannot restore private data after unmount', async () => {
  const pending = deferred();let signal;
  const source = {...mission('source','failed'),execution_mode:'orchestrated',error_code:'interrupted',resume_depth:0,workflow_signature:'a'.repeat(64)};
  const h = harness(async (path, init) => {
    if (path.endsWith('/resume')) {signal=init.signal;return pending.promise;}
    return path.endsWith('/steps') ? {items:[{id:'p',status:'succeeded'}]} : source;
  });
  await h.controller.refresh();await h.controller.select('source');
  const resuming = h.controller.resume();h.controller.dispose();
  const before = h.updates.length;assert.equal(signal.aborted,true);
  pending.resolve({...mission('child'),resume_depth:1,resume_of_id:'source'});
  assert.equal(await resuming,false);assert.equal(h.updates.length,before);
});

test('citation checks distinguish quotes from unsupported references',()=>{
  const {checkCitations}=require(join(compilation,'citations.js'));
  const result=checkCitations('«bleu» [S1] «vert» [S1] [S2] fait [S1]',[{label:'S1',excerpt:'ciel bleu'}]);
  assert.match(result[0],/retrouv/);
  assert.match(result[1],/absente/);
  assert.match(result[2],/inconnue/);
  assert.match(result[3],/comparer/);
  const numbers = checkCitations('En 2025, 15 villes [S1]',[{label:'S1',excerpt:'2025, 150 villes'}]);
  assert.match(numbers[0],/absents.*15$/);
});
