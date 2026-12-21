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
const compilation = mkdtempSync(join(temporaryRoot, 'nexus-audit-tests-'));
execFileSync(process.execPath, [
  join(frontend, 'node_modules/typescript/bin/tsc'), join(frontend, 'src/audit.ts'),
  '--target', 'ES2022', '--lib', 'ES2022,DOM', '--module', 'CommonJS',
  '--skipLibCheck', '--outDir', compilation,
]);
writeFileSync(join(compilation, 'package.json'), '{"type":"commonjs"}');
const require = createRequire(import.meta.url);
const {AuditFeed, auditQuery, emptyAuditFilters} = require(join(compilation, 'audit.js'));
const {ApiError} = require(join(compilation, 'api.js'));

after(() => {
  assert.equal(dirname(compilation), temporaryRoot);
  assert.ok(compilation.startsWith(join(temporaryRoot, 'nexus-audit-tests-')));
  rmSync(compilation, {recursive: true, force: true});
});

const event = id => ({id, action: 'organization.create', outcome: 'success'});
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((resolvePromise, rejectPromise) => { resolve = resolvePromise; reject = rejectPromise; });
  return {promise, resolve, reject};
};

test('queries preserve opaque cursors and normalize date offsets to UTC', () => {
  const query = new URLSearchParams(auditQuery({
    ...emptyAuditFilters(), action: 'organization.member.role_change', outcome: 'denied',
    actorId: '  123e4567-e89b-12d3-a456-426614174000  ',
    since: '2026-11-25T10:30:00+01:00', until: '2026-11-25T12:30:00Z',
  }, 'signed+/=?&cursor'));
  assert.equal(query.get('cursor'), 'signed+/=?&cursor');
  assert.equal(query.get('since'), '2026-11-25T09:30:00.000Z');
  assert.equal(query.get('until'), '2026-11-25T12:30:00.000Z');
  assert.equal(query.get('actor_id'), '123e4567-e89b-12d3-a456-426614174000');
  assert.equal(query.get('page_size'), '25');
  assert.equal(query.get('outcome'), 'denied');
});

test('invalid or reversed date ranges are rejected before a network request', async () => {
  let requests = 0;
  const updates = [];
  const feed = new AuditFeed(async () => { requests++; }, view => updates.push(view));
  await feed.load('/organizations/a/audit-events', {...emptyAuditFilters(), since: 'invalid'});
  assert.equal(requests, 0);
  assert.match(updates.at(-1).error, /date/);
  assert.throws(() => auditQuery({...emptyAuditFilters(), since: '2026-11-26', until: '2026-11-25'}), /début/);
});

test('switching organisations aborts and ignores a late previous-tenant response', async () => {
  const requests = [];
  const updates = [];
  const feed = new AuditFeed((path, init) => {
    const pending = deferred();
    requests.push({path, signal: init.signal, ...pending});
    return pending.promise;
  }, view => updates.push(view));
  const older = feed.load('/organizations/first/audit-events', emptyAuditFilters());
  const newer = feed.load('/organizations/second/audit-events', emptyAuditFilters());
  assert.equal(requests[0].signal.aborted, true);
  requests[1].resolve({items: [event('second-event')], next_cursor: null});
  await newer;
  requests[0].resolve({items: [event('first-event')], next_cursor: 'old-page'});
  await older;
  assert.deepEqual(updates.at(-1).items.map(item => item.id), ['second-event']);
  assert.ok(updates.every(view => view.items.every(item => item.id !== 'first-event')));
});

test('applying another filter clears old rows and never reuses its cursor', async () => {
  let calls = 0;
  const pending = deferred();
  const updates = [];
  const feed = new AuditFeed(async () => ++calls === 1
    ? {items: [event('old')], next_cursor: 'first-cursor'} : pending.promise,
  view => updates.push(view));
  await feed.load('/organizations/a/audit-events', emptyAuditFilters());
  const filtered = {...emptyAuditFilters(), outcome: 'denied'};
  const loading = feed.load('/organizations/a/audit-events', filtered);
  assert.deepEqual(updates.at(-1).items, []);
  assert.equal(updates.at(-1).nextCursor, null);
  pending.resolve({items: [event('filtered')], next_cursor: null});
  await loading;
  await feed.load('/organizations/a/audit-events', emptyAuditFilters(), 'first-cursor');
  assert.equal(calls, 2);
  assert.deepEqual(updates.at(-1).items, []);
  assert.match(updates.at(-1).error, /filtres/);
});

test('loading another page appends unique events within the same filter set', async () => {
  const paths = [];
  const updates = [];
  const feed = new AuditFeed(async path => {
    paths.push(path);
    return paths.length === 1
      ? {items: [event('first')], next_cursor: 'next-cursor'}
      : {items: [event('first'), event('second')], next_cursor: null};
  }, view => updates.push(view));
  const filters = {...emptyAuditFilters(), action: 'organization.create'};
  await feed.load('/organizations/a/audit-events', filters);
  await feed.load('/organizations/a/audit-events', filters, 'next-cursor');
  assert.deepEqual(updates.at(-1).items.map(item => item.id), ['first', 'second']);
  assert.equal(new URLSearchParams(paths[1].split('?')[1]).get('action'), 'organization.create');
  assert.equal(new URLSearchParams(paths[1].split('?')[1]).get('cursor'), 'next-cursor');
  assert.equal(updates.at(-1).nextCursor, null);
});

for (const status of [403, 404]) test(`revoked access ${status} clears existing rows and pagination`, async () => {
  let calls = 0;
  const updates = [];
  const feed = new AuditFeed(async () => {
    if (++calls === 1) return {items: [event('previously-visible')], next_cursor: 'next-cursor'};
    throw new ApiError(status);
  }, view => updates.push(view));
  await feed.load('/organizations/a/audit-events', emptyAuditFilters());
  await feed.load('/organizations/a/audit-events', emptyAuditFilters(), 'next-cursor');
  assert.deepEqual(updates.at(-1).items, []);
  assert.equal(updates.at(-1).nextCursor, null);
  assert.match(updates.at(-1).error, /plus accès/);
});

test('unmount aborts the request and prevents updates after a late response', async () => {
  const pending = deferred();
  let signal;
  const updates = [];
  const feed = new AuditFeed(async (_path, init) => { signal = init.signal; return pending.promise; }, view => updates.push(view));
  const loading = feed.load('/auth/audit-events', emptyAuditFilters());
  feed.dispose();
  const before = updates.length;
  pending.resolve({items: [event('late')], next_cursor: null});
  await loading;
  assert.equal(signal.aborted, true);
  assert.equal(updates.length, before);
});
