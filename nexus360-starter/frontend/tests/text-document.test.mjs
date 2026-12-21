import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {after,test} from 'node:test';
import {fileURLToPath} from 'node:url';
const frontend=fileURLToPath(new URL('../',import.meta.url));
const root=resolve(tmpdir()),directory=mkdtempSync(join(root,'nexus-document-tests-'));
execFileSync(process.execPath,[join(frontend,'node_modules/typescript/bin/tsc'),join(frontend,'src/textDocument.ts'),
 '--target','ES2022','--lib','ES2022,DOM','--module','CommonJS','--strict','--skipLibCheck','--outDir',directory]);
writeFileSync(join(directory,'package.json'),'{"type":"commonjs"}');
const require=createRequire(import.meta.url),{readTextDocument}=require(join(directory,'textDocument.js'));
after(()=>{assert.equal(dirname(directory),root);assert.ok(directory.startsWith(join(root,'nexus-document-tests-')));rmSync(directory,{recursive:true,force:true});});
const signal=()=>new AbortController().signal;
function file(text,name='repere.md'){const bytes=new TextEncoder().encode(text);return {name,size:bytes.length,arrayBuffer:async()=>bytes.buffer};}
test('normalizes UTF-8 BOM and Windows line endings without interpreting Markdown',async()=>{
 const result=await readTextDocument(file('\ufeff# Repere\r\n<script>texte seulement</script>\r\n'),signal());
 assert.deepEqual(result,{filename:'repere.md',content:'# Repere\n<script>texte seulement</script>'});
});
for(const name of ['../test.txt','D:\\test.txt','.env','test.pdf','test.txt\n'])test(`rejects unsupported filename ${JSON.stringify(name)}`,async()=>{
 await assert.rejects(readTextDocument(file('text',name),signal()));
});
test('rejects invalid UTF-8, binary controls, empty and oversized documents',async()=>{
 await assert.rejects(readTextDocument({name:'file.txt',size:1,arrayBuffer:async()=>new Uint8Array([255]).buffer},signal()));
 for(const text of ['\x00binary','\x1bterminal','  ','x'.repeat(12001),'😀'.repeat(12001)])await assert.rejects(readTextDocument(file(text),signal()));
});
test('checks size before reading and accepts Unicode at the exact byte limit',async()=>{
 let read=false;await assert.rejects(readTextDocument({name:'file.txt',size:48001,arrayBuffer:async()=>{read=true;return new ArrayBuffer(0);}},signal()));
 assert.equal(read,false);assert.equal(Array.from((await readTextDocument(file('😀'.repeat(12000)),signal())).content).length,12000);
});
test('account disposal prevents a late file read from being submitted',async()=>{
 const controller=new AbortController();let complete;
 const pending=readTextDocument({name:'file.txt',size:1,arrayBuffer:()=>new Promise(resolve=>{complete=resolve;})},controller.signal);
 controller.abort();complete(new TextEncoder().encode('text').buffer);
 await assert.rejects(pending,error=>error.name==='AbortError');
});
