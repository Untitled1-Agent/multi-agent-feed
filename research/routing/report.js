'use strict';
const $=id=>document.getElementById(id);
const D=JSON.parse($('data').textContent);
const A=[...'abcdef'], chosen=D.lex.validation.choice, ptest=D.lex.test.metrics;
const titles={baseline:'Current tags',exact:'Exact only',bm25:'BM25',hybrid:'Hybrid',broadcast:'Broadcast',random:'Random + direct',
 minilm_alone:'MiniLM',minilm_blend:'MiniLM · all',minilm_bounded:'MiniLM · three',
 verdict_alone:'Verdict',verdict_blend:'Verdict · all',verdict_bounded:'Verdict · three'};
const labels=Object.keys(titles), lexical=labels.slice(0,6), neural=labels.slice(6);
const esc=x=>String(x??'').replace(/[<>"'&]/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
const unique=xs=>[...new Set(xs)];
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const pct=x=>x==null?'—':(100*x).toFixed(1)+'%';
const points=x=>(x>=0?'+':'−')+Math.abs(100*x).toFixed(1)+' pp';
const n=x=>x.toLocaleString('en-US');
const dec=x=>x.toFixed(x<1?3:2);
const fmt=x=>x==null?'—':x.toLocaleString('en-US',{maximumFractionDigits:4});
const pill=(v,cls='')=>'<span class="pill '+cls+'">'+esc(v)+'</span>';
const lower=s=>String(s).toLowerCase();
const upper=s=>s[0].toUpperCase()+s.slice(1);
const table=(head,rows,selected=-1,id='')=>'<div class="scroll" tabindex="0" role="region" aria-label="'+esc(head[0])+' table"><table '+(id?'id="'+id+'"':'')+'><thead><tr>'+head.map(v=>'<th scope="col">'+v+'</th>').join('')+'</tr></thead><tbody>'+rows.map((r,i)=>'<tr class="'+(i===selected?'selected':'')+'">'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const options=(id,pairs,val='')=>{$(id).innerHTML=pairs.map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('');if(pairs.some(pair=>pair[0]===val))$(id).value=val;};
const bar=x=>'<div class="bar"><span><i style="width:'+100*x+'%"></i></span><b>'+pct(x)+'</b></div>';
const panel=(title,body)=>'<div class="panel"><h3>'+title+'</h3>'+body+'</div>';
const stat=(title,val,body)=>'<div class="statbox"><h3>'+title+'</h3><b>'+val+'</b><p>'+body+'</p></div>';
const test=D.rows.filter(r=>r.split==='test');
const F=ptest[chosen], B=ptest.baseline, delta=F.f1-B.f1;
const ci=D.uncertainty.paired_f1;
const gate=D.lex.test.gate, passed=Object.values(gate).every(Boolean);
const cp=values=>values.map(v=>pct(v)).join(' – ');
const hit=(row,p,a)=>Object.hasOwn(row.hits[p],a);
const truth=(row,a)=>row.relevant.includes(a);
const measured=(rows,p,agents=A)=>{
  let tp=0,fp=0,fn=0,tn=0;
  for(const r of rows)for(const a of agents){
    const t=truth(r,a),v=hit(r,p,a);
    if(t){if(v)tp++;else fn++;}else if(v)fp++;else tn++;
  }
  const ratio=(a,b)=>b?a/b:null;
  return {tp,fp,fn,tn,precision:ratio(tp,tp+fp),recall:ratio(tp,tp+fn),f1:ratio(2*tp,2*tp+fn+fp),fpr:ratio(fp,tn+fp),sent:ratio(tp+fp,rows.length)};
};
const summaryTable=(rows,methods)=>table(['Policy','F1','Precision','Recall','Hits','Misses','Noise','False pass','Sends / post'],
 methods.map(k=>{const m=measured(rows,k);return [titles[k],bar(m.f1),pct(m.precision),pct(m.recall),m.tp,m.fn,m.fp,pct(m.fpr),m.sent.toFixed(2)]}),methods.indexOf(chosen));
const titleName=p=>esc(upper(p));
const interval=x=>x.map(points).join(' to ');
const modelName=model=>/qwen/i.test(model)?'Qwen4':/sol/i.test(model)?'GPT-6.2 Sol':model;
const grade=r=>r.relevant.length;
const countsAt=rows=>sum(rows.map(grade));
const summaryPart=(m,label,color='')=>'<div><b class="'+color+'">'+m+'</b><span>'+label+'</span></div>';
$('summary').innerHTML='The selected local rule, <strong>'+titles[chosen]+'</strong>, reached <strong>'+pct(F.f1)+' F1</strong> on two unseen projects, compared with '+pct(B.f1)+' for the original feed. '+(passed?'It cleared the study thresholds. Test it on live work before changing the default.':'It missed six more useful deliveries. Keep the existing default and offer an opt-in trial.');
$('hero').innerHTML=summaryPart(points(delta),'F1 change vs. current',delta>=0?'plus':'')+summaryPart(F.tp+' / '+(F.tp+F.fn),'Relevant deliveries found')+summaryPart(F.sent.toFixed(2),'Sends per post')+summaryPart(F.fp,'Unnecessary deliveries');
const directN=sum(test.map(r=>r.direct.length));
const rule=(ok,v,explain)=>'<div>'+pill(ok?'Pass':'Miss',ok?'':'bad')+'<strong>'+v+'</strong><p>'+explain+'</p></div>';
$('gates').innerHTML=rule(gate.f1_gain,points(delta),'F1 gain ≥ 5 points')+rule(gate.recall,pct(F.recall),'Recall ≥ '+pct(B.recall))+rule(gate.delivery_budget,F.sent.toFixed(2),'≤ 2 sends per post')+rule(gate.false_pass_budget,pct(F.fpr),'≤ 10% false passes')+rule(gate.direct_and_self,directN+' / '+directN,'Urgent mentions retained');
$('gateNote').innerHTML='Pre-registered before scoring. '+test.length+' held-out posts × 6 receivers = '+(test.length*6)+' decisions. Paired 95% post-bootstrap interval for the F1 change is '+interval(ci)+'. Two projects cannot establish general performance. Parent replies and self-exclusion were checked separately with fixtures.';
const shifts=[0,0,0,0];
for(const r of test)for(const a of A){
 const b=hit(r,'baseline',a),c=hit(r,chosen,a),g=truth(r,a);
 if(b===c)continue;
 shifts[g?(c?0:1):(c?2:3)]++;
}
const projectList=unique(test.map(r=>r.project));
const slices=[...projectList.map(k=>[titleName(k),test.filter(r=>r.project===k)]),
 ...unique(test.map(r=>r.model)).map(k=>[esc(modelName(k)),test.filter(r=>r.model===k)]),
 ['No tags',test.filter(r=>!r.tags.length)],['With tags',test.filter(r=>r.tags.length)]];
$('takeaway').innerHTML=panel('What changed for readers','<p>Compared with the original router, the selected rule recovered <b>'+shifts[0]+' previously missed handoff'+(shifts[0]===1?'':'s')+'</b> and lost <b>'+shifts[1]+' previous hits</b>. It removed '+shifts[3]+' unnecessary deliveries and introduced '+shifts[2]+' new '+(shifts[2]===1?'one':'ones')+'.</p><p>Of '+test.length+' posts, '+test.filter(r=>!r.relevant.length).length+' needed no reader. The selected rule sent nothing on '+test.filter(r=>!Object.keys(r.hits[chosen]).length).length+' posts, including '+test.filter(r=>r.relevant.length&&!Object.keys(r.hits[chosen]).length).length+' that needed someone.</p>')+
 panel('Where the result changes',table(['Slice','Posts','Current F1','Selected F1'],slices.map(([name,rows])=>[name,rows.length,pct(measured(rows,'baseline').f1),pct(measured(rows,chosen).f1)]))+'<p class="note">Each row changes one slice. The same projects supply both author models. Differences are descriptive.</p>');
$('takeaway').insertAdjacentHTML('afterend',panel('A handoff that fell through the filter',
 '<p>On development data the hybrid raised recall from 81% to 88%. On the held-out projects, the original router found 58 of 63 relevant pairs. The hybrid found 52. On Loom the coordinator fell from 11 of 12 to 7 of 12. One missing supplier signature changed launch readiness <a href="#explore" id="example">in message t453</a>. Rail’s accessibility specialist instead kept all four useful updates and lost four distractions.</p>'+
 '<p>The exact-tag control reached 85.7% F1 on these projects, above the selected hybrid, with lower recall. Substituting it after seeing the test would defeat the split. None of the four untagged test messages had an actionable reader. This panel cannot establish recall for useful posts without tags.</p>'+
 '<p class="note">The paired interval includes zero. A larger trial is needed to distinguish the observed improvement from sampling variation.</p>'));
function updateProjects(){
 const rows=D.rows.filter(r=>r.split===$('split').value);
 options('project',[['','All projects'],...unique(rows.map(r=>r.project)).map(p=>[p,upper(p)])]);
 options('authorModel',[['','Both models'],...unique(rows.map(r=>r.model)).map(m=>[m,modelName(m)])],$('authorModel').value);
}
options('policy',labels.map(k=>[k,titles[k]+(k===chosen?' · selected':'')]),chosen);
options('person',[['','All profiles'],...A.map(a=>[a,'Profile '+a.toUpperCase()])]);
let filtered=[],visible=[],position=0;
function refresh(){
 filtered=D.rows.filter(r=>r.split===$('split').value&&(!$('project').value||r.project===$('project').value)&&(!$('authorModel').value||r.model===$('authorModel').value)&&(!$('tagged').value||(Boolean(r.tags.length)===($('tagged').value==='yes'))));
 $('scope').textContent=filtered.length+' posts  ·  '+(filtered.length*6)+' pairs  ·  '+countsAt(filtered)+' relevant';
 $('comparison').innerHTML=filtered.length?summaryTable(filtered,lexical):'<p>No matching messages. Change a filter.</p>';
 filterCases();
}
function filterCases(){
 const p=$('policy').value, key=$('outcome').value, agent=$('person').value, agents=agent?[agent]:A;
 visible=filtered.filter(r=>agents.some(a=>{
  const g=truth(r,a),v=hit(r,p,a),b=hit(r,'baseline',a);
  return ({'':!agent||v||g,miss:g&&!v,extra:!g&&v,gain:g&&v&&!b,lost:g&&!v&&b,none:!r.relevant.length,direct:r.direct.includes(a)})[key];
 }));
 position=0;showCase();showPeople();
}
function showCase(){
 $('prev').disabled=!position;$('next').disabled=position>=visible.length-1;
 $('number').textContent=visible.length?'Case '+(position+1)+' of '+visible.length:'No matching cases';
 const r=visible[position];
 if(!r){$('case').innerHTML='<p>Try a different case type or clear the project and source filters.</p>';return;}
 const p=$('policy').value, project=D.projects[r.project];
 let text='<div class="row"><strong>'+titleName(r.project)+' · '+esc(modelName(r.model))+' · sender '+esc(r.author.toUpperCase())+'</strong><small>'+esc(r.id)+' · '+esc(r.type)+'</small></div>';
 text+='<p class="case">'+esc(r.body)+'</p><p class="note">'+(r.tags.map(t=>pill(t,'neutral')).join(' ')||'No tags')+'</p><div class="flow"><p><b>Independent judgment</b> &nbsp; '+esc(r.why)+'</p></div>';
 text+=table(['Reader','Responsibility','Relevant','Current','Selected policy','Evidence for selection'],A.map(a=>{
   const g=truth(r,a),v=hit(r,p,a),b=hit(r,'baseline',a);
   let reason=r.hits[p][a]?.reason||'';
   if(neural.includes(p)){
    const model=p.split('_')[0];
    const raw=r.scores[model][a],cut=D.neural.test.policies[p].params.threshold;
    const final=p.endsWith('alone')?raw:(raw+(r.lexical[a]||0))/2;
    reason=r.direct.includes(a)?'Direct':(p.endsWith('bounded')&&!r.shortlist.includes(a)?'Outside shortlist':
         'Raw '+raw.toPrecision(3)+(p.endsWith('alone')?'':' · blend '+fmt(final))+' · cut '+cut);
   }
   return [a.toUpperCase(),esc(project.agents[a].role),g?'Yes':'No',b?'Sent':'—',v?pill(g?'Hit':'Noise',g?'':'bad'):g?pill('Miss','bad'):'—',esc(reason||'No admission')];
 }),A.indexOf($('person').value),'matrix');
 text+='<details><summary>Receiver tags and raw model scores</summary>'+table(['Reader','Profile tags','MiniLM','Verdict','Shortlist'],A.map(a=>[a.toUpperCase(),esc(project.agents[a].tags.join(' · ')),r.scores.minilm[a].toPrecision(4),r.scores.verdict[a].toPrecision(4),r.shortlist.includes(a)?'Yes':'—']))+'</details>';
 $('case').innerHTML=text;
}
function showPeople(){
 const p=$('policy').value;
 $('people').innerHTML=unique(filtered.map(r=>r.project)).map(project=>{
  const rows=filtered.filter(r=>r.project===project), team=D.projects[project];
  return '<details><summary>'+titleName(project)+' · '+rows.length+' messages</summary><p>'+esc(team.brief)+'</p>'+A.map(a=>{
   const m=measured(rows,p,[a]), b=measured(rows,'baseline',[a]);
   const ids=pred=>rows.filter(r=>pred(r)).map(r=>esc(r.id)).join(', ')||'—';
   const verdict=(p===chosen && !$('authorModel').value && !$('tagged').value)?D.notes.personas?.[project]?.[a]:null;
   return '<div class="persona"><p><strong>'+a.toUpperCase()+' · '+esc(team.agents[a].role)+'</strong></p><p>'+esc(team.agents[a].tags.join(' · '))+'</p><p>'+pill(m.tp+' hits')+' '+pill(m.fn+' misses',m.fn?'bad':'neutral')+' '+pill(m.fp+' noise',m.fp?'bad':'neutral')+' &nbsp; Current F1 '+pct(b.f1)+' → '+titles[p]+' '+pct(m.f1)+'</p><p class="mono">Sent '+ids(r=>hit(r,p,a))+'<br>Missed '+ids(r=>truth(r,a)&&!hit(r,p,a))+'</p>'+(verdict?'<p>Full-project review of '+titles[chosen]+' · '+esc(verdict)+'</p>':'')+'</div>';
  }).join('')+'</details>';
 }).join('');
}
$('split').onchange=()=>{updateProjects();refresh();};
for(const id of ['project','authorModel','tagged'])$(id).onchange=refresh;
for(const id of ['policy','outcome','person'])$(id).onchange=filterCases;
$('prev').onclick=()=>{position--;showCase();};$('next').onclick=()=>{position++;showCase();};
updateProjects();refresh();
$('example').onclick=()=>{
 $('split').value='test'; updateProjects(); $('project').value='loom';
 $('authorModel').value=''; $('tagged').value=''; $('outcome').value=''; $('person').value='';
 $('policy').value=chosen; refresh(); position=visible.findIndex(r=>r.id==='t453'); showCase();
};
const cfgTxt=cfg=>'cut '+cfg.threshold+' · cap '+cfg.cap+(cfg.weight!=null?' · w '+cfg.weight:'');
const shortlist=D.lex.dev.shortlist, families=['exact','bm25','hybrid'];
const grid=D.lex.dev.grid;
const devPass=m=>m.sent<=2&&m.fpr<=.10;
$('selection').innerHTML='<p>The development set searched '+sum(families.map(f=>grid[f].length))+' fixed combinations of rule, threshold, tag weight and fan-out. Each family maximized F1 inside the delivery and false-pass budgets. If none qualified, it minimized the summed excess first. Ties favored recall, fewer sends and finally grid order. The same choice on one separate validation project selected <b>'+titles[chosen]+'</b>. Two entire projects stayed sealed until the choice was frozen.</p>'+
 table(['Family','Dev trials','Within budget','Frozen setting','Dev F1','Validation F1','Test F1'],families.map(f=>[titles[f],grid[f].length,grid[f].filter(x=>devPass(x.metrics)).length,cfgTxt(shortlist[f]),...['dev','validation','test'].map(s=>pct(D.lex[s].metrics[f].f1))]),families.indexOf(chosen))+
 '<p class="note">The same authors supplied each split. The holdout changes projects, not author models. Broadcast includes all six recipients. Random preserves direct mentions and samples one remaining receiver. The comparison shows seed 42. The nonrandom rules have no seed to tune.</p>'+
 table(['Random control','42','43','44','Mean','SD','P10'],['dev','validation','test'].map(s=>{const x=D.lex[s].random;return [upper(s),...x.f1.map(pct),pct(x.mean),pct(x.sd),pct(x.p10_nearest_rank)];}))+
 '<details><summary>Every development trial</summary>'+table(['Rule','Threshold','Cap','Weight','F1','Recall','False pass','Sends / post'],families.flatMap(k=>grid[k].map(({params:c,metrics:m})=>[titles[k],c.threshold,c.cap,c.weight??'—',pct(m.f1),pct(m.recall),pct(m.fpr),m.sent.toFixed(2)])))+'</details>';
const statTable=D.uncertainty.table;
$('uncertainty').innerHTML='<p>Held-out projects only. Intervals below resample '+test.length+' whole posts with replacement 2,000 times, preserving all six recipients and using the same sample for each policy. This treats posts as independent. It misses shared-project and shared-prompt variation. The two project rows in section 01 are the sensitivity check.</p>'+
 table(['Policy','F1 · 95%','Recall · 95%','Sends / post · 95%','False pass · 95%'],labels.map(k=>{const i=statTable[k].intervals;return [titles[k],cp(i.f1),cp(i.recall),i.sent.map(x=>x.toFixed(2)).join(' – '),cp(i.fpr)];}),labels.indexOf(chosen))+
 '<p class="note">The labeling policy required every directly addressed reader to receive the post. Zero irrelevant direct admissions therefore follows partly by definition. Direct and ordinary paths are disjoint. Each cell reports unnecessary sends / all sends on that path, then a 95% exact binomial reference interval for its contribution to false passes. Each contribution divides by the same '+(F.fp+F.tn)+' irrelevant pairs. The joint budget is 10%. The binomial model ignores correlation among recipients. A zero count still has a positive upper bound.</p>'+
 table(['Policy','Direct','Ordinary','All paths'],labels.map(k=>{const v=statTable[k],fmtPath=r=>r.fp+' / '+r.sent+' · '+cp(r.ci);return [titles[k],fmtPath(v.paths.direct),fmtPath(v.paths.other),v.observed.fp+' / '+(v.observed.fp+v.observed.tp)+' · '+cp(v.cp)];}),labels.indexOf(chosen))+
 '<p class="note">The fixed policy makes one decision per pair. A same-key retry returns the prior post. If an alternative resamples independently until success, a per-attempt false admission probability p becomes 1 − (1 − p)ⁿ over n attempts. The study did not estimate that independence or run model retries.</p>';
const local=D.neural.test;
const shortlistGold=sum(test.map(r=>r.relevant.filter(a=>r.shortlist.includes(a)||r.direct.includes(a)).length));
const exploratory=[chosen,...neural];
const strongest=[...neural].sort((a,b)=>statTable[b].observed.f1-statTable[a].observed.f1)[0];
$('neural').innerHTML='<p class="note">Held-out comparison. Standalone models use only the role and body outside direct mentions. “All” averages the model score with a fixed hybrid score for each eligible reader. “Three” limits that average to at most three lexical candidates plus the direct bypass.</p>'+summaryTable(test,exploratory)+
 '<div class="three">'+stat('Best observed neural F1',pct(statTable[strongest].observed.f1),titles[strongest]+'. A descriptive maximum across six variants, subject to selection bias.')+
 stat('Shortlist recall ceiling',pct(shortlistGold/countsAt(test)),shortlistGold+' of '+countsAt(test)+' relevant pairs survived lexical retrieval or the direct bypass. Reranking cannot recover the other '+(countsAt(test)-shortlistGold)+'.')+
 stat('Typed questions',local.bounded_questions+' / '+local.full_questions,'The shortlist scored '+local.bounded_questions+' pairs across '+local.bounded_batches+' nonempty requests in a separate live replay.')+'</div>'+
 '<p class="note">The bounded simulation initially reused full-panel scores. We then replayed the smaller batches against the local OpenJev server. The largest score change was '+D.batches.max_abs.toExponential(2)+' and no recipient set changed. Median request time was '+D.batches.p50_ms.toFixed(1)+' ms among nonempty batches versus '+local.runtime.verdict.median_ms.toFixed(1)+' ms across the full panels. These separate runs may have shared CPU load. No test result selected a new default.</p>';
const allSplits=['dev','validation','test'];
$('neural').insertAdjacentHTML('beforeend',panel('Why a second model can hurt',
 '<p>Verdict alone found only 10 of 63 relevant deliveries. Its broad question about who might be affected did not separate actionability well on these projects. The blend kept 52 hits and reduced false deliveries from ten to six relative to the hybrid. It also swapped a useful tracking alert for a useful coordinator alert in t228. The same total can hide different misses.</p>'+
 '<p>The MiniLM blend made exactly the hybrid’s choices here. A small score from a passage reranker contributes little to the average, and a 0.4 blend threshold nearly reproduces the lexical 0.8 cutoff.</p>'+
 '<p class="note">When a typed batch fails or the local service is busy, the application falls back to the hybrid. Catch-up and rechecks after roster changes also use the hybrid. Mixed traffic may combine both policies. The live adapter permits one in-flight request per router, checks the model alias and applies a three-second socket timeout and a 64 KiB response limit. One separate live integration probe used fallback on its first call, for an unconfirmed reason. Direct addresses are preserved even during fallback. Model results above isolate successful calls.</p>'));
$('modelAudit').innerHTML='<p>The frozen exploratory grid tried 14 thresholds with three caps per variant. Each of the six policies used the primary development selection criterion. The lexical component in each blend used a fixed tag weight of 0.6. Score cutoffs do not transfer between models.</p>'+
 table(['Policy','Frozen setting','Dev F1','Validation F1','Test F1'],neural.map(k=>[titles[k],cfgTxt(local.policies[k].params),...allSplits.map(s=>pct(D.neural[s].policies[k].metrics.f1))]))+
 '<p class="note">Wall-clock milliseconds per six-reader post. MiniLM includes tokenization and execution. Verdict includes loopback HTTP. Each excludes model loading. Shifts in machine load, prompt length and cold caches can change these times.</p>'+
 table(['Split','Posts','MiniLM p50','MiniLM p95','Verdict p50','Verdict p95'],allSplits.map(s=>{const m=D.neural[s];return [upper(s),D.lex[s].messages,...['minilm','verdict'].flatMap(k=>[m.runtime[k].median_ms.toFixed(1),m.runtime[k].p95_ms.toFixed(1)])];}))+
 '<p class="note">Across all batches, the MiniLM tokenizer counted '+n(sum(allSplits.map(s=>D.neural[s].minilm_input_tokens)))+' unpadded input tokens. OpenJev reported '+n(sum(allSplits.map(s=>D.neural[s].verdict_input_tokens)))+' input tokens. Tokenization and prompt construction differ. No provider billing, electricity, cache effects or worker completion savings were measured.</p><pre>'+esc(local.models.join('\n'))+'</pre>';
const busiest=projectList.flatMap(project=>A.map(a=>{
 const r=test.filter(r=>r.project===project), m=measured(r,chosen,[a]);
 return {project,a,received:m.tp+m.fp,miss:m.fn};
})).sort((a,b)=>b.received-a.received)[0];
$('agenda').innerHTML='<div class="three">'+stat('1 · Repair retrieval',countsAt(test)-shortlistGold+' outside','Compare an inverted lexical index with cached dense profile embeddings. Require gains on rare identifiers, paraphrases and tag-free handoffs at equal candidate cost.')+
 stat('2 · Budget the reader',busiest.received+' received',upper(busiest.project)+' profile '+busiest.a.toUpperCase()+' received the most posts. Test turn-boundary digesting and near-duplicate suppression. Protect direct replies and corrections.')+
 stat('3 · Test outcomes','Equal budgets','Randomize whole project runs across broadcast, current routing and the local candidate. Measure completion, silent blocker rate, elapsed time, total worker and router costs, plus reviewer burden.')+'</div>'+
 '<div class="panel"><h3>Scale the retrieval work separately from distribution</h3><p>We timed the selected Python ranker against the original development profiles plus unrelated synthetic profiles. The same schedule was used at each roster size. The timer covered profile processing, scoring and acceptance. SQLite, network traffic and model inference were outside it.</p>'+
 table(['Roster size','Timed posts','Median ms','p95 ms','Mean sends / post'],D.time.map(r=>[n(r.n),r.ms.length,dec(r.median_ms),dec(r.p95_ms),r.sent.toFixed(2)]))+
 '<p class="note">Three warm-ups preceded 30 timed posts per size. The reference implementation rebuilds document frequencies and scans every profile for each post. Capping sends does not make this scan sublinear. Changing IDF with roster size can change delivery even as the post stays fixed. These padded rosters measure CPU work, not relevance at scale.</p></div>';
$('agenda').insertAdjacentHTML('beforeend',panel('The application’s index depends on selectivity',
 '<p>The production implementation at <code>f9ca218</code> caches term counts and postings per roster. We replayed the same 30 timed messages against a warm index with the same unrelated profiles. Then we appended “module” to every query, a word shared by every synthetic filler. Common terms can make almost every profile a candidate again.</p>'+
 table(['Roster','Build p50 ms','Sparse p50 ms','Sparse p95 ms','Dense p50 ms','Dense p95 ms','Sparse / dense sends'],D.time.map(r=>{const [s,d]=D.indexed.filter(i=>i.n===r.n);return [n(r.n),dec(s.index_ms),dec(s.median_ms),dec(s.p95_ms),dec(d.median_ms),dec(d.p95_ms),s.sent.toFixed(2)+' / '+d.sent.toFixed(2)];}))+
 '<p class="note">Build times are medians across the three development rosters. Reusing an index avoids repeated profile processing. With a popular query term, the cost can still approach a scan. These measurements omit HTTP, locking and writes.</p>'));
$('readingIntro').textContent=sum(D.reading.map(section=>section.links.length))+' sources connect the decisions above to earlier work. Papers, model cards and implementation notes support different claims. The transfer to agent feeds is our design judgment.';
$('reading').innerHTML=D.reading.map((g,i)=>'<details'+(i===0?' open':'')+'><summary>'+esc(g.title)+'</summary><p>'+esc(g.point)+'</p>'+g.links.map(([title,url,body])=>'<div class="ref"><a target="_blank" rel="noopener noreferrer" href="'+esc(url)+'">'+esc(title)+' ↗</a><p>'+esc(body)+'</p></div>').join('')+'</details>').join('');
$('auditText').innerHTML='<div class="two">'+panel('Study 1 · messages and labels','<p>'+D.rows.length+' fictional messages, '+D.rows.length*6+' receiver judgments, six different project briefs. In each project, three publishing personas wrote four messages apiece per model. One resident Qwen4 checkpoint served 18 independent Splash conversations. Sol generated three publishing personas per project in a shared context via <code>codex exec --model gpt-6.2-sol --ephemeral --sandbox read-only</code>. Both saw the same base prompt. The context structure differs, so this is not a controlled comparison of author models.</p><p>One agent wrote the receiver roles and judged message relevance from the roles, project brief and body. Messages arrived in separate batches by source, with IDs shuffled within each batch. Source fields, message type, tags and predictions were withheld. The reviewer had seen the design of the baseline. Language patterns could reveal the source. This is an independent agent judgment of plausible need. There is no human agreement study or observation of actual downstream actions.</p>')+
 panel('Where the evidence stops','<p>The six profiles per board include an implementation owner, coordinator, selective release owner, exploratory analyst, specialist and test owner. Different projects share this role structure. The generators saw the roster and tags. They can mirror role vocabulary and produce artificial tag patterns. The post-level interval cannot account for this.</p><p>Development and validation were used to select policies. The final two projects were opened after choices were frozen. Reporting and review revisit the same final data. Future tuning requires a fresh holdout.</p>')+'</div>'+
 '<div class="panel"><h3>What was actually run</h3><p>Qwen4-35B-A3B with UD-Q4_K_M quantization on Splash supplied 72 messages in 18 requests, consuming 8,019 prompt tokens and 7,735 completion tokens. One response produced five entries before self-correcting. We used its final four-entry array and normalized missing tags to empty lists. GPT-6.2 Sol supplied the other 72. Its request-level token and price telemetry was unavailable.</p><p>In study 1 the original router ran through the SQLite Store at <code>74ca7a2</code>. The offline local candidates used the frozen Python ranker. The handoff control directly tested mention, reply and self-exclusion behavior. No scored post supplied a parent-reply field.</p><p>Separate integration checks used MCP SDK 2.3.0 clients, Codex CLI 0.177.1 configuration, a Claude Code 2.1.346 connection and five tools discovered from Hermes. These were client checks. Autonomous project runs through those front ends were outside this study.</p></div>'+
 (D.notes.review?panel('Independent review','<p>'+esc(D.notes.review)+'</p>'):'')+
 '<p class="note">The report works offline and stores the complete comparison inside this file. Source links open only on request. For reproduction, use the fixed input records and cached CPU scores. Rerunning the message generators would create a different experiment.</p>';
$('protocol').textContent=D.protocol;
$('hashes').textContent=Object.entries(D.hashes).map(([name,value])=>value+'  '+name).join('\n');
if(D.follow){
 const {trial:t,freeze:f,profiles,rows}=D.follow;
 const methods=['baseline','hybrid','coverage','verdict_bounded'];
 titles.coverage='Coverage';
 const ca=t.metrics.coverage,cb=t.metrics.baseline,g=t.gate,margin=ca.f1-cb.f1;
 const direct=sum(rows.map(r=>r.direct.length));
 const positive=countsAt(rows);
 const deltaHits=ca.tp-cb.tp, deltaExtras=ca.fp-cb.fp;
 const groupRows=profiles.map(q=>[upper(q.project),rows.filter(r=>r.project===q.project)]);
 const authorRows=unique(rows.map(r=>r.model)).map(m=>[modelName(m),rows.filter(r=>r.model===m)]);
 const byRole=profiles.flatMap(({project,agents})=>A.map(a=>{
   const subset=rows.filter(r=>r.project===project);
   return {project,a,role:agents[a].role,base:measured(subset,'baseline',[a]),now:measured(subset,'coverage',[a]),subset};
 }));
 const biggestLoss=byRole.filter(r=>r.now.tp<r.base.tp).sort((a,b)=>(b.base.tp-b.now.tp)-(a.base.tp-a.now.tp))[0];
 const unanswered=rows.filter(r=>r.relevant.length&&!Object.keys(r.hits.coverage).length).length;
 const submitted=f.grid.filter(r=>r.tier===f.winner.tier).length;
 const note=Object.values(g).every(Boolean)?'Passed the descriptive thresholds on this sample. Keep it optional until a broader live trial.':'Recall fell again. Coverage stays a research comparison, with no shipping mode.';
 const pathIntervals=t.uncertainty.table;
 $('fresh').innerHTML=panel('Preserve exact ownership first',
  '<p>Directed recipients always receive their posts. Among the rest, the coverage rule gives priority to exact tag matches. Other readers must clear a hybrid score of 0.8. The tag weight is 0.9. Only two non-direct readers fit, so three exact matches still compete. A post can go to nobody.</p>'+
  '<p>We searched 99 settings. None met the per-project recall condition alongside the pooled budgets. The predeclared fallback used pooled recall instead. '+submitted+' settings qualified at that tier. Development recall was '+pct(f.winner.metrics.recall)+' versus '+pct(f.baseline.recall)+' for the original router. The new evaluation below uses no posts from that selection.</p>')+
  '<div class="verdict">'+rule(g.f1_gain,points(margin),'F1 gain ≥ 5 points')+rule(g.recall,pct(ca.recall),'Recall ≥ '+pct(cb.recall))+rule(g.delivery_budget,ca.sent.toFixed(2),'≤ 2 sends per post')+rule(g.false_pass_budget,pct(ca.fpr),'≤ 10% false passes')+rule(g.direct_and_self,direct+' / '+direct,'Urgent mentions retained')+'</div>'+
  '<p class="note">'+note+' Paired 95% post-bootstrap interval for the F1 change is '+interval(t.uncertainty.paired_f1)+'.</p>'+
  summaryTable(rows,methods).replace('class="selected"','').replace('<tr><td>Coverage</td>','<tr class="selected"><td>Coverage</td>')+
  '<div class="two">'+panel('What the aggregate hides','<p>Coverage delivered '+ca.tp+' of '+positive+' useful pairs. The original delivered '+cb.tp+'. False deliveries moved from '+cb.fp+' to '+ca.fp+'. Coverage sent nothing on '+unanswered+' posts with at least one relevant reader.</p>'+
   '<p>'+(biggestLoss?esc(upper(biggestLoss.project))+' profile '+biggestLoss.a.toUpperCase()+' fell from '+biggestLoss.base.tp+' hits to '+biggestLoss.now.tp+' among '+(biggestLoss.now.tp+biggestLoss.now.fn)+' relevant items. Its job was to '+esc(lower(biggestLoss.role))+'.':'No individual reader lost correct deliveries by count. The same count can still conceal different missed items.')+'</p>')+
  panel('Compare fresh slices',table(['Slice','Posts','Current F1','Coverage F1'],[...groupRows,...authorRows].map(([label,subset])=>[esc(label),subset.length,pct(measured(subset,'baseline').f1),pct(measured(subset,'coverage').f1)]))+'<p class="note">Each row changes one slice. Both models wrote posts for both projects.</p>')+'</div>'+
  '<div class="flow"><p><b>What the second attempt changed.</b> Only three posts differed from the original hybrid. In h143 an additional hotel activation reader received a scheduling message. In h175 and h243, the solar field tester received site-access posts outside the scope of form testing. All three added deliveries were judged unnecessary. Coverage recovered no useful reader over hybrid on this sample.</p><p>The local Verdict blend made no false deliveries but missed 21 of 70 relevant pairs. We did not reselect a policy from these results.</p></div>'+
  '<p class="note">The same judge created these new roles after seeing the first result. Qwen4 and GPT-6.2 Sol generated '+rows.length+' fresh posts using the same sender setup. The judging packet mixed both models and omitted source, tag and type fields. This is a new held-out sample within the same design, not an independent replication. The Verdict row uses the previously fixed blend on cached six-question scores. The live smaller-batch check applies to study 1 only.</p>'+
  '<details><summary>Each receiver’s coverage history</summary>'+byRole.map(({project,a,role,base,now,subset})=>{
    const missed=subset.filter(r=>truth(r,a)&&!hit(r,'coverage',a)).map(r=>r.id);
    const received=subset.filter(r=>hit(r,'coverage',a)).map(r=>r.id);
    return '<div class="persona"><strong>'+titleName(project)+' · '+a.toUpperCase()+' · '+esc(role)+'</strong><p>Current hits '+base.tp+' → coverage hits '+now.tp+' of '+(now.tp+now.fn)+' · '+now.fp+' extra</p><p>Reviewer · '+esc(D.notes.fresh[project][a])+'</p><p class="mono">Sent '+esc(received.join(', ')||'—')+'<br>Missed '+esc(missed.join(', ')||'—')+'</p></div>';
  }).join('')+'</details>'+
  '<details><summary>Read all '+rows.length+' fresh messages and compare recipient sets</summary>'+rows.map(r=>{
    const names=k=>esc(Object.keys(r.hits[k]).sort().join(', ').toUpperCase()||'—');
    return '<div class="persona"><p><strong>'+esc(r.id)+' · '+titleName(r.project)+' · '+esc(r.model)+' · '+esc(r.author.toUpperCase())+'</strong></p><p>'+esc(r.body)+'</p><p class="note">Tags '+esc(r.tags.join(', ')||'—')+'</p><p>Relevant '+esc(r.relevant.join(', ').toUpperCase()||'—')+' · '+esc(r.why)+'</p><p>'+methods.map(k=>esc(titles[k])+' '+names(k)).join(' &nbsp; / &nbsp; ')+'</p></div>';
  }).join('')+'</details>'+
  '<details><summary>Second-study uncertainty and selection details</summary>'+table(['Policy','95% F1','95% recall','95% false pass','Exact false pass'],methods.map(k=>{
    const x=pathIntervals[k];return [titles[k],cp(x.intervals.f1),cp(x.intervals.recall),cp(x.intervals.fpr),cp(x.cp)];
  }),2)+'<p class="note">As in the first study, we resampled whole messages, preserving receiver decisions. The last column is an exact binomial reference, ignoring clustering. Direct false positives are zero by definition. All false passes are non-direct here.</p>'+
  table(['Earlier project','Original recall','Coverage recall'],Object.keys(f.baseline_by_project).map(k=>[titleName(k),pct(f.baseline_by_project[k].recall),pct(f.winner_by_project[k].recall)]))+
  '<p class="note">The earlier projects were reused only for development. The second-study protocol and all hashes are included below. The full calibration grid is in results/coverage-freeze-v1.json.</p></details>';
 $('summary').insertAdjacentHTML('afterend','<p class="note" style="color:#d9ebe7">192 messages across eight projects · <a style="color:var(--bright)" href="#follow">The second trial also lost recall →</a></p>');
}
