import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const window={};
runInNewContext(readFileSync(new URL('../ai_brief/templates/reader-rank.js',import.meta.url),'utf8'),{window});
const {evaluate,eligible,compose}=window.briefRank;

test('a large follow list preserves ready tools, notable changes and independent industry news',()=>{
  const day='2026-12-21', history={last:new Map()};
  const news={day,kind:'报道',proof:1,ai:true,frontier:true,topics:[],age:1,rank:{},score:81};
  const rows=Array.from({length:66},(_,i)=>({...news,key:'p'+i,title:'Topic '+i,industry:42,focus:true}));
  rows.push({...news,key:'ind',title:'Industry launch',industry:85,rank:{access:true},score:31},
    {...news,key:'event',title:'电脑操作',milestone:{weight:5},day:'2026-12-19'},
    {...news,key:'tool',kind:'材料',title:'Reusable skills',flash:true,rank:{ready:true}});
  const result=window.briefRank.inbox(rows,history,day);
  assert.deepEqual(Array.from(result.lead,r=>r.key),['tool','event','ind']);
  assert.equal(result.follow.length,4);
  assert.equal(new Set(Object.values(result).flat().map(r=>r.key)).size,rows.length);
  rows.at(-3).wasRead=true;
  assert.ok(!window.briefRank.inbox(rows,history,day).lead.some(r=>r.key==='ind'));
});

test('only deliberate trial visits affect interests, at most once per task for seven days',()=>{
  const a={key:'developers/#saved:1',repoId:'1',jobs:['local'],topics:['coding'],wasRead:true};
  const b={...a,key:'developers/#saved:2',repoId:'2'};
  const score=options=>window.briefRank.feedback([a,b],[],()=>({}),options,'2026-12-22').work.local||0;
  const trial={[a.key]:'2026-12-20',[b.key]:'2026-12-19'};
  assert.equal(score({}),0);
  assert.equal(score({trial}),1);
  assert.equal(score({trial,learn:false}),0);
  assert.equal(score({trial,hidden:[a.key,b.key]}),0);
  assert.equal(score({trial:{[a.key]:'2026-12-15'}}),0);
});

test('diff from an actual read boundary, within component and channel only',()=>{
  runInNewContext(readFileSync(new URL('../ai_brief/templates/project-versions.js',import.meta.url),'utf8'),{window});
  const {delta,compareUrl}=window.briefVersions;
  const item=(tag,day,line='v',stable=true)=>({tag,line,stable,at:'2026-12-'+day,published:'2026-12-'+day,
    url:'https://github.com/a/b/releases/tag/'+tag});
  const a=item('v0.4.0',18), b=item('v0.4.1',19), c=item('v0.4.2',20);
  const log=[b,a,c,item('v0.5.0',21,'v',false),item('desktop-9',22,'desktop-')];
  const change=delta(log,'2026-12-21',Date.parse(a.at));
  assert.equal(change.label,'正式版 v0.4.0 → v0.4.2');
  assert.equal(change.additional.length,3);
  assert.equal(compareUrl(change.pair,change.latest),'https://github.com/a/b/compare/v0.4.0...v0.4.2');
  assert.equal(compareUrl(a,{...c,url:c.url.replace('/a/','/new/')}),'');
  assert.equal(delta(log,'2026-12-22').pair,null);
  assert.equal(delta([b,a,item('v0.3.4',21)],'2026-12-22').pair,null);
  assert.equal(delta(log,'2026-12-21',Date.parse(c.at)).status,'预览版');
  assert.equal(delta([a,b,c],'2026-12-19').additional.length,0);
  assert.equal(delta(log,'2026-12-17'),null);
});

