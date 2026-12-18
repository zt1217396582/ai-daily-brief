import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const window={};
runInNewContext(readFileSync(new URL('../ai_brief/templates/reader-rank.js',import.meta.url),'utf8'),{window});
const {evaluate,eligible,compose}=window.briefRank;
const tool={title:'Desktop assistant',kind:'项目',topics:['desktop'],day:'2026-12-18',
  trial:'https://example.org/quickstart',step:'打开演示',original:'https://example.org/',created:'2026-12-15T09:40:00Z'};

test('practical, fresh projects can outrank a widely reported acquisition',()=>{
  const merger={title:'收购数据中心',kind:'报道',topics:['ml'],industry:99,growth:99};
  assert.equal(evaluate(merger).digest,true);
  assert.ok(evaluate(tool).score > evaluate(merger).score);
  assert.equal(evaluate({...merger,title:'收购后将取消免费额度'}).digest,false);
  assert.equal(evaluate(tool).score,96*.4+100*.25+100*.15+10);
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
