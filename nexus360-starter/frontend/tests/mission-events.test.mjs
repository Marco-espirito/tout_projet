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
const compilation = mkdtempSync(join(temporaryRoot, 'nexus-event-tests-'));
execFileSync(process.execPath, [join(frontend, 'node_modules/typescript/bin/tsc'),
  join(frontend, 'src/missionEvents.ts'), '--target', 'ES2022', '--lib', 'ES2022,DOM',
  '--module', 'CommonJS', '--strict', '--skipLibCheck', '--outDir', compilation]);
writeFileSync(join(compilation, 'package.json'), '{"type":"commonjs"}');
const require = createRequire(import.meta.url);
const {SseDecoder, missionWatcher} = require(join(compilation, 'missionEvents.js'));
const {ApiError} = require(join(compilation, 'api.js'));
after(() => {
  assert.equal(dirname(compilation), temporaryRoot);
  assert.ok(compilation.startsWith(join(temporaryRoot, 'nexus-event-tests-')));
  rmSync(compilation, {recursive:true, force:true});
});

const revision = letter => letter.repeat(64);
const frame = (letter = 'a', status = 'running', id = 'mission') =>
  `id: ${revision(letter)}\nevent: mission\ndata: ${JSON.stringify({mission_id:id,status})}\n\n`;
const streamed = text => new Response(text, {headers:{'Content-Type':'text/event-stream; charset=utf-8'}});
const noWait = async () => {};

test('decoder handles split CRLF, comments and multiline data without unbounded buffers', () => {
  const decoder = new SseDecoder();
  assert.deepEqual(decoder.push(': heartbeat\r'), []);
  assert.deepEqual(decoder.push('\n\r\nevent: mission\r\nid: a\r\ndata: first\r'), []);
  assert.deepEqual(decoder.push('\ndata: second\r\n\r\n'), [{event:'mission',id:'a',data:'first\nsecond'}]);
  assert.throws(() => decoder.push('x'.repeat(8193)), /buffer/);
});

test('watcher resumes with Last-Event-ID and deduplicates replayed states', async () => {
  const requests = [], statuses = [];
  let changes = 0;
  const watch = missionWatcher(async (path, init) => {
    requests.push({path,init});
    return streamed(requests.length === 1 ? frame() + 'event: renew\ndata: {}\n\n'
      : frame() + frame('b', 'succeeded'));
  }, noWait);
  await watch('mission', new AbortController().signal, async () => {changes++;}, value => statuses.push(value));
  assert.equal(changes, 2);assert.equal(requests.length, 2);
  assert.equal(requests[1].init.headers['Last-Event-ID'], revision('a'));
  assert.ok(statuses.includes('live') && statuses.includes('reconnecting'));
  assert.equal(requests[1].init.signal.aborted, true);
});

test('reauthentication control reconnects through the authorized transport', async () => {
  let opens = 0, changes = 0;
  const watch = missionWatcher(async () => streamed(++opens === 1
    ? 'event: reauthenticate\ndata: {"status":401}\n\n' : frame('a', 'succeeded')), noWait);
  await watch('mission', new AbortController().signal, async () => {changes++;}, () => {});
  assert.equal(opens, 2);assert.equal(changes, 1);
});

test('network failures retry only three times before returning to the controller', async () => {
  let opens = 0;
  const delays = [];
  const watch = missionWatcher(async () => {opens++;throw new Error('Offline');}, async ms => {delays.push(ms);});
  await assert.rejects(watch('mission', new AbortController().signal, async () => {}, () => {}));
  assert.equal(opens, 3);assert.deepEqual(delays, [1000,2000]);
});

test('a stream that repeatedly closes with duplicate events cannot retry forever', async () => {
  let opens = 0, changes = 0;
  const watch = missionWatcher(async () => {opens++;return streamed(frame());}, noWait);
  await assert.rejects(watch('mission', new AbortController().signal, async () => {changes++;}, () => {}));
  assert.equal(opens, 3);assert.equal(changes, 1);
});

test('repeated immediate renewal controls cannot reopen forever without progress', async () => {
  for (const event of ['renew', 'reauthenticate']) {
    let opens = 0;
    const watch = missionWatcher(async () => {opens++;return streamed(`event: ${event}\ndata: {}\n\n`);}, noWait);
    await assert.rejects(watch('mission', new AbortController().signal, async () => {}, () => {}));
    assert.equal(opens, 3);
  }
});

for (const status of [401,403,404,429]) test(`HTTP ${status} is returned without network retry`, async () => {
  let opens = 0;
  const watch = missionWatcher(async () => {opens++;throw new ApiError(status);}, noWait);
  await assert.rejects(watch('mission', new AbortController().signal, async () => {}, () => {}), error => error.status === status);
  assert.equal(opens, 1);
});

test('wrong mission and oversized frames cannot trigger detail reads', async () => {
  for (const text of [frame('a','running','other'), 'x'.repeat(9000),
      'event: mission\nid: bad\ndata: {}\n\n']) {
    let changes = 0;
    const watch = missionWatcher(async () => streamed(text), noWait);
    await assert.rejects(watch('mission', new AbortController().signal, async () => {changes++;}, () => {}));
    assert.equal(changes, 0);
  }
});

test('split bytes and heartbeat-only chunks are decoded incrementally', async () => {
  const bytes = new TextEncoder().encode(': battement régulier\n\n' + frame('a','succeeded'));
  const watch = missionWatcher(async () => new Response(new ReadableStream({
    start(controller) {for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));controller.close();},
  }), {headers:{'Content-Type':'text/event-stream'}}), noWait);
  let changes = 0;
  await watch('mission', new AbortController().signal, async () => {changes++;}, () => {});
  assert.equal(changes, 1);
});

test('aborting a live reader stops requests and releases the connection', async () => {
  const abort = new AbortController();
  let connected;
  const opened = new Promise(resolve => {connected = resolve;});
  let opens = 0;
  const watch = missionWatcher(async (_path, init) => {
    opens++;
    return new Response(new ReadableStream({start(controller) {
      init.signal.addEventListener('abort', () => controller.error(new DOMException('Aborted','AbortError')), {once:true});
    }}), {headers:{'Content-Type':'text/event-stream'}});
  }, noWait);
  const following = watch('mission', abort.signal, async () => {}, state => {if (state === 'live') connected();});
  await opened;abort.abort();await following;
  assert.equal(opens, 1);
});
