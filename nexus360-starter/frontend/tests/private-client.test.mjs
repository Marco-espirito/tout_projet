import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {after,test} from 'node:test';
import {fileURLToPath} from 'node:url';

const frontend=fileURLToPath(new URL('../',import.meta.url));
const root=resolve(tmpdir()), directory=mkdtempSync(join(root,'nexus-private-tests-'));
execFileSync(process.execPath,[join(frontend,'node_modules/typescript/bin/tsc'),join(frontend,'src/privateClient.ts'),
  '--target','ES2022','--lib','ES2022,DOM','--module','CommonJS','--strict','--skipLibCheck','--outDir',directory]);
writeFileSync(join(directory,'package.json'),'{"type":"commonjs"}');
const require=createRequire(import.meta.url);
const {PrivateClient}=require(join(directory,'privateClient.js'));
const {ApiError}=require(join(directory,'api.js'));
after(()=>{assert.equal(dirname(directory),root);assert.ok(directory.startsWith(join(root,'nexus-private-tests-')));rmSync(directory,{recursive:true,force:true});});

function deferred(){let resolve;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};}

test('duplicate approval clicks issue only one request',async()=>{
  const pending=deferred(),states=[],values=[];let calls=0;
  const client=new PrivateClient(async()=>{calls++;return pending.promise;},value=>states.push(value),()=>{},()=>{});
  const first=client.request('/tools/actions/example/approve',{},value=>values.push(value));
  assert.equal(await client.request('/tools/actions/example/approve',{},()=>{}),false);
  pending.resolve({status:'executed'});assert.equal(await first,true);
  assert.equal(calls,1);assert.deepEqual(states,[true,false]);assert.equal(values.length,1);
});

test('switching account or selection aborts and discards late private results',async()=>{
  const pending=deferred();let signal;const values=[];
  const client=new PrivateClient(async(path,init)=>{signal=init.signal;return pending.promise;},()=>{},()=>{},()=>{});
  const result=client.request('/memory/notes/private',{},value=>values.push(value));
  client.dispose();assert.equal(signal.aborted,true);pending.resolve({content:'private'});
  assert.equal(await result,false);assert.deepEqual(values,[]);
  assert.equal(await client.request('/memory/notes',{},()=>{}),false);
});

for(const status of [401,403,404])test(`private error ${status} clears visible records`,async()=>{
  let cleared=0;const errors=[];
  const client=new PrivateClient(async()=>{throw new ApiError(status,'ignored');},()=>{},error=>errors.push(error),()=>cleared++);
  assert.equal(await client.request('/tools/actions/private',{},()=>assert.fail()),false);
  assert.equal(cleared,1);assert.match(errors.at(-1),/Accès refusé/);
});

test('network uncertainty never presents an approval as completed',async()=>{
  let completed=false;const errors=[];
  const client=new PrivateClient(async()=>{throw new Error('network');},()=>{},error=>errors.push(error),()=>{});
  assert.equal(await client.request('/approve',{},()=>{completed=true;}),false);
  assert.equal(completed,false);assert.match(errors.at(-1),/non confirmée/);
});

test('filter disposal discards a late combined overview after the replacement has loaded',async()=>{
  const first=deferred(),second=deferred(),values=[];
  const old=new PrivateClient(async()=>{},()=>{},()=>{},()=>{});
  const pending=old.perform(()=>Promise.all([first.promise,second.promise]),value=>values.push(value));
  first.resolve({count:9});old.dispose();
  const current=new PrivateClient(async()=>{},()=>{},()=>{},()=>{});
  await current.perform(async()=>[{count:1},{items:[]}],value=>values.push(value));
  second.resolve({items:['old-filter']});assert.equal(await pending,false);
  assert.deepEqual(values,[[{count:1},{items:[]}]]);
});

test('access failure in one combined read clears all previous private summaries',async()=>{
  let clear=0;const values=[];
  const client=new PrivateClient(async()=>{},()=>{},()=>{},()=>clear++);
  assert.equal(await client.perform(()=>Promise.all([Promise.resolve({count:8}),Promise.reject(new ApiError(403,'denied'))]),
    value=>values.push(value)),false);
  assert.equal(clear,1);assert.deepEqual(values,[]);
});