test('inbox compares actual visits and preserves new versions without promoting more stars',()=>{
  const {arrivals}=window.briefRank;
  const project={repoId:'7',readAt:'2026-12-18T05:00:00+08:00',day:'2026-12-18'};
  const lead={key:'article-1'},late={key:'article-2',day:'2026-12-17'};
  const first=arrivals([lead,project],null,1);
  assert.equal(first.hasPrior,false);
  const next=arrivals([lead,late,project],first.snapshot,2000000);
  assert.equal(next.isNew(late),true);
  assert.equal(next.isNew(lead),false);
  assert.equal(next.isNew({...project,day:'2026-12-19',growth:100}),false);
  assert.equal(next.isNew({...project,readAt:'2026-12-19T06:00:00+08:00'}),true);
  assert.equal(arrivals([lead,late],next.snapshot,2001000).isNew(late),true);
  assert.equal(arrivals([lead,late],next.snapshot,4000000).isNew(late),false);
});

test('inbox keeps one lead per product and keeps cooling, read or unverified events accessible',()=>{
  const {inbox}=window.briefRank;
  const base={title:'Codex new tools',topics:['coding'],flash:'开发日志',practice:'开发日志',ai:true,rank:{hands:true},score:80};
  const rows=[{...base,key:'a'},{...base,key:'b'}, {...base,key:'c',wasRead:true,title:'New'},
    {...base,key:'d',title:'Preview',pending:true},{...base,key:'e',title:'Other'},
    {...base,key:'f',target:true,flash:false,title:'Watched'}];
  const groups=inbox([...rows,rows[0]],{last:new Map([['e','2026-12-17']])});
  assert.equal(groups.lead.length,1);
  assert.equal(groups.follow[0].key,'f');
  assert.equal(groups.other.length,4);
  assert.equal(Object.values(groups).flat().length,rows.length);
  const news={...base,kind:'报道',proof:1,industry:70,day:'2026-12-18',flash:false};
  const pair=inbox([{...news,key:'g',title:'GPT‑Ada 发布'}, {...news,key:'h',title:'GPT-Ada 应用'}]);
  assert.equal(pair.lead.length,1);
  assert.equal(pair.other.length,1);
});
const tool={title:'Desktop assistant',kind:'项目',topics:['desktop'],day:'2026-12-18',
  trial:'https://example.org/quickstart',step:'打开演示',original:'https://example.org/',created:'2026-12-15T09:40:00Z'};

test('feedback counts unique deliberate choices and narrows product signals before broad topics',()=>{
  const {feedback,feedbackSummary,rationale}=window.briefRank;
  const options={helpful:{old:'2026-12-15',no:'2026-12-16',yes:'2026-12-19'},hidden:['no'],dismissed:{no:'2026-12-18'}};
  const day='2026-12-22';
  const skipped={key:'no',title:'Claude Code example',topics:['coding'],jobs:['build']};
  const f=feedback([skipped],[],()=>({}),options,day);
  assert.equal(f.affinity['claude code'],-4);
  assert.equal(f.avoid.coding,undefined);
  assert.equal(f.work.build,undefined);
  assert.deepEqual({...feedbackSummary(options,day)},{total:2,useful:1,skip:1});
  const v={...skipped,key:'yes'};
  assert.equal(feedback([v],[],()=>({}),options,day).work.build,4);
  assert.equal(feedback([v],[],()=>({}),options,'2026-12-27').work.build,2);
  assert.match(rationale({rank:{access:true},target:true}),/关注.*开放范围/);
  assert.doesNotMatch(rationale({rank:{personal:0},wasRead:true}),/收藏|近期反馈/);
});

test('a minor translation cannot inherit the importance of an older release',()=>{
  const r={...tool,kind:'项目',key:'r',repoId:'9',major:true,ai:true,firstPick:false,
    releases:[{url:'latest',text:'界面新增德语，JSON 输出仍为英文。'}],
    watch:[{url:'latest',stable:true,major:false},{url:'old',major:true,stable:true,evidence:'new feature'}]};
  const f={kind:'材料',title:'Agent skills',flash:'开发日志',ai:true,checked:'x',practice:'更新',
    suggestion:'试用',key:'f',jobs:['build'],topics:['coding']};
  const rows=[r,f].map(x=>({...x,rank:evaluate(x),score:evaluate(x).score}));
  assert.equal(rows[0].rank.major,false);
  assert.equal(rows[0].rank.routine,true);
  const groups=window.briefRank.inbox(rows);
  assert.deepEqual(Array.from(groups.lead,x=>x.key),['f']);
  assert.equal(groups.other[0].key,'r');
});

