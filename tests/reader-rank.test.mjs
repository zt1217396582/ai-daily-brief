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
