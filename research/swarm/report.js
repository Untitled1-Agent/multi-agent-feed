const $=id=>document.getElementById(id);
const set=(id,html)=>$(id).innerHTML=html;
const text=(id,line)=>$(id).textContent=line;
const value=id=>$(id).value;
const esc=text=>String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pct=(x,d=1)=>Number.isFinite(x)?(100*x).toFixed(d)+'%':'—';
const point=x=>(x>0?'+':'')+(100*x).toFixed(1);
const ratio=(x,n)=>x+'/'+n+' · '+pct(x/n);
const ci=arr=>arr?arr.map(x=>point(x)).join(' to '):'One project';
const opt=(k,v)=>'<option value="'+esc(k)+'">'+esc(v)+'</option>';
const table=(cols,rows,highlight=[])=>'<div class="scroll" tabindex="0"><table><thead><tr>'+cols.map(c=>'<th scope="col">'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr class="'+(highlight.includes(r[0])?'em':'')+'">'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const bar=(label,score,n,cl='')=>'<div class="row"><span>'+esc(label)+'</span><div class="track"><i class="'+cl+'" style="width:'+100*score/n+'%"></i></div><strong>'+score+' / '+n+'</strong></div>';
const sum=(list,field)=>list.reduce((s,r)=>s+Number(r[field]),0);
const num=x=>x.toLocaleString('en-US');
const rate=(a,b)=>a>=b?pct(a/b-1)+' higher':pct(1-a/b)+' lower';
const tags=(text,ok)=>'<span class="pill '+(ok?'yes':'no')+'">'+esc(text)+'</span>';
function bind(ids,fn){ids.split(' ').forEach(id=>$(id).addEventListener('change',fn));fn()}
const sizes=[5,15,50,100],methods={A:'A · Pull',B4:'B4 · Newest four',C:'C · Nudge',Ball:'B∞ · Full board',digest:'Digest · Follow-up'};
const methodCodes=Object.keys(methods);
const main=data.main;
const rows=main.rows.concat(data.digest.rows);
const work=(size,arm,alignment='')=>rows.filter(r=>(!size||r.size===Number(size))&&r.arm===arm&&(!alignment||r.aligned===(alignment==='yes')));
const solved=(size,arm)=>sum(work(size,arm),'grounded');
const ids=size=>work(size,'A').map(r=>r.id);
const single=(agent,mode)=>rows.find(r=>r.id===agent&&r.arm===mode);
const sizeOpts=sizes.map(n=>opt(n,n+' agents')).join('');
for(const id of ['size','funnel-size','cost-size'])set(id,opt('','All 170 agents')+sizeOpts);
set('room',sizeOpts);
$('room').value='100';
set('mode',methodCodes.map(k=>opt(k,methods[k])).join(''));
$('mode').value='C';
function hero(n){
  set('scale',sizes.map(k=>'<button type="button" class="'+(k===n?'active':'')+'" aria-pressed="'+(k===n)+'" data-k="'+k+'">'+k+'</button>').join(''));
  document.querySelectorAll('#scale button').forEach(b=>b.onclick=()=>{hero(+b.dataset.k);document.querySelector('#scale [data-k="'+b.dataset.k+'"]').focus({preventScroll:true})});
  const agents=ids(n);
  set('hero',methodCodes.map((k,j)=>{
    const dots=agents.map(agent=>'<span class="'+(single(agent,k).grounded?'hit ':'')+['blue','grey','orange','','light'][j]+'"></span>').join('');
    return '<div class="tally"><div class="line"><span>'+methods[k]+'</span><strong>'+solved(n,k)+' / '+n+'</strong></div><div class="dots" aria-hidden="true" style="grid-template-columns:repeat('+Math.min(n,25)+',minmax(0,1fr))">'+dots+'</div></div>';
  }).join(''));
}
hero(100);
const total=work(0,'C').length;
const opens=work(0,'C').filter(r=>r.choice==='OPEN').length;
const sources=work(0,'C').filter(r=>r.scheduled).length;
const top4=sum(work(0,'digest'),'visible');
const budgeted=solved(0,'B4'),nudged=solved(0,'C'),automatic=solved(0,'digest');
const alerts=sum(work(0,'C'),'deliveries'),broadcast=sum(work(0,'B4'),'deliveries');
text('lead','All 170 readers declined a generic inbox nudge. In a separate follow-up the host displayed up to four ranked messages automatically. Readers then solved '+automatic+' of 170 checks, compared with '+budgeted+' using the latest four.');
function card(label,n,detail){
  return '<div class="card"><small>'+esc(label)+'</small><div class="metric">'+esc(n)+'</div><p>'+esc(detail)+'</p></div>';
}
set('cards',card('Published correctly',sum(Object.values(main.publication),'correct')+' / '+total,'Each authored line had to match the independently computed export exactly.')+card('Fewer deliveries',pct(1-alerts/broadcast),num(alerts)+' actual queue entries compared with '+num(broadcast)+' full broadcast copies.')+card('Nudge opened',opens+' / '+sum(work(0,'C'),'due'),'Model choices after the deliberate wait. Acknowledgements reflect presentation to the reader.'));
bind('size imports',()=>{
  const results=methodCodes.map(k=>{
    const subset=work(value('size'),k,value('imports')),n=subset.length;
    return [methods[k],ratio(sum(subset,'grounded'),n),sum(subset,'visible'),sum(subset,'correct'),sum(subset,'abstained'),n-sum(subset,'valid'),sum(subset,'reads')];
  });
  set('outcome-table',table(['Path','Grounded','Saw source','Right verdict','Unknown','Invalid answers','Reads'],results,[methods.C])+
      '<p class="fine">A right verdict alone can be a guess. Each row gives the selected group’s totals. An observation can appear once per receiving agent. Missing or invalid responses earn zero.</p>');
});
const gate=main.gate;
if(!gate.passed)$('gate').classList.add('warm');
set('gate','<h3>Registered decision · '+(gate.passed?'passed':'failed')+'</h3><p>Across 170 roles, C scored '+nudged+' grounded successes against '+budgeted+' for B4 and '+solved(0,'A')+' for A. The C minus B4 difference was '+point((nudged-budgeted)/total)+' points. C used '+pct(alerts/broadcast)+' of broadcast deliveries.</p><div class="legend" style="justify-content:flex-start;margin-top:12px">'+Object.entries(gate.criteria).map(([k,v])=>tags(({complete:'All scheduled',broadcast_gain:'Gain ≥10 points',lower_positive:'Lower bound >0',pull_margin:'Within 5 of pull or better',delivery_budget:'At most half the deliveries'})[k]+' · '+(v?'pass':'fail'),v)).join('')+'</div>');
const diffRows=[];
for(const n of [0,...sizes])for(const code of ['B4','A','Ball']){
  const denominator=n||total;
  const interval=n?data.diagnostics[n].paired[code].ci:gate.intervals[code];
  diffRows.push([n||'All',methods[code],point((solved(n,'C')-solved(n,code))/denominator),ci(interval)]);
}
set('differences',table(['Size','C minus','Δ points','95% interval'],diffRows));
function fillAgents(){
  const n=+value('room');
  const agents=ids(n);
  set('agent',agents.map(a=>opt(a,a)).join(''));
  const missed=agents.find(a=>!single(a,'C').grounded&&single(a,'digest').grounded);
  if(missed)$('agent').value=missed;
}
$('room').addEventListener('change',fillAgents);
fillAgents();
bind('room agent mode',()=>{
  const n=+value('room'),agent=value('agent'),mode=value('mode');
  const r=single(agent,mode),w=data.profiles[agent],board=data.boards[n];
  const producer=data.profiles[r.source];
  set('questions','<h3>'+esc(agent)+'</h3><pre>'+esc(w.pull)+'</pre><pre>'+esc(w.hint)+'</pre>');
  const post=Object.values(board.posts).find(p=>p.author===producer.id);
  const module=(name,file,code)=>'<div><small>'+esc(name)+'</small><h3>'+esc(file)+'</h3><pre>'+esc(code)+'</pre></div>';
  set('module','<div class="trace">'+module('Other agent · exported',producer.files[0],producer.producer)+'<div class="arrow" aria-hidden="true">→</div>'+module('This agent · checks',w.files[0],w.consumer)+'</div>'+
    '<p class="sub">Source post <code>'+esc(post?.body||'None')+'</code> · shared import '+(r.aligned?'present':'absent')+' · expected <code>'+esc(r.expected)+'</code></p>');
  const action={A:r.choice||'Invalid',C:r.due?(r.choice||'Invalid'):'No nudge',digest:'Automatic read',B4:'Latest four',Ball:'All peer posts'}[mode];
  set('decision','<div class="line"><h3>'+esc(methods[mode])+'</h3>'+tags(r.grounded?'Grounded success':'No grounded success',r.grounded)+'</div><p>Action <b>'+esc(action)+'</b> · answer <b>'+esc(r.answer||'Invalid')+'</b> · '+r.reads+' observations</p>');
  const item=(i,note)=>{
    const p=board.posts[i];
    return '<div class="post"><span>#'+i+'</span><code class="'+(p.author===r.source?'good':'')+'">'+esc(p.body)+'</code><span class="sub">'+(p.author===r.source?'Required · ':'')+esc(note)+'</span></div>';
  };
  set('exposure',r.visible_ids.map(i=>item(i,board.posts[i].author)).join('')||'<p class="fine">The decision prompt contained an empty board view.</p>');
  set('paths',table(['View','Reads','Source','Answer','Grounded'],methodCodes.map(k=>{
    const q=single(agent,k);
    return [methods[k],q.reads,q.visible?'Yes':'No',q.answer||'Invalid',q.grounded?'Yes':'No'];
  }),[methods[mode]]));
  set('ranked','<p class="fine">Ranking at the shared boundary. The first four were eligible for display. Scores and reason labels stayed outside the model prompt.</p>'+
    board.ranks[agent].map(row=>item(row.id,row.score.toFixed(3)+' · '+row.reason)).join(''));
});
bind('funnel-size',()=>{
  const n=+value('funnel-size'),list=work(n,'C'),host=work(n,'digest'),count=list.length;
  const queued=sum(list,'scheduled'),ranked=sum(host,'visible'),seen=sum(list,'visible');
  const opened=list.filter(r=>r.choice==='OPEN').length;
  set('flow','<h3>Required observation</h3>'+bar('Queued',queued,count)+bar('In the top four',ranked,count)+bar('Actually saw it',seen,count)+bar('Grounded',sum(list,'grounded'),count));
  set('engagement','<h3>Reader actions</h3>'+bar('Early hint due',sum(list,'early'),count,'lex')+bar('Aged hint due',sum(list,'due'),count,'lex')+bar('Chose OPEN',opened,count,'lex')+bar('Chose SKIP',list.filter(r=>r.choice==='SKIP').length,count,'alert'));
  const missed=[['Source never queued',count-queued,count-queued],['Queued below read limit',queued-ranked,queued-ranked],['In range, left unopened',ranked-seen,0],['Visible but unusable',seen-sum(list,'usable'),ranked-sum(host,'usable')],['Usable but answer missed',sum(list,'usable')-sum(list,'grounded'),sum(host,'usable')-sum(host,'grounded')],['Grounded success',sum(list,'grounded'),sum(host,'grounded')]];
  set('decompose',table(['First stopping point','Nudge','Automatic digest'],missed,['Grounded success'])+'<p class="fine">A total of '+sum(list,'ack')+' observations were acknowledged after model-directed opening, and '+sum(host,'ack')+' after automatic display. A skipped inbox could still have contained the needed value.</p>');
});
text('digest-summary','With automatic display, '+automatic+' of '+total+' decisions met the same evidence standard. The source missed the queue in 9 cases and fell below the first four in 24 others. Every reader who saw the source used it correctly. The model-directed nudge produced '+nudged+'. The follow-up consumed '+num(sum(work(0,'digest'),'reads'))+' peer observations.');
function costs(size,k,include){
  const rr=work(size,k);
  const books=include?Object.entries(main.publication).filter(([n])=>!size||+n===size).map(([_,x])=>x):[];
  const items=rr.concat(books);
  const s=field=>sum(items,field);
  return {calls:s('calls'),reads:sum(rr,'reads'),sent:sum(rr,'deliveries'),input:s('prompt'),out:s('output'),tokens:s('prompt')+s('output'),cached:s('cached'),ms:s('ms')};
}
bind('cost-size charge',()=>{
  const n=+value('cost-size'),include=value('charge')==='shared';
  set('costs',table(['View','Calls','Delivered','Reads','Input','Cached','Output','Seconds'],methodCodes.map(k=>{
    const v=costs(n,k,include);
    return [methods[k],num(v.calls),num(v.sent),num(v.reads),num(v.input),num(v.cached),num(v.out),(v.ms/1000).toFixed(1)];
  }),[methods.C]));
});
set('full-cost',table(['Size','C tokens','Full tokens','C token change','C solved','Full solved','C−full points','95% interval'],[0,...sizes].map(n=>{
  const c=costs(n,'C',true),b=costs(n,'Ball',true);
  return [n||'All',num(c.tokens),num(b.tokens),rate(c.tokens,b.tokens),solved(n,'C'),solved(n,'Ball'),point((solved(n,'C')-solved(n,'Ball'))/(n||total)),ci(n?data.diagnostics[n].paired.Ball.ci:main.gate.intervals.Ball)];
})));
set('actual',table(['Trial','Calls','Errors','Length stops','Valid at limit','Rejected','Input','Output','Seconds'],[['Primary',main.cost],['Digest follow-up',data.digest.cost]].map(([k,r])=>[k,num(r.calls),r.errors,r.truncated,r.accepted_length,r.rejected,num(r.prompt),num(r.output),(r.ms/1000).toFixed(1)])));
set('service',table(['Size','Register ms','Write ms','Drain ms','Aged read s','Queue failures'],sizes.map(n=>{
  const b=main.boards[n];return [n,b.register_ms,b.publish_ms,b.drain_ms,b.aged_seconds,b.status.failed];
})));
const series=(n,mode)=>{
 const m=data.diagnostics[n][mode];
 return [m.deliveries,m.queued,m.top4].join(' · ');
};
set('variants',table(['Agents','Measured service','Without imports','No recent pressure'],sizes.map(n=>[n,series(n,'live'),series(n,'no_import'),series(n,'quiet')])));
const cp=data.cpython;
text('cpy-intro',cp.overview);
text('cpy-limit',cp.caveats);
set('cpy-results',table(['View','F1','Precision','Recall','Cross-file','Within file','Hits','False','Pass'],cp.methods.map(m=>[m.name,pct(m.score),pct(m.precision),pct(m.recall),pct(m.cross),pct(m.intra),m.tp,m.fp,m.passed?'Yes':'No'])));
text('cpy-note','The grader planted '+cp.counts.intra+' within-file and '+cp.counts.cross+' cross-file contradictions. None of the four reports reached 0.85 F1. All passed the public grounding check. A separate audit confirmed exact source-line containment for the submitted quotations. A cross-file pair could still be found by one reader without help.');
set('cpy-cost',table(['View','Delivered','Read','Reported','Malformed','Input','Output'],cp.methods.map(m=>[m.name,m.fanout,m.read,m.reported,m.invalid,num(m.prompt),num(m.output)]))+'<p class="fine">'+cp.shared.turns+' shared indexing calls and '+(cp.turns-cp.shared.turns)+' fresh judgments used '+num(cp.prompt)+' input tokens and '+num(cp.output)+' output tokens. '+cp.posted+' posts reached the board. '+cp.invalid+' responses failed the format check, including '+cp.length+' length stops, and '+cp.errors+' requests failed in transport.</p>');
text('recommend','Use the feed as one path to evidence. Compare model-directed opening with an explicitly authorized digest for readers whose tasks depend on others. Check for a missing source before guessing. Revalidate each caller and model combination on its own traffic.');
const j=data.typed;
set('typed','<p>A separate run of OpenJev verdict-1.4 scored up to three already accepted nonurgent recipients per post. A preflight check found that the implementation combined each reader’s generic audit role with its active task. Both scoring stages therefore received reader-specific context. The second stage reordered messages only within already selected inboxes.</p>'+
table(['View','F1','Hits','False','Reads','Delivered','Passed'],[
 ['Original ranked',cp.methods.find(m=>m.code==='C').score,cp.methods.find(m=>m.code==='C').tp,cp.methods.find(m=>m.code==='C').fp,cp.methods.find(m=>m.code==='C').read,cp.methods.find(m=>m.code==='C').fanout,cp.methods.find(m=>m.code==='C').passed?'Yes':'No'],
 ['OpenJev',j.metrics.f1,j.metrics.matchedCount,j.metrics.falsePositives,j.reads,j.deliveries,j.passed?'Yes':'No']
])+'<p class="fine">With 159 typed questions, the reranker scored '+j.ranked+' posts, skipped '+j.skipped+' and fell back on '+j.fallback+'. It changed '+j.changedReaders+' reader windows out of eight, bringing '+j.promoted+' observations into those windows. The solver made '+j.fresh+' fresh calls and reused '+j.reused+' responses with identical request hashes. '+j.invalid+' judgments failed the format check. This exploratory result reuses the same case after the original measurements. It cannot isolate the effect of reranking on answer quality.</p>');

$('typed').insertAdjacentHTML('beforeend','<p class="fine">This single assisted seed stayed below the 0.85 target. A preflight assumption about identical questions and a later queue timeout paused the run before judgments. Completed batches were restored by exact request hash. Scoring took '+(j.typedMs/1000).toFixed(2)+' seconds across the recorded batches. Fresh Qwen requests took '+(j.modelMs/1000).toFixed(2)+' seconds and used '+num(j.prompt)+' input tokens and '+num(j.output)+' output tokens. Both invalid judgments came from unchanged prompts.</p>');
$('typed').insertAdjacentHTML('beforeend','<div class="call warm"><h3>Why the score change is hard to attribute</h3><p>Only two of twelve newly submitted pairs cited a newly promoted passage for the reporting reader. Four submissions persisted and five disappeared. This counts citations before grading. Seven judgments failed the format check in the original ranked view, versus two in the typed view. Both of those two were reused. New prompt context and changed response validity could explain part of the score difference. The experiment cannot tell us how many additional matches came from better evidence.</p></div>');

const costNudge=costs(0,'C',true),costNewest=costs(0,'B4',true),costAuto=costs(0,'digest',true),costAll=costs(0,'Ball',true);
text('cost-comment','Charging the same publication round to each view, C consumed '+num(costNudge.tokens)+' tokens despite zero inbox reads. Its extra action turn made this '+rate(costNudge.tokens,costNewest.tokens)+' than the '+num(costNewest.tokens)+' tokens for B4. Full broadcast consumed '+num(costAll.tokens)+' tokens and produced '+solved(0,'Ball')+' grounded decisions. The exploratory digest consumed '+num(costAuto.tokens)+' tokens for '+automatic+' successes. Those are prompt plus completion counts, before any cache discounts.');
set('rings',table(['Agents',...methodCodes.map(k=>methods[k])],[0,...sizes].map(n=>[n||'All',...methodCodes.map(k=>{
    const groups=new Map();
    for(const row of work(n,k))groups.set(row.project,(groups.get(row.project)||0)+Number(row.grounded));
    return [...groups.values()].filter(x=>x===5).length+'/'+groups.size;
})])));