test('a localization patch preserves an unread, evidenced capability for subscribed repositories',()=>{
  const patch={tag:'v3',text:'界面新增德语。',url:'x/v3',stable:true,at:'2026-12-22'};
  const release={tag:'v2',text:'加入本地录屏',url:'x/v2',stable:true,at:'2026-12-21'};
  const r={kind:'项目',key:'watched',title:'org/tool',repoId:'17',ai:true,topics:['coding'],jobs:['automate'],
    step:'试录一段',trial:'demo',releases:[patch,release],watch:[{...release,evidence:'record'}],target:true,exact:true};
  const prior=evaluate(r);
  assert.equal(prior.feature.tag,'v2');
  assert.equal(prior.major,false);
  assert.equal(evaluate({...r,change:{additional:[patch],latest:patch}}).routine,true);
  assert.equal(evaluate({...r,watch:[]}).routine,true);
  const crowded=Array.from({length:10},(_,i)=>({...r,title:'owner/'+i,key:'item'+i,repoId:i+20,exact:false,rank:prior,score:96}));
  const direct={...r,rank:prior,score:35};
  assert.equal(window.briefRank.inbox([...crowded,direct]).follow[0].key,r.key);
  assert.equal(window.briefRank.inbox([{...direct,wasRead:true}]).follow.length,0);
});

