import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {after,test} from 'node:test';
import {fileURLToPath} from 'node:url';
const frontend=fileURLToPath(new URL('../',import.meta.url));
const root=resolve(tmpdir()),directory=mkdtempSync(join(root,'nexus-history-tests-'));
execFileSync(process.execPath,[join(frontend,'node_modules/typescript/bin/tsc'),join(frontend,'src/missionHistoryClient.ts'),
 '--target','ES2022','--lib','ES2022,DOM','--module','CommonJS','--strict','--skipLibCheck','--outDir',directory]);
writeFileSync(join(directory,'package.json'),'{"type":"commonjs"}');
const require=createRequire(import.meta.url),{MissionHistoryController,emptyHistoryFilters,historyQuery}=require(join(directory,'missionHistoryClient.js'));
const {ApiError}=require(join(directory,'api.js'));
after(()=>{assert.equal(dirname(directory),root);assert.ok(directory.startsWith(join(root,'nexus-history-tests-')));rmSync(directory,{recursive:true,force:true});});
const item=id=>({id,status:'succeeded',agent_key:'super_agent',execution_mode:'single',prompt_excerpt:'Résumé '+id,
 error_code:null,resume_of_id:null,resume_depth:0,created_at:'2026-12-13T00:00:00Z',updated_at:'2026-12-13T00:00:00Z'});
const page=(ids,cursor=null)=>({items:ids.map(item),next_cursor:cursor,measured_at:'2026-12-13T00:00:00Z'});
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};}
function harness(api){const views=[];return {views,controller:new MissionHistoryController(api,value=>views.push(value)),view:()=>views.at(-1)};}

test('history queries validate filters and date bounds without embedding private contents',()=>{
 const filters={...emptyHistoryFilters(),state:'failed',agent_key:'developer',since:'2026-12-13T01:00:00+01:00'};
 const query=new URLSearchParams(historyQuery(filters,'opaque.cursor'));
 assert.equal(query.get('since'),'2026-12-13T00:00:00.000Z');assert.equal(query.get('cursor'),'opaque.cursor');
 assert.equal(query.get('state'),'failed');assert.equal(query.get('limit'),'25');
 assert.throws(()=>historyQuery({...filters,state:'shell'}));
 assert.throws(()=>historyQuery({...filters,since:'invalid'}));
 assert.throws(()=>historyQuery({...filters,until:'2026-12-12T00:00:00Z'}));
});

test('keyset pages deduplicate rows and a new filter discards the old cursor',async()=>{
 const requests=[];const h=harness(async path=>{requests.push(path);return requests.length===1?page(['a','b'],'next'):requests.length===2?page(['b','c']):page(['filtered']);});
 await h.controller.refresh();await h.controller.more();assert.deepEqual(h.view().items.map(row=>row.id),['a','b','c']);
 await h.controller.refresh({...emptyHistoryFilters(),state:'failed'});
 assert.deepEqual(h.view().items.map(row=>row.id),['filtered']);assert.equal(h.view().nextCursor,null);
 assert.match(requests[1],/cursor=next/);assert.doesNotMatch(requests[2],/cursor=/);
});

test('a late response from an earlier filter cannot replace current results',async()=>{
 const old=deferred();let signal,calls=0;
 const h=harness(async(path,init)=>{if(++calls===1){signal=init.signal;return old.promise;}return page(['current']);});
 const first=h.controller.refresh();await h.controller.refresh({...emptyHistoryFilters(),agent_key:'developer'});
 assert.equal(signal.aborted,true);old.resolve(page(['stale'],'bad'));await first;
 assert.deepEqual(h.view().items.map(row=>row.id),['current']);
});

test('a transient next-page failure retains rows and cursor for an explicit retry',async()=>{
 let calls=0;const h=harness(async()=>{calls++;if(calls===2)throw new ApiError(503,'unavailable');return calls===1?page(['a'],'next'):page(['b']);});
 await h.controller.refresh();await h.controller.more();assert.equal(h.view().nextCursor,'next');assert.deepEqual(h.view().items.map(row=>row.id),['a']);
 assert.ok(h.view().error);await h.controller.more();assert.deepEqual(h.view().items.map(row=>row.id),['a','b']);assert.equal(h.view().error,'');
});

for(const status of [401,403,404])test(`loss of history access ${status} clears rows and cursors`,async()=>{
 let calls=0;const h=harness(async()=>{if(++calls===1)return page(['private'],'next');throw new ApiError(status,'denied');});
 await h.controller.refresh();await h.controller.more();assert.deepEqual(h.view().items,[]);assert.equal(h.view().nextCursor,null);
 await h.controller.more();assert.equal(calls,2);
});

test('disposal aborts a pending request and prevents private data from reappearing',async()=>{
 const pending=deferred();let signal;const h=harness(async(path,init)=>{signal=init.signal;return pending.promise;});
 const loading=h.controller.refresh();h.controller.dispose();const count=h.views.length;
 pending.resolve(page(['private']));await loading;assert.equal(signal.aborted,true);assert.equal(h.views.length,count);
});

test('invalid or stalled cursors stop pagination until an explicit refresh',async()=>{
 let calls=0;const h=harness(async()=>{if(++calls===1)return page(['a'],'same');return page(['b'],'same');});
 await h.controller.refresh();await h.controller.more();assert.equal(h.view().nextCursor,null);assert.ok(h.view().error);
 const invalid=harness(async path=>{if(path.includes('cursor='))throw new ApiError(422,'invalid');return page(['a'],'old');});
 await invalid.controller.refresh();await invalid.controller.more();assert.equal(invalid.view().nextCursor,null);assert.equal(invalid.view().items.length,1);
});

test('browser memory is capped at 500 summaries and never preloads full mission results',async()=>{
 let calls=0;const h=harness(async()=>{const start=calls++*25;return page(Array.from({length:25},(_,i)=>String(start+i)),'cursor-'+calls);});
 await h.controller.refresh();for(let i=0;i<30;i++)await h.controller.more();
 assert.equal(h.view().items.length,500);assert.equal(h.view().capped,true);assert.equal(calls,20);
 assert.ok(h.view().items.every(row=>!('output' in row)&&!('context_sources' in row)));
});
