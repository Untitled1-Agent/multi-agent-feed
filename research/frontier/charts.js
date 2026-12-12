const $=id=>document.getElementById(id);
const set=(id,html)=>$(id).innerHTML=html;
const val=id=>$(id).value;
const esc=text=>String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const pct=(x,d=1)=>Number.isFinite(x)?(100*x).toFixed(d)+'%':'—';
const point=x=>(100*x).toFixed(1);
const ratio=(x,n)=>x+'/'+n+' · '+pct(x/n);
const ci=arr=>arr.map(x=>point(x)).join(' to ');
const opt=(k,v)=>'<option value="'+esc(k)+'">'+esc(v)+'</option>';
const table=(cols,rows,highlight=[])=>'<div class="scroll" tabindex="0"><table><thead><tr>'+cols.map(c=>'<th scope="col">'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr class="'+(highlight.includes(r[0])?'em':'')+'">'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const bar=(label,score,cl='')=>'<div class="row"><span>'+esc(label)+'</span><div class="track"><i class="'+cl+'" style="width:'+100*score+'%"></i></div><strong>'+pct(score)+'</strong></div>';
function bind(ids,fn){ids.split(' ').forEach(id=>$(id).addEventListener('change',fn));fn()}
const c=data.c;
const names={hybrid:'Hybrid score',char:'Character TF-IDF',bge100:'BGE names',five_tfidf:'TF-IDF · five',five_bge:'BGE · five',five43_bge:'BGE · five (43)',five43_tfidf:'TF-IDF · five (43)',five44_bge:'BGE · five (44)',five44_tfidf:'TF-IDF · five (44)',full_tfidf:'TF-IDF · all',full_bge:'BGE · all',svm10:'Linear SVM', 'ridge0.1':'Dense ridge','blend0.1':'Ridge + prototype'};
set('hero',['semantic','pull_dense','rrf'].map((method,i)=>{
  const n=c.methods.find(x=>x.code===method).completed;
  return '<div class="line"><strong>'+['Selective BGE inbox','Task search · BGE','Task search · fusion'][i]+'</strong><b>'+n+' / 30</b></div><div class="dots" aria-hidden="true">'+'<i class="hit"></i>'.repeat(n)+'<i></i>'.repeat(30-n)+'</div>'
}).join(''));
bind('dataset metric base model',()=>{
  const domain=data.test[val('dataset')],m=domain.methods,n=domain.evaluation;
  const draw=keys=>keys.map(k=>bar(names[k],m[k][val('metric')]/n,k.includes('tfidf')||['char','hybrid','svm10'].includes(k)?'lex':'')).join('');
  set('compare','<h3>Role names only · '+domain.roles+' possible owners</h3>'+draw(['hybrid','char','bge100'])+
   '<h3 class="rule">Five labeled requests per role</h3>'+draw(['five_tfidf','five_bge'])+
   '<h3 class="rule">All '+domain.train.toLocaleString('en-US')+' training requests</h3>'+draw(['full_tfidf','svm10','full_bge','ridge0.1','blend0.1']));
  const pair=domain.paired['bge100-char'];
  set('pair',val('metric')==='top1'?'First-choice difference, BGE names over character TF-IDF, +'+point(pair.delta)+' points (95% interval '+ci(pair.ci)+'). '+pair.better+' roles improved, '+pair.worse+' regressed.':'This is candidate coverage under a three-suggestion limit. No notifications were sent. The registered comparison uses the first suggestion only.');
  set('full',table(['Method','Top 1','Top 3'],Object.entries(names).map(([k,label])=>[label,ratio(m[k].top1,n),ratio(m[k].top3,n)]),['BGE names','BGE · five']));
  const a=m[val('base')].by_role,b=m[val('model')].by_role;
  const delta=a.map((x,i)=>b[i]-x);
  set('rolesummary','<p>First-choice hits · '+delta.filter(x=>x>0).length+' improved, '+delta.filter(x=>x<0).length+' fell, '+delta.filter(x=>!x).length+' unchanged.</p><div style="max-height:350px;overflow:auto">'+table(['Role','Cases',names[val('base')],names[val('model')],'Δ hits'],a.map((v,i)=>['r'+String(i).padStart(3,'0'),domain.counts[i],v,b[i],delta[i]]))+'</div>');
});
set('devgrid',table(['Development','BANKING77','CLINC150','Equal mean'],['hybrid','char','bge60','bge75','bge85','bge90','bge95','bge100'].map(k=>{
  const [a,b]=['A','B'].map(i=>data.dev[i].methods[k].top1/data.dev[i].evaluation);
  return [names[k]||'Dense '+k.slice(3)+'%',pct(a),pct(b),pct((a+b)/2,2)];
}),['BGE names']));
bind('scope cap',()=>{
  const d=data.test[val('scope')],n=d.evaluation;
  const values=['hybrid','bge100','five_bge','full_bge'].map(k=>{
    const v=d.methods[k][val('cap')];
    return [names[k],v.cut,v.sends,pct(v.accepted/n),ratio(v.right,n),pct(v.right/v.accepted),...(v.oos?[ratio(v.false,v.oos),ci(v.ci)+'%']:[])];
  });
  set('selective',table(['Policy','Cut','Sends','Coverage','Right','Conditional',...(d.oos?['OOS accepted','95% interval']:[])],[['Legacy','—',0,'0%','0/'+n,'—',...(d.oos?['0/1000','0 to 0.4%']:[])],...values]));
});
$('coverview').textContent=c.overview;
set('scenario',c.examples.map(x=>opt(x.project,x.project[0].toUpperCase()+x.project.slice(1))).join(''));
set('view',c.methods.map(x=>opt(x.code,x.name)).join(''));
$('scenario').value='train';$('view').value='rrf';
bind('scenario seed view',()=>{
  const match=x=>x.project===val('scenario')&&x.seed===Number(val('seed'));
  const t=data.tasks.find(match),r=data.traces.find(x=>match(x)&&x.method===val('view'));
  const isKey=i=>r.facts.includes(i),visible=i=>r.visible.includes(i);
  const items=Array.from({length:10},(_,i)=>i+1);
  const facts=r.visible.filter(isKey).length;
  const messages=ids=>ids.map(i=>'<div class="msg"><strong class="'+(isKey(i)?visible(i)?'good':'bad':'sub')+'">'+i+(isKey(i)?' · fact':' · other')+'</strong><span>'+esc(t.messages[i].body)+'</span></div>').join('');
  const strip=items.map(i=>'<span class="'+(isKey(i)?visible(i)?'yes':'key':visible(i)?'read':'')+'">'+i+'</span>').join('');
  set('replay','<h3>'+esc(t.question)+'</h3><p class="fine">'+esc(c.methods.find(x=>x.code===r.method).description)+'</p><div class="strip" aria-hidden="true">'+strip+'</div><p><strong class="'+(r.completed?'good':'bad')+'">'+facts+' of 3 facts visible</strong> · '+r.reads+' reads · possible choices '+r.possible.join(', ')+'</p><p class="tip">Numbers follow arrival order. Green marks a visible fact, red a missing one. The list below shows the chosen view with evaluation labels added.</p>'+messages(r.visible));
  set('omitted','<p>Correct option '+esc(r.answer)+' · Required posts '+r.facts.join(', ')+'</p>'+table(['Option',...t.columns],Object.entries(t.options).map(([k,v])=>[k,...v]))+'<p class="fine">Search query · '+esc(t.query)+'</p>'+messages(items.filter(i=>!visible(i))));
});
set('methods',table(['View','Before','Read','95% interval','Mean reads','Alerts','Missing','Displaced'],c.methods.map(m=>[m.name,m.sufficient_before+'/30',m.completed+'/30',ci(m.ci)+'%',m.reads,m.notifications,m.missing_facts,m.displaced_facts]),['Fused search']));
$('live').textContent=c.live;
set('livegrid',table(['View','Sufficient','Raw correct','Grounded','Lucky','Wrong','Abstain'],Object.entries(c.live_counts).map(([k,v])=>[c.methods.find(m=>m.code===k).name,v.enough,v.grounded+v.lucky,v.grounded,v.lucky,v.wrong_with_evidence+v.wrong_without_evidence,v.abstain_with_evidence+v.abstain_without_evidence]))+'<div class="call"><h3>Exploratory follow-up · ten extra calls</h3><p>After seeing the simulation, we tried fusion on the same ten questions. '+data.rrf.enough+' views had all facts, '+data.rrf.grounded+' were grounded successes and '+data.rrf.lucky+' additional answer matched without sufficient evidence. This post hoc check cannot establish a live advantage.</p></div>');
const d=data.retrospective;
$('project').insertAdjacentHTML('beforeend',Object.keys(d.viewers).sort().map(k=>opt(k,k)).join(''));
function fillPeople(){
  $('receiver').disabled=!val('project');
  set('receiver',opt('','All readers')+(val('project')?Object.keys(d.viewers[val('project')]).map(k=>opt(k,'Role '+k.toUpperCase())).join(''):''));
}
$('project').addEventListener('change',fillPeople);fillPeople();
bind('project author receiver',()=>{
  const subset=d.records.filter(r=>(!val('project')||r.project===val('project'))&&(!val('author')||r.model===val('author')));
  const filtered=ids=>ids.filter(a=>!val('receiver')||a===val('receiver'));
  const n=subset.reduce((s,r)=>s+filtered(r.relevant).length,0);
  set('dgrid','<h3>'+subset.length+' messages · '+n+' useful handoffs</h3>'+table(['Delivery','Sent','Useful','Missed','Unneeded','Precision','Recall'],Object.entries({baseline:'Legacy',hybrid:'Hybrid',semantic:'BGE selective',dense2:'Dense top two'}).map(([k,label])=>{
    const send=subset.reduce((s,r)=>s+filtered(r[k]).length,0);
    const right=subset.reduce((s,r)=>s+filtered(r[k]).filter(a=>r.relevant.includes(a)).length,0);
    return [label,send,right,n-right,send-right,pct(right/send),pct(right/n)];
  })));
});
$('eoverview').textContent=data.e.overview;
bind('kind budget',()=>{
  set('egrid',data.e.methods.map(m=>{
    const row=val('kind')?m[val('kind')]:{at2:m.at2,at4:m.completed,n:m.total};
    return bar(m.name+' · '+row[val('budget')],row[val('budget')]/row.n,m.code==='rrf'?'':'lex');
  }).join(''));
});
const t=data.latency;
set('timing','<h3>Model startup · '+t.model_setup_ms+' ms</h3>'+table(['Profiles','Setup','Matrix MB','Scan p50','Scan p95','Rank 3 p50','Rank 3 p95'],Object.entries(t.rosters).map(([k,v])=>[Number(k).toLocaleString('en-US'),v.profile_setup_ms,v.matrix_bytes/1e6,v.dot.p50,v.dot.p95,v.rank3.p50.toFixed(3),v.rank3.p95.toFixed(3)])));

const flow=data.throughput;
$('stream').textContent='The median was '+flow.median+' posts per second across three sequential passes over the '+flow.posts+' fictional messages from D ('+flow.posts_per_second.map(x=>x.toFixed(2)).join(', ')+'). Each project had six populated profiles and three blank writers. We cached profile vectors, ran ten warmups and embedded every post anew. Each pass produced '+flow.sends+' simulated deliveries.';