test('practical, fresh projects can outrank a widely reported acquisition',()=>{
  const merger={title:'收购数据中心',kind:'报道',topics:['ml'],industry:99,growth:99};
  assert.equal(evaluate(merger).digest,true);
  assert.ok(evaluate(tool).score > evaluate(merger).score);
  assert.equal(evaluate({...merger,title:'收购后将取消免费额度'}).digest,false);
  assert.equal(evaluate(tool).score,100*.30+96*.25+100*.20+50*.15+5);
  assert.equal(evaluate(tool).score,evaluate({...tool,industry:50,growth:50}).score);
  assert.ok(evaluate({...tool,growth:80}).score>evaluate(tool).score);
  assert.ok(evaluate(tool,{current:()=> 'less'}).score<evaluate(tool).score);
});
test('exclude weak sources and missing trials before ranking',()=>{
  assert.ok(eligible(tool));
  assert.ok(!eligible({...tool,trial:''}));
  assert.ok(!eligible({...tool,kind:'报道',proof:0}));
  assert.ok(!eligible({...tool,kind:'材料'}));
  assert.ok(eligible({...tool,kind:'材料',tutorial:true}));
});
test('one slot for two related projects and one independent exploration',()=>{
  const row=(id,topic='desktop',attrs={})=>{
    const r={...tool,title:id,repoId:id,url:id,original:'repo/'+id,age:0,topics:[topic],...attrs};
    return {...r,rank:evaluate(r),score:evaluate(r).score};
  };
  const pool=[row('one','desktop',{compareWith:'two'}),row('two'),row('three','coding'),
    row('news','coding',{kind:'报道',proof:1}),row('guide','graphics',{kind:'材料',tutorial:true}),
    row('extra','infra'),row('other','infra')];
  const {results,explore}=compose(pool,3);
  assert.deepEqual(Array.from(results,r=>r.title),['one','news','guide']);
  assert.equal(results[0].match.title,'two');
  assert.equal(explore.title,'extra');
  assert.equal(compose([pool[0],pool[1]],3).results.length,1);
  assert.equal(compose([row('stale','coding',{age:8})],3).results.length,0);
});
test('verified changes keep a news position next to hands-on projects, never override a filter',()=>{
  const make=(id,attrs)=>{
    const r={...tool,title:id,key:id,original:id,url:id,age:1,...attrs};
    return {...r,rank:evaluate(r),score:evaluate(r).score};
  };
  const tools=['a','b','c'].map(id=>make(id,{repoId:id,ai:true}));
  const story=make('全新桌面操作方式',{kind:'报道',proof:1,trial:null,step:null,milestone:{weight:5,label:'跨应用操控'}});
  const feed=(news,options={})=>compose([...tools,news],3,new Set(),options).results;
  assert.equal(feed(story)[0].title,story.title);
  assert.equal(compose([...tools,story],3,new Set([story.key])).results[0].title,story.title);
  assert.equal(feed(story).length,3);
  for(const attrs of [{proof:0},{age:7},{rank:{...story.rank,less:true}}])
    assert.ok(!feed({...story,...attrs}).some(r=>r.important));
  assert.ok(!feed(story,{mode:'try'}).some(r=>r.important));
});
test('new major changes rotate ahead of prior picks, including another platform of the same product',()=>{
  const change=(id,weight)=>{
    const r={...tool,title:'Skydive '+id+' 支持跨应用操作电脑',key:id,original:id,url:id,kind:'报道',ai:true,
      proof:1,age:1,trial:null,step:null,milestone:{weight,label:'跨应用操控'}};
    return {...r,rank:evaluate(r),score:evaluate(r).score};
  };
  const first=change('Mac',5), next=change('Windows',4);
  const rows=[first,next];
  const firstDay=window.briefRank.historyFor({},'2026-12-19',rows);
  const saved=firstDay.record(compose(rows,1));
  const visit=day=>window.briefRank.historyFor(saved,'2026-12-'+day,rows);
  assert.equal(compose(rows,1,visit(19).recent).results[0].key,'Mac');
  const later=compose(rows,3,visit(20).recent,visit(20)).results;
  assert.deepEqual(Array.from(later,r=>r.key),['Windows']);
  assert.equal(compose(rows,1,visit(26).recent).results[0].key,'Mac');
});
test('feedback stays bounded, with explicit preferences taking precedence',()=>{
  const a={...tool,key:'a'}, b={...tool,key:'b'};
  const options={hidden:['b'],dismissed:{b:'2026-12-04'}};
  const summarize=(stage,date)=>window.briefRank.feedback([a,b],[a],()=>({stage}),options,date);
  assert.equal(summarize('想试试','2026-12-17').boosts.desktop,3);
  assert.equal(summarize('正在体验','2026-12-17').boosts.desktop,4);
  assert.equal(summarize('已经在用','2026-12-17').boosts.desktop,5);
  assert.equal(window.briefRank.feedback([a],[a],()=>({stage:'想试试'}),{...options,learn:false},'2026-12-17').boosts.desktop,undefined);
  assert.ok(evaluate(tool,{related:5}).score>evaluate(tool,{related:1}).score);
  assert.ok(evaluate({...tool,title:'Codex'},{affinity:{codex:-5}}).score<evaluate(tool).score);
  assert.equal(evaluate({...tool,title:'Codex'},{affinity:{codex:-5},followed:true}).personal,0);
  assert.equal(summarize('暂不考虑','2026-12-17').boosts.desktop,undefined);
  assert.equal(summarize('','2026-12-17').boosts.desktop,1);
  assert.equal(summarize('','2026-12-17').avoid.desktop,1);
  assert.equal(summarize('','2026-12-18').avoid.desktop,undefined);
  assert.equal(evaluate(tool,{avoid:5,followed:true}).interest,99);
  assert.equal(evaluate(tool,{word:true,current:()=> 'less'}).interest,5);
});
test('project trials keep legacy stages and pause past helpful feedback',()=>{
  const repo={...tool,key:'r',repoId:'1'};
  const weights=(stage,options={})=>window.briefRank.feedback([repo],[repo],()=>({stage}),options,tool.day).boosts;
  assert.equal(weights('准备尝试').desktop,weights('想试试').desktop);
  assert.equal(weights('已经验证').desktop,2);
  assert.equal(weights('暂不考虑',{helpful:{r:tool.day}}).desktop,undefined);
});
test('desk skips both comparison partners and exploration across days, not on reload',()=>{
  const {historyFor}=window.briefRank;
  const sample=(id,attrs={})=>{
    const r={...tool,key:'saved:'+id,repoId:id,title:id,url:id,original:'r/'+id,age:0,...attrs};
    const rank=evaluate(r);
    return {...r,rank,score:rank.score};
  };
  const rows=[sample('a',{compareWith:'b'}),sample('b'),sample('c',{topics:['infra']})];
  const today=historyFor(null,'2026-12-17');
  const log=today.record(compose(rows,3));
  assert.equal(log['2026-12-17'].length,3);
  assert.equal(historyFor(log,'2026-12-17').recent.size,0);
  const {recent}=historyFor(log,'2026-12-18');
  assert.equal(compose(rows,3,recent).results.length,0);
  assert.equal(compose(rows,3,recent).explore,undefined);
  assert.equal(compose([sample('a',{version:'v2'})],3,recent).results.length,0);
  const legacy=historyFor({'2026-12-17':['repo-a@v1']},'2026-12-18');
  assert.equal(compose([sample('a',{version:'v2'})],3,legacy.recent,legacy).results.length,0);
  const upgraded=sample('a',{watch:[{at:'2026-12-18',stable:true,major:true,url:'a/release',evidence:'new API'}]});
  assert.equal(compose([upgraded],3,legacy.recent,legacy).results.length,1);
  upgraded.watch[0].at='2026-12-15';
  assert.equal(compose([upgraded],3,legacy.recent,legacy).results.length,0);
  assert.equal(historyFor(log,'2026-12-24').recent.size,0);
});
test('reserve a current verified news link even when a stale item scores higher',()=>{
  const mk=(title,attrs={})=>{
    const r={title,kind:'报道',topics:['coding'],day:'2026-12-17',age:1,proof:1,url:title,original:'ref/'+title,...attrs};
    const rank=evaluate(r,{age:r.age});return {...r,rank,score:rank.score};
  };
  const choices=[mk('Codex 额度',{day:'2026-12-16'}),mk('Copilot 代码审查',{anchor:'story-2'})];
  const opt={issueDay:'2026-12-17'};
  assert.equal(compose(choices,1,new Set(),opt).results[0].anchor,'story-2');
  assert.equal(compose([...choices,mk('Copilot 新增工具调用')],1,new Set(),opt).results[0].title,'Copilot 新增工具调用');
  choices[1].proof=0;
  assert.equal(compose(choices,1,new Set(),opt).results[0].title,'Codex 额度');
  const pool=[mk('Copilot 更新'),mk('Codex 更新')];
  assert.equal(compose(pool,1,new Set(),{...opt,products:new Set(['copilot'])}).results[0].title,'Codex 更新');
});
test('balance a current coding story with an equally useful desktop project',()=>{
  const mk=(title,topic,attrs={})=>{
    const r={...tool,title,topics:[topic],url:title,original:'ref/'+title,age:0,...attrs};
    const rank=evaluate(r);return {...r,rank,score:rank.score};
  };
  const pool=[mk('IDE','coding'),mk('voice','desktop'),mk('Copilot 工具调用','coding',{kind:'报道',proof:1}),
    mk('Copilot tutorial','coding',{kind:'材料',tutorial:true}),mk('shader','graphics')];
  const {results}=compose(pool,3,new Set(),{issueDay:tool.day});
  assert.equal(results[0].title,'voice');
  assert.equal(results.filter(r=>r.title.startsWith('Copilot')).length,1);
});

