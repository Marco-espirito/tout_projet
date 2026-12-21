import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {createRequire} from 'node:module';
import {after,test} from 'node:test';
import {fileURLToPath} from 'node:url';
const frontend=fileURLToPath(new URL('../',import.meta.url));
const root=resolve(tmpdir()),directory=mkdtempSync(join(root,'nexus-passage-tests-'));
execFileSync(process.execPath,[join(frontend,'node_modules/typescript/bin/tsc'),join(frontend,'src/sourcePassage.ts'),
 '--target','ES2022','--lib','ES2022,DOM','--module','CommonJS','--strict','--skipLibCheck','--outDir',directory]);
writeFileSync(join(directory,'package.json'),'{"type":"commonjs"}');
const require=createRequire(import.meta.url),{passageLabel}=require(join(directory,'sourcePassage.js'));
after(()=>{assert.equal(dirname(directory),root);assert.ok(directory.startsWith(join(root,'nexus-passage-tests-')));rmSync(directory,{recursive:true,force:true});});
test('positions become human-readable without shifting the stored slice',()=>{
 assert.equal(passageLabel({excerpt_version:'lexical-window-v1',excerpt_start:350,excerpt_end:700,excerpt_total_chars:900}),
 'Passage : caractères 351 à 700 sur 900');
});
test('legacy sources have no invented offsets',()=>{
 for(const source of [{},{excerpt_start:null},{excerpt_version:'future',excerpt_start:0,excerpt_end:100,excerpt_total_chars:100}])
  assert.equal(passageLabel(source),'Extrait historique · position non enregistrée');
});
test('invalid ranges are not displayed as verified source locations',()=>{
 for(const values of [[-1,100,100],[0,200,100],[0,0,100],[0,1.5,100]])
  assert.equal(passageLabel({excerpt_version:'lexical-window-v1',excerpt_start:values[0],excerpt_end:values[1],excerpt_total_chars:values[2]}),
   'Extrait historique · position non enregistrée');
});
