// Zero-copy task adapter. Use only a scratch directory created for this invocation.
import { readFileSync, mkdirSync, existsSync, writeFileSync, symlinkSync, chmodSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';

const [phase, root, source, docs] = process.argv.slice(2);
assert(['prepare','grade'].includes(phase) && root && source);
const path=resolve(root);
const entry=resolve(source,'packages/eval-lab/src/tasks/cpython-contradiction-audit/index.ts');
function hash(file) { return createHash('sha256').update(readFileSync(file)).digest('hex'); }
assert.equal(hash(entry),'7bcdc1c5e45473276c41ef6d49f75c009703647f2ca3dc4f841a533a949ec6ad');
assert.equal(hash(resolve(source,'packages/eval-lab/src/sandbox.ts')),'cb8b1d433160095be3c93e01e035e32d4b9137aedd79abae4d62089b04bafb47');
const {cpythonContradictionAuditTask: task}=await import(pathToFileURL(entry).href);
const workDir=join(path,'public-workspace');
const hiddenDir=join(path,'sealed');
const write=(file,data)=>writeFileSync(join(path,file),JSON.stringify(data,null,2)+'\n',{flag:'wx'});
if (phase==='prepare') {
    assert(docs && existsSync(resolve(docs,'library')));
    mkdirSync(path,{mode:0o700});
    const options={datasetDir:resolve(docs),maxFiles:"64"};
    const run=await task.prepare({seed:41743,n:8,options,workDir,hiddenDir});
    chmodSync(hiddenDir,0o000);
    const meta={task:task.id,seed:run.seed,n:run.n,maxFiles:64,workspace:run.fixtureSha256};
    write('fixture.json',meta);
    console.log(meta);
} else {
    const locked=JSON.parse(readFileSync(join(path,'sealed-reports.json'),'utf8'));
    const arms=['A','B','C','F'];
    const artifactDir=join(path,'artifact');
    const corpus=join(workDir,'corpus');
    for (const arm of arms) {
        const input=join(path,arm+'.json');
        assert.equal(hash(input),locked[arm]);
        const dir=join(artifactDir,arm);
        mkdirSync(dir,{recursive:true});
        symlinkSync(corpus,join(dir,'corpus'),'dir');
        writeFileSync(join(dir,'audit_report.json'),readFileSync(input),{flag:'wx'});
    }
    const result={};
    for (const arm of arms) {
        const local = join(artifactDir,arm);
        result[arm]={publicCheck:await task.publicCheck({artifactDir:local})};
    }
    chmodSync(hiddenDir,0o700);
    try {
        for (const arm of arms) {
            const report=await task.grade({artifactDir:join(artifactDir,arm),hiddenDir});
            result[arm].metrics=report.customMetrics;
            result[arm].passed=report.passed;
            result[arm].score=report.score;
        }
        const truth=JSON.parse(readFileSync(join(hiddenDir,'truth.json'),'utf8'));
        const counts = {intra:0,cross:0};
        for (const entry of truth.contradictions) counts[entry.kind==='intra_file'?'intra':'cross']++;
        write('grades.json',{counts,result});
    } finally { chmodSync(hiddenDir,0o000); }
}