function member(key, job, extra={}, opts={}) {
  const row={...tool,key,title:'owner-'+key+'/tool'+key,age:0,jobs:[job],topics:['ml'],ai:true,central:true,
    repoId:key,original:'https://example.org/'+key,url:'p/'+key,...extra};
  const rank=evaluate(row,opts);
  return {...row,rank,score:rank.score};
}
test('a concrete personal AI task outranks an incidental label and respects a chosen job',()=>{
  const paper=member('one','research'), other=member('two','infra',{central:false,growth:100});
  assert.ok(paper.score>other.score);
  const match=member('three','create',{ai:false,central:false},{job:'create'});
  const pool=[paper,other,match];
  assert.deepEqual(Array.from(compose(pool,3,new Set(),{job:'create'}).results,r=>r.key),['three']);
  assert.equal(compose(pool,3,new Set(),{job:'build'}).results.length,0);
  assert.ok(evaluate({...paper,surge:{rank:2}}).score > paper.score);
});
test('verified tools are usable without inventing dates, and articles never masquerade as demos',()=>{
  const checked={kind:'材料',repoId:undefined,step:'',trial:'',practice:'工具首见',tool:true,checked:'2026-12-18'};
  const calc=member('calc','local',checked);
  const report=member('report','local',{...checked,tool:false,step:'读原文',practice:'原文补读'});
  assert.ok(eligible(calc) && eligible(report));
  assert.ok(!eligible({...calc,checked:''}));
  const tried=compose([report,calc],3,new Set(['calc']),{mode:'try'});
  assert.deepEqual(Array.from(tried.results,r=>r.key),['calc']);
  assert.equal(compose([report,calc],3,new Set(['report','calc'])).results.length,0);
  assert.equal(compose([calc],3,new Set(),{mode:'try',skip:new Set(['calc'])}).results.length,0);
});
test('weekly directions require different dates and the same narrow task, not just the same topic',()=>{
  const paths={desktop:{job:'automate'},speech:{job:'research'}};
  const day='2026-12-16', a=member('a','automate',{paths:['desktop'],team:'T1'});
  const pair=(extra,opts={})=>window.briefRank.directions([a,member('b','automate',{paths:['desktop'],day,...extra},opts)],4,'',paths);
  assert.equal(pair({}).length,1);
  assert.equal(pair({team:'T1'}).length,0);
  assert.equal(pair({day:a.day}).length,0);
  assert.equal(pair({title:'owner-a/other'}).length,0);
  assert.equal(pair({paths:['speech']}).length,0);
  assert.equal(pair({age:7}).length,0);
  assert.equal(pair({ai:false,central:false}).length,0);
  assert.equal(pair({},{current:()=> 'less'}).length,0);
  const launch=member('news','automate',{kind:'报道',day,repoId:undefined,trial:'',step:'',frontier:true,proof:1,paths:['desktop']});
  const digest=window.briefRank.directions([launch,a],3,'',paths);
  assert.equal(digest[0].signal.key,'news');
  assert.equal(digest[0].example.key,'a');
  assert.equal(window.briefRank.directions([{...launch,proof:0},a],3,'',paths).length,0);
});
test('helpful feedback is local, time-limited, and yields to explicit choices',()=>{
  const a=member('A','research'), b=member('B','research');
  const signals=(day,opts={})=>window.briefRank.feedback([a],[],()=>({}),{helpful:{A:'2026-12-05'},...opts},day);
  const work=signals('2026-12-18').work;
  assert.ok(evaluate(b,{work}).score>evaluate(b).score);
  assert.equal(evaluate(b,{work,current:()=> 'less'}).personal,0);
  assert.equal(signals('2026-12-19').work.research,undefined);
  assert.equal(signals('2026-12-04').work.research,undefined);
  assert.equal(signals('2026-12-18',{learn:false}).work.research,undefined);
  assert.equal(signals('2026-12-18',{hidden:['A']}).work.research,undefined);
});

test('personal fit distinguishes a restricted deployment without blocking explicit interest',()=>{
  const general={title:'新模型支持工具调用',kind:'报道',ai:true,central:true,jobs:['connect'],topics:['ml'],impact:'模型接入'};
  const special={...general,specialist:true,access:['大规模部署']};
  assert.ok(evaluate(special).score<evaluate(general).score);
  assert.equal(evaluate(special,{job:'connect'}).score,evaluate(general,{job:'connect'}).score);
  assert.ok(evaluate({...general,access:['分批开放']}).score<evaluate(general).score);
});
