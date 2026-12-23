// Optional, fully intercepted browser regression against a local static build.
// Run from the repository root. See bookmarks/README.md.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {extname,resolve,sep} from 'node:path';
import worker from '../bookmarks/worker.mjs';

const {chromium}=createRequire(import.meta.url)('playwright');
const site='http://127.0.0.1:8747/ai-daily-brief/', service='http://127.0.0.1:8748';
const env={SITE_URL:site,CLIENT_ID:'fixture',CLIENT_SECRET:'fixture-secret',OWNER_ID:'42',BOOKMARK_REPO:'fixture/links'};
const root=resolve(process.argv[2] || 'build/reader-check');
assert.ok((await readFile(resolve(root,'saved/index.html'),'utf8')).includes('data-endpoint="'+service+'"'),
  'Render the test build using the loopback service URL first.');
const types={'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript',
  '.json':'application/json','.svg':'image/svg+xml','.webp':'image/webp','.png':'image/png'};
const codes=new Map(),errors=[];
let writes=0,content,libraryCalls=0;
let progressCalls=0,progressWrites=0,progressContent;
let resumeContent;
let prefCalls=0,prefWrites=0,prefContent;
globalThis.fetch=async(href,init)=>{
  const url=new URL(href);
  if (url.origin==='https://github.com') {
    const hash=createHash('sha256').update(init.body.get('code_verifier')).digest('base64url');
    assert.equal(hash,codes.get(init.body.get('code')));
    return Response.json({access_token:'test',expires_in:28800,refresh_token:'fake',refresh_token_expires_in:15552000});
  }
  assert.equal(url.origin,'https://api.github.com');
  if (url.pathname==='/user') return Response.json({id:42});
  if (url.pathname==='/applications/fixture/token') return new Response(null,{status:204});
  if (url.pathname==='/repos/fixture/links') return Response.json({private:true,owner:{id:42},full_name:env.BOOKMARK_REPO});
  if (url.pathname.endsWith('/branches')) return Response.json(content ? ['main'] : []);
  if (url.pathname==='/repos/fixture/links/contents/reader-resume.json') {
    if (init.method==='PUT') {
      resumeContent=JSON.parse(init.body).content;
      return Response.json({});
    }
    return resumeContent ? Response.json({type:'file',sha:'resume',encoding:'base64',content:resumeContent}) :
      Response.json({},{status:404});
  }
  if (url.pathname==='/repos/fixture/links/contents/reader-preferences.json') {
    if (init.method==='PUT') {
      const file=JSON.parse(init.body);
      if (file.sha!==(prefContent ? String(prefWrites) : undefined)) return Response.json({},{status:409});
      prefContent=file.content;
      prefWrites++;
      return Response.json({});
    }
    return prefContent ? Response.json({type:'file',sha:String(prefWrites),encoding:'base64',content:prefContent}) :
      Response.json({},{status:404});
  }
  if (url.pathname==='/repos/fixture/links/contents/reading-progress.json') {
    if (init.method==='PUT') {
      const file=JSON.parse(init.body);
      if (file.sha!==(progressContent ? String(progressWrites) : undefined)) return Response.json({},{status:409});
      progressContent=file.content;
      progressWrites++;
      return Response.json({});
    }
    return progressContent ? Response.json({type:'file',sha:String(progressWrites),encoding:'base64',content:progressContent}) :
      Response.json({},{status:404});
  }
  assert.equal(url.pathname,'/repos/fixture/links/contents/bookmarks.json');
  if (init.method==='PUT') {
    const file=JSON.parse(init.body);
    if (file.sha!==(content ? String(writes) : undefined)) return Response.json({},{status:409});
    content=file.content;
    writes++;
    return Response.json({});
  }
  return content ? Response.json({type:'file',sha:String(writes),encoding:'base64',content}) : Response.json({},{status:404});
};
const browser=await chromium.launch({executablePath:process.env.BRIEF_CHROME,
  args:['--test-third-party-cookie-phaseout','--host-resolver-rules=MAP * ~NOTFOUND']});
async function intercept(route) {
  const req=route.request(),url=new URL(req.url());
  if (url.origin===service) {
    if (url.pathname==='/library') libraryCalls++;
    if (url.pathname==='/progress') progressCalls++;
    if (url.pathname==='/preferences') prefCalls++;
    const response=await worker.fetch(new Request(url,{headers:await req.allHeaders(),
      method:req.method(),body:req.postData() || undefined}),env);
    if (url.pathname==='/connect') {
      const target=new URL(response.headers.get('location'));
      assert.equal(target.origin,'https://github.com');
      const code=crypto.randomUUID();
      codes.set(code,target.searchParams.get('code_challenge'));
      const next=new URL(target.searchParams.get('redirect_uri'));
      next.searchParams.set('code',code);
      next.searchParams.set('state',target.searchParams.get('state'));
      return route.fulfill({contentType:'text/html',body:'<script>location.replace('+JSON.stringify(next.href)+')</script>'});
    }
    return route.fulfill({status:response.status,headers:Object.fromEntries(response.headers),body:Buffer.from(await response.arrayBuffer())});
  }
  if (!req.url().startsWith(site)) return route.abort();
  const path=resolve(root,url.pathname.slice(new URL(site).pathname.length)+(url.pathname.endsWith('/')?'index.html':''));
  if (!path.startsWith(root+sep)) return route.abort();
  const body=await readFile(path).catch(()=>null);
  return body ? route.fulfill({contentType:types[extname(path)],body}) : route.fulfill({status:404});
}
async function device(width) {
  const context=await browser.newContext({viewport:{width,height:850},isMobile:width<600,
    colorScheme:width<600?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  context.setDefaultTimeout(7000);
  context.on('page',page=>page.on('pageerror',e=>errors.push(e.message)));
  await context.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await context.newPage();
  await page.goto(site+'saved/');
  if (width>600) await page.check('#web-trust input');
  await page.click('#web-connect');
  await page.waitForSelector('#web-library:visible');
  return page;
}
async function enable(page) {
  await page.click('[data-preview]');
  await page.click('#sync-consent [data-enable]:enabled');
  await page.waitForFunction(()=>document.getElementById('sync-info').textContent.includes('已同步 1 条'));
}
async function note(page,text) {
  const editor=page.locator('.shelf-editor').first();
  await editor.locator('summary').click();
  await editor.locator('textarea').fill(text);
}
async function checkPersonalWeek(width) {
  const page=await device(width);
  await page.goto(site+'?view=dense&days=7');
  await page.locator('.dense-week').click();
  const root=page.locator('#my-week'), period=root.locator('select');
  await root.locator('.week-entry').first().waitFor();
  const inspect=async()=>{
    const info=await root.evaluate(el=>({
      keys:[...el.querySelectorAll('[data-key]')].map(r=>r.dataset.key),
      days:[...el.querySelectorAll('.week-entry')].map(r=>r.dataset.date),
      teams:[...el.querySelectorAll('.week-direction a')].map(r=>r.dataset.team),
      dates:el.querySelector('.week-range').textContent.match(/\d{4}-\d\d-\d\d/g),
      overflow:document.documentElement.scrollWidth-innerWidth
    }));
    assert.equal(info.overflow,0);
    assert.ok(info.keys.length && new Set(info.keys).size===info.keys.length);
    assert.ok(info.days.length<=5 && info.days.every(d=>d>=info.dates[0] && d<=info.dates[1]));
    if(info.teams.length) assert.equal(new Set(info.teams.filter(Boolean)).size,2);
    return info;
  };
  const week=await inspect();
  const hint=root.locator('.week-entry .work-helpful').first();
  await hint.click();
  assert.equal(await hint.getAttribute('aria-pressed'),'true');
  const pick=root.locator('.week-trials .week-entry').first(), key=await pick.getAttribute('data-key');
  await pick.locator('.desk-later').click();
  const pending=root.locator('.week-todo [data-key="'+key+'"]');
  await pending.waitFor();
  assert.equal(await root.locator('.week-entry[data-key="'+key+'"]').count(),0);
  assert.equal(await page.evaluate(k=>window.briefStore.metadata(k).stage,key),'准备尝试');
  const [download]=await Promise.all([page.waitForEvent('download'),root.locator('[data-week-export]').click()]);
  const md=await readFile(await download.path(),'utf8');
  assert.ok(md.includes(week.dates[0]) && md.includes(await pending.locator('a').innerText()));
  await period.selectOption('1');
  assert.equal(await root.locator('.week-todo').count(),0);
  const prior=await inspect();
  assert.ok(prior.dates[1]<week.dates[0]);
  await period.selectOption('0');
  await pending.locator('button').click();
  assert.equal(await page.evaluate(k=>window.briefStore.metadata(k).stage,key),'已经验证');
  assert.equal(await page.evaluate(k=>window.briefStore.saved(k),key),true);
  assert.equal(await root.locator('.week-entry[data-key="'+key+'"]').count(),0);
  await page.context().close();
  console.log('Personal week',width,'unique',week.keys.length,'teams',week.teams.length,'queue, feedback, export and prior period passed');
}
async function checkProgress() {
  const desktop=await device(1280), mobile=await device(390);
  const before=content;
  const news='#story-1 .read-toggle', ready=page=>page.waitForFunction(
    ()=>document.querySelector('#progress-sync [role=status]').textContent.startsWith('已同步'));
  const enableProgress=async page=>{
    await page.goto(site+'saved/#progress-sync');
    await page.click('[data-start-progress]');
    await ready(page);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  };
  const cloud=()=>Object.fromEntries(JSON.parse(Buffer.from(progressContent,'base64')).entries);
  const remote=async page=>{
    const response=page.waitForResponse(r=>r.url()===service+'/progress' && r.request().method()==='POST',{timeout:9000});
    assert.equal((await response).status(),200);
  };
  // Existing reads on two browsers must merge without enabling notes or uploading visits.
  await desktop.goto(site);
  await desktop.click(news);
  const key=await desktop.getAttribute(news,'data-read-key');
  await mobile.goto(site+'developers/?layout=compact');
  const first=mobile.locator('.dev-card:visible').first(), id=await first.getAttribute('data-repo-id');
  const terms=await first.locator('.project-name').textContent();
  await first.locator('.project-read:visible').first().click();
  assert.equal(progressCalls,0);
  await enableProgress(desktop);
  await enableProgress(mobile);
  assert.equal(cloud()[key],true);
  assert.ok(cloud()['p:'+id]>0);
  assert.equal(Object.keys(cloud()).length,2);
  await mobile.goto(site);
  assert.equal(await mobile.getAttribute(news,'aria-pressed'),'true');
  // Find it without opening it. A deep link would start a local read timer
  // and could mask a failure to pull the existing read from the other browser.
  await desktop.goto(site+'developers/radar/?layout=large&q='+encodeURIComponent(terms.trim()));
  const radar=desktop.locator('#repo-'+id);
  await desktop.waitForSelector('#repo-'+id+'[data-project-read=true]');
  // Explicit unread survives a reload. Pending changes survive a network loss.
  await mobile.context().setOffline(true);
  await mobile.click(news);
  await mobile.waitForTimeout(2400);
  assert.equal(cloud()[key],true);
  await Promise.all([remote(mobile),mobile.context().setOffline(false)]);
  assert.equal(cloud()[key],false);
  await desktop.goto(site);
  await desktop.waitForSelector(news+'[aria-pressed=false]');
  await Promise.all([remote(desktop),desktop.click('#story-1 .quick-tools button')]);
  assert.equal(cloud()[key],true);
  await mobile.reload();
  await mobile.waitForSelector(news+'[aria-pressed=true]');
  // Reverse the direction: the project opens on desktop and syncs to mobile.
  await desktop.goto(site+'developers/radar/?layout=large#repo-'+id);
  await Promise.all([remote(desktop),radar.locator('.project-read:visible').first().click()]);
  assert.equal(cloud()['p:'+id],0);
  await mobile.goto(site+'developers/?layout=compact');
  await mobile.waitForSelector('#repo-'+id+'[data-project-read=false]');
  await Promise.all([remote(desktop),radar.locator('.tech-details > summary').click()]);
  await mobile.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await mobile.waitForSelector('#repo-'+id+'[data-project-read=true]');
  assert.ok(cloud()['p:'+id]>0);
  const synced=await mobile.evaluate(()=>window.briefProgressSync.history());
  assert.ok(synced.length<=3 && synced.some(([,p])=>p.key==='developers/#saved:'+id && p.device==='recent'));
  if (before) assert.equal(content,before);
  else assert.deepEqual(JSON.parse(Buffer.from(content,'base64')),{version:1,sites:[]});
  await desktop.goto(site+'saved/');
  await desktop.click('#web-disconnect');
  await desktop.waitForSelector('[data-stop-progress]',{state:'hidden'});
  await mobile.goto(site+'saved/');
  await mobile.click('[data-stop-progress]');
  await mobile.waitForSelector('[data-start-progress]');
  assert.deepEqual(await mobile.evaluate(()=>window.briefProgressSync.history()),[]);
  const calls=progressCalls;
  await mobile.goto(site);
  await mobile.click(news);
  await mobile.waitForTimeout(2600);
  assert.equal(progressCalls,calls);
  assert.equal(cloud()[key],true);
  await desktop.context().close();
  await mobile.context().close();
}
async function checkResume() {
  content??=Buffer.from(JSON.stringify({version:1,sites:[{id:crypto.randomUUID(),name:'saved',url:'https://example.org/'}],
    library:[{key:'developers/#saved:123',rev:crypto.randomUUID(),meta:{note:'private'}}]})).toString('base64');
  const [phone,pc]=await Promise.all([device(390),device(1280)]);
  const library=content,settings=prefContent,progress=progressContent;
  const begin=async p=>{
    await p.click('[data-start-resume]');
    await p.waitForFunction(()=>document.querySelector('#resume-sync [role=status]').textContent.startsWith('已同步'));
  };
  await begin(phone);
  const url=site+'?view=dense&feed=project&days=7';
  await phone.goto(url);
  const item=phone.locator('.dense-project:visible').nth(2);
  const key=await item.getAttribute('data-key');
  const response=phone.waitForResponse(r=>r.url()===service+'/resume' && r.request().method()==='POST',{timeout:14000});
  await item.locator('.dense-open').click();
  assert.equal((await response).status(),200);
  const entry=JSON.parse(Buffer.from(resumeContent,'base64')).entries[0];
  assert.equal(entry[1].key,key);
  assert.equal(entry[1].device,'phone');
  assert.ok(entry[1].baseline.length>10);
  const glance=phone.locator('.dense-project:visible').nth(3);
  await glance.locator('.dense-open').click();
  await phone.waitForTimeout(2050);
  await phone.locator('.dense-detail [data-act=close]').click();
  await phone.waitForTimeout(1050);
  assert.equal(JSON.parse(Buffer.from(resumeContent,'base64')).entries[0][1].key,key);
  assert.equal(await phone.evaluate(home=>localStorage.getItem(home+'#inbox-position'),site),key);
  await begin(pc);
  await pc.goto(site+'?view=dense');
  await pc.click('.resume-bar [data-act=resume]');
  await pc.waitForSelector('.dense-detail[data-key="'+key+'"]');
  assert.equal(await pc.locator('#dense-reader select').inputValue(),'7');
  assert.equal(await pc.locator('[data-feed=project]').getAttribute('aria-pressed'),'true');
  assert.equal(await pc.locator('option[value=since]').isDisabled(),false);
  assert.equal(await pc.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  assert.equal(content,library);
  assert.equal(prefContent,settings);
  assert.equal(progressContent,progress);
  await pc.goto(site+'saved/');
  await pc.click('[data-stop-resume]');
  await pc.goto(site+'?view=dense');
  await pc.waitForSelector('.dense-open:visible');
  assert.equal(await pc.locator('.resume-bar').isVisible(),false);
  console.log('Resume passed',entry[1].scope,entry[1].panel,entry[1].baseline.length);
  await pc.context().close();await phone.context().close();
}

async function checkArrivalQueue(){
  resumeContent=undefined;
  content??=Buffer.from(JSON.stringify({version:1,sites:[{id:crypto.randomUUID(),name:'saved',url:'https://example.org/'}],
    library:[{key:'developers/#saved:123',rev:crypto.randomUUID(),meta:{note:'private'}}]})).toString('base64');
  const [phone,pc]=await Promise.all([device(390),device(1440)]);
  const saved=content,settings=prefContent,progress=progressContent;
  const enable=async page=>{
    await page.click('[data-start-resume]');
    await page.waitForFunction(()=>document.querySelector('#resume-sync [role=status]').textContent.startsWith('已同步'));
  };
  const rows=p=>p.locator('.dense-list li:visible').evaluateAll(nodes=>nodes.map(n=>n.dataset.key));
  await enable(phone);
  await phone.goto(site+'?view=dense&days=7');
  await phone.waitForSelector('.dense-open:visible');
  const n=await phone.evaluate(home=>{
    const k=home+'#inbox-visit-v1', state=JSON.parse(localStorage.getItem(k));
    const n=state.keys.length;
    state.at-=3600000;
    state.keys.splice(0,4);
    localStorage.setItem(k,JSON.stringify(state));return n;
  },site);
  await phone.reload();
  await phone.waitForSelector('.dense-open:visible');
  await phone.selectOption('.dense-head select','since');
  const list=await rows(phone);
  assert.ok(list.length>1 && list.length<=4);
  const push=phone.waitForResponse(r=>r.url()===service+'/resume' && r.request().method()==='POST',{timeout:15000});
  await phone.locator('.dense-open:visible').first().click();
  assert.equal((await push).status(),200);
  const point=JSON.parse(Buffer.from(resumeContent,'base64')).entries[0][1];
  assert.deepEqual(point.queue,list);
  await enable(pc);
  await pc.goto(site+'?view=dense');
  await pc.locator('.resume-bar [data-act=resume]').click();
  assert.equal(await pc.inputValue('.dense-head select'),'since');
  assert.deepEqual(await rows(pc),list);
  assert.equal(await pc.locator('.dense-detail').getAttribute('data-key'),list[0]);
  await pc.locator('.dense-detail [data-act=next]').click();
  assert.equal(await pc.locator('.dense-detail').getAttribute('data-key'),list[1]);
  await pc.reload();
  await pc.waitForSelector('.resume-queue:visible');
  assert.deepEqual(await rows(pc),list);
  assert.equal(await pc.locator('.dense-detail').getAttribute('data-key'),list[1]);
  console.log('Restored arrival queue',n,'→',list.length,'in same order, next + reload',await pc.innerText('.resume-queue span'));
  await pc.click('[data-act=end-queue]');
  assert.ok((await rows(pc)).length>list.length);
  assert.equal(content,saved);assert.equal(prefContent,settings);assert.equal(progressContent,progress);
  await pc.context().close();await phone.context().close();
}

async function checkPreferences() {
  content??=Buffer.from(JSON.stringify({version:1,
    sites:[{id:crypto.randomUUID(),url:'https://docs.example/',name:'existing bookmark'}],
    library:[{key:'developers/#saved:123',rev:crypto.randomUUID(),meta:{note:'existing note'}}]})).toString('base64');
  progressContent??=Buffer.from(JSON.stringify({version:1,entries:[['p:123',5500,6000]]})).toString('base64');
  const [desktop,mobile]=await Promise.all([device(1280),device(390)]);
  const shelf=content,marks=progressContent,observed=prefCalls;
  const cloud=()=>Object.fromEntries(JSON.parse(Buffer.from(prefContent,'base64')).entries);
  const ready=page=>page.waitForFunction(()=>document.querySelector('#preferences-sync [role=status]').textContent.startsWith('已同步'));
  const started=async page=>{
    await page.click('[data-start-prefs]');
    await ready(page);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  };
  const written=page=>page.waitForResponse(r=>r.url()===service+'/preferences' && r.request().method()==='POST'&&r.status()===200,{timeout:12500});
  await desktop.evaluate(site=>{
    localStorage.setItem(site+'#interests',JSON.stringify({job:'build',words:['OpenAI'],helpful:{'references/0123456789abcdef00':'2026-12-20'},
      targets:[{name:'tool/Example',kind:'GitHub 仓库',id:'123'}],topics:{coding:{mode:'follow',until:''}},private:'never pass this through'}));
    localStorage.setItem(site+'#desk-picks-v1',JSON.stringify({'2026-12-21':['repo-123@https://private.example.org','repo-321']}));
    localStorage.setItem(site+'#home-view','dense');
    localStorage.setItem(site+'#reader-mode','quick');
    localStorage.setItem(site+'#reading-size','larger');
  },site);
  await mobile.evaluate(site=>localStorage.setItem(site+'#interests',JSON.stringify({job:'local',words:['Godot']})),site);
  assert.equal(observed,0,'logging in must not opt in to preferences');
  await started(desktop);
  await started(mobile);
  const data=cloud();
  assert.equal(data.job,'build');
  assert.equal(data['follow:关键词:Godot'],true);
  assert.equal(data['follow:GitHub 仓库:tool/Example'],'123');
  assert.deepEqual(data['shown:2026-12-21'],['repo-123','repo-321']);
  assert.ok(!JSON.stringify(data).includes('private'));
  assert.equal(await mobile.evaluate(site=>localStorage.getItem(site+'#reading-size'),site),'larger');
  await mobile.goto(site);
  await mobile.waitForSelector('.dense-list li:visible');
  await mobile.waitForSelector('.dense-sync[data-state=ok]');
  assert.equal(await mobile.locator('.dense-sync span').textContent(),'偏好已同步');
  assert.equal(await mobile.locator('.dense-sync').getAttribute('href').then(url=>url.split('#').at(-1)),'preferences-sync');
  const first=mobile.locator('.dense-list li:visible').first();
  await first.locator('.dense-open').click();
  await Promise.all([written(mobile),mobile.click('[data-act=helpful]')]);
  assert.equal(Object.keys(cloud()).filter(k=>k.startsWith('helpful:')).length,2);
  await mobile.goto(site+'following/#preferences');
  const select=mobile.locator('[data-interest=coding]');
  await select.waitFor();
  assert.equal(await select.inputValue(),'follow');
  await mobile.context().setOffline(true);
  await select.selectOption('less');
  assert.deepEqual(cloud()['topic:coding'],['follow','']);
  await Promise.all([written(mobile),mobile.context().setOffline(false)]);
  assert.deepEqual(cloud()['topic:coding'],['less','']);
  await Promise.all([desktop.waitForResponse(r=>r.url()===service+'/preferences' && r.status()===200),
    desktop.click('[data-sync-prefs]')]);
  await ready(desktop);
  await desktop.waitForFunction(site=>JSON.parse(localStorage.getItem(site+'#interests')).topics.coding.mode==='less',site);
  assert.equal(await desktop.evaluate(site=>JSON.parse(localStorage.getItem(site+'#interests')).private,site),'never pass this through');
  await desktop.click('[data-stop-prefs]');
  const finish=prefWrites;
  await desktop.goto(site+'following/#preferences');
  await desktop.selectOption('[data-interest=coding]','mute');
  await desktop.goto(site+'saved/');
  await desktop.waitForSelector('[data-start-prefs]:visible');
  assert.equal(prefWrites,finish);
  assert.equal(content,shelf);
  assert.equal(progressContent,marks);
  await Promise.all([desktop.context().close(),mobile.context().close()]);
  console.log('Preferences: opt-in, two devices, union, first conflict, feedback, offline, opt-out and file isolation passed.');
}
async function checkVersions(width) {
  const ctx=await browser.newContext({viewport:{width,height:850},isMobile:width<760,hasTouch:width<760,
    colorScheme:width<760?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  ctx.setDefaultTimeout(15000);
  await ctx.route('**/*',intercept);
  const page=await ctx.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(site+'?view=dense&feed=project&days=7');
  await page.waitForSelector('.dense-project:visible');
  const sample=await page.evaluate(async site=>{
    const {rows}=await window.briefIndex();
    const candidates=[...document.querySelectorAll('.dense-project:not([hidden])')].map(li=>rows[li.dataset.key]);
    const version=r=>window.briefVersions.delta(r.releases,r.readAt);
    const suitable=r=>version(r)?.pair && r.releases.some(v=>v.at<version(r).latest.at && v.line===version(r).latest.line && v.stable);
    const row=candidates.find(r=>r.title.endsWith('/DeskDive') && suitable(r))||candidates.find(suitable);
    const {latest}=version(row);
    const base=row.releases.filter(v=>v.at<latest.at && v.line===latest.line && v.stable).at(-1);
    localStorage.setItem(site+'#project-read-v1',JSON.stringify({[row.repoId]:Date.parse(base.at)}));
    const {label,additional}=window.briefVersions.delta(row.releases,row.readAt,Date.parse(base.at));
    return {id:row.repoId,label,count:additional.length,url:latest.url,page:row.url};
  },site);
  await page.reload();
  const row=page.locator('.dense-list li[data-key="developers/#saved:'+sample.id+'"]');
  await row.locator('.dense-open').click();
  const panel=page.locator('.dense-detail .version-delta');
  assert.equal(await panel.locator('summary strong').textContent(),sample.label);
  assert.equal(await panel.locator('summary .version-new').first().textContent(),'上次读后 +'+sample.count);
  assert.equal(await panel.locator('a').first().getAttribute('href'),sample.url);
  await panel.locator('.version-more summary').click();
  assert.ok(await panel.locator('.version-release:visible').count()>1);
  for(const path of [sample.page,'developers/radar/','developers/']) {
    await page.goto(site+path);
    const target=path==='developers/'?page.locator('[data-release-log]').first():
      page.locator('[data-repo-id="'+sample.id+'"] [data-release-log]').first();
    await target.locator('.version-delta').waitFor({state:'attached'});
    if(path!=='developers/') assert.equal(await target.locator('summary strong').textContent(),sample.label);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  }
  console.log('Versions',width,sample.label,sample.count,'new releases, one project');
  await ctx.close();
}

async function checkInbox(width) {
  const ctx=await browser.newContext({viewport:{width,height:850},isMobile:width<760,hasTouch:width<760,
    colorScheme:width<760?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  ctx.setDefaultTimeout(14000);
  await ctx.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await ctx.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(site+'?view=dense');
  await page.waitForSelector('.inbox-group:visible');
  assert.equal(await page.getAttribute('.dense-unread','aria-pressed'),'true');
  assert.ok(await page.locator('.dense-head [value=since]').isDisabled());
  const count=await page.locator('.dense-list li:visible').count();
  const group=page.locator('.inbox-group:visible').first();
  await group.click();
  assert.ok(await page.locator('.dense-list li:visible').count()<count);
  await group.click();
  assert.equal(await page.locator('.dense-list li:visible').count(),count);
  const sample=await page.evaluate(site=>{
    const key=site+'#inbox-visit-v1', state=JSON.parse(localStorage.getItem(key));
    const target=state.keys.find(k=>k.startsWith('references/'));
    state.keys=state.keys.filter(k=>k!==target);
    state.at-=3600000;
    localStorage.setItem(key,JSON.stringify(state));
    return [target,localStorage.getItem(site+'#desk-picks-v1')];
  },site);
  assert.equal(sample[1],null,'hidden classic cards must not count as recommendations');
  await page.goto(site+'?view=dense&days=since');
  await page.waitForSelector('.dense-list li:visible');
  const recent=page.locator('.dense-list li:visible');
  assert.equal(await recent.count(),1);
  assert.equal(await recent.getAttribute('data-key'),sample[0]);
  await recent.locator('.dense-open').click();
  await page.locator('.dense-actions [data-act=read]').click();
  assert.ok(await page.locator('.dense-empty').isVisible());
  await page.click('.dense-unread');
  assert.equal(await recent.getAttribute('data-read'),'true');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await page.selectOption('#dense-reader select','7');
  const ids=await recent.evaluateAll(nodes=>nodes.map(node=>node.dataset.key));
  assert.equal(ids.length,new Set(ids).size);
  assert.ok(ids.length>count);
  console.log('Inbox',width,'three days',count,'seven days',ids.length,'one new arrival replayed');
  await ctx.close();
}
async function checkFlashes(width) {
  const ctx=await browser.newContext({viewport:{width,height:844},isMobile:width<760,hasTouch:width<760,
    colorScheme:width<760?'dark':'light',serviceWorkers:'block'});
  ctx.setDefaultTimeout(12000);
  await ctx.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await ctx.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(site+'?view=dense&feed=flash');
  await page.waitForSelector('[data-feed=flash][aria-pressed=true]');
  await page.selectOption('#dense-reader select','7');
  const rows=page.locator('.dense-flash:visible'), first=rows.first();
  await first.waitFor();
  assert.equal(await rows.count(),Number(await page.locator('[data-feed=flash] span').textContent()));
  assert.equal(await page.locator('.dense-news:visible,.dense-project:visible').count(),0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  const key=await first.getAttribute('data-key');
  assert.match(key,/^references\/[0-9a-f]{18}$/);
  await first.locator('.dense-open').click();
  const url=await page.locator('.dense-detail .dense-links a').first().getAttribute('href');
  assert.ok(url.startsWith('https://'));
  await first.locator('.dense-save').click();
  await page.waitForSelector('.dense-flash[data-read=true]');
  await page.goto(site+'saved/');
  const bookmark=page.locator('#saved-sections li[data-key$="'+key+'"]');
  await bookmark.locator('.shelf-actions').waitFor();
  assert.equal(await bookmark.locator('a').first().getAttribute('href'),url);
  await bookmark.getByRole('button',{name:'标为未读'}).click();
  await page.goto(site+'?view=dense&feed=flash');
  await page.waitForSelector('[data-feed=flash][aria-pressed=true]');
  await page.selectOption('#dense-reader select','7');
  await page.waitForSelector('.dense-flash[data-read=false][data-key="'+key+'"] .dense-save[aria-pressed=true]');
  console.log('Flash coverage',width,await rows.count());
  await ctx.close();
}
async function checkTools(width) {
  const phone=width<=760;
  const ctx=await browser.newContext({viewport:{width,height:810},isMobile:phone,hasTouch:phone,
    colorScheme:phone?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  ctx.setDefaultTimeout(14000);
  await ctx.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await ctx.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  const list=page.locator('.dense-list li:visible'), detail=page.locator('.dense-detail');
  const target=()=>detail.getAttribute('data-key');
  const control=action=>detail.locator('[data-act='+action+']');
  const assertFit=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await page.goto(site+'?view=dense');
  await list.first().waitFor();
  await assertFit();
  assert.equal(await page.locator('.dense-sync').getAttribute('data-state'),'local');
  if (!phone) {
    const bar=page.getByRole('separator',{name:'调整速读列表宽度'});
    const before=Number(await bar.getAttribute('aria-valuenow'));
    await bar.press('ArrowLeft');
    const after=Number(await bar.getAttribute('aria-valuenow'));
    assert.equal(after,before-2);
    const handle=await bar.locator('i').boundingBox();
    await page.mouse.move(handle.x+2,handle.y+5);
    await page.mouse.down();
    await page.mouse.move(handle.x-65,handle.y+5,{steps:5});
    await page.mouse.up();
    const saved=Number(await bar.getAttribute('aria-valuenow'));
    assert.ok(saved<after);
    await page.reload();
    await list.first().waitFor();
    assert.equal(Number(await bar.getAttribute('aria-valuenow')),saved);
    await bar.press('Enter');
    assert.equal(Number(await bar.getAttribute('aria-valuenow')),before);
    await assertFit();
  }
  const selected=list.nth(1);
  await selected.locator('.dense-open').click();
  const key=await target();
  await control('pin').click();
  assert.equal(await control('pin').getAttribute('aria-pressed'),'true');
  assert.equal(await selected.locator('.dense-save').getAttribute('aria-pressed'),'true');
  await control('pin').click();
  if (phone) {
    await page.locator('html[data-pocket-reader]').waitFor({state:'attached'});
    assert.ok(await page.locator('.pocket-nav').isHidden());
    assert.ok(await detail.locator('.dense-actions').evaluate(el=>el.scrollWidth<=el.clientWidth && el.getBoundingClientRect().bottom<=innerHeight+1));
    const swipe=(x,y,dx,dy)=>detail.locator('.dense-summary').evaluate((node,[x,y,dx,dy])=>{
      function send(type,x,y) {
        const touch=new Touch({identifier:42,target:node,clientX:x,clientY:y});
        node.dispatchEvent(new TouchEvent(type,{touches:type==='touchend'?[]:[touch],changedTouches:[touch],bubbles:true}));
      }
      send('touchstart',x,y);send('touchmove',x+dx,y+dy);send('touchend',x+dx,y+dy);
    },[x,y,dx,dy]);
    await swipe(210,400,-90,108);
    assert.equal(await target(),key);
    await swipe(14,400,145,2);
    assert.equal(await target(),key);
    await swipe(240,350,-135,3);
    assert.notEqual(await target(),key);
    await swipe(90,350,130,5);
    assert.equal(await target(),key);
    await control('close').tap();
    await page.locator('.pocket-nav').waitFor({state:'visible'});
    assert.equal(await detail.count(),0);
  } else {
    await control('next').click();
    assert.notEqual(await target(),key);
    await control('prev').click();
    assert.equal(await target(),key);
  }
  // Deliberate opens are not checkpoints until the same three seconds as automatic read.
  if (phone) await page.locator('li[data-key="'+key+'"] .dense-open').tap();
  await page.waitForFunction(([site,key])=>localStorage.getItem(site+'#inbox-position')===key,[site,key]);
  if (await control('read').textContent()==='恢复未读') await control('read').click();
  // Never land on the current item: the desktop intentionally hides redundant Resume.
  await page.goto(site+'?view=dense&days=7&feed='+(key.startsWith('references/')?'project':'flash'));
  await page.locator('.dense-resume').click();
  assert.equal(await target(),key);
  await page.waitForTimeout(3100);
  assert.equal(await control('read').textContent(),'标为已读','resume never starts the read clock');
  await page.goto(site+'?view=dense&feed=project');
  await list.first().waitFor();
  await page.locator('.dense-unread').click();
  await list.nth(2).locator('.dense-open').click();
  const active=await target();
  const prior=await detail.evaluate(el=>el.getBoundingClientRect().top);
  await page.evaluate(site=>{
    const store=site+'#project-read-v1',read={},rows=[...document.querySelectorAll('.dense-project:not([hidden])')];
    for (const li of rows.slice(0,3)) read[li.dataset.key.split(':').at(-1)]=Date.now()+864000000;
    localStorage.setItem(store,JSON.stringify(read));
    window.dispatchEvent(new Event('brief:progress'));
  },site);
  assert.equal(await target(),active);
  assert.equal(await control('read').textContent(),'恢复未读');
  const drift=await detail.evaluate(el=>el.getBoundingClientRect().top)-prior;
  if (phone) assert.ok(Math.abs(drift)<3,'incoming marks moved the open project by '+drift);
  await assertFit();
  console.log('Tools',width,phone?'swipe, dock, close':'divider, drag, keyboard','resume and remote read, shift',drift);
  await ctx.close();
}
async function checkProjectBookmarks(width) {
  const mobile=width<760;
  const context=await browser.newContext({viewport:{width,height:850},isMobile:mobile,hasTouch:mobile,
    colorScheme:mobile?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  context.setDefaultTimeout(8000);
  await context.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await context.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  const activate=locator=>mobile ? locator.tap() : locator.click();
  for (const [path,selector] of [['developers/','.dev-card'],['developers/radar/','.tech-panel']]) {
    await page.goto(site+path+'?layout=large');
    const cards=page.locator(selector+':visible'), first=cards.first();
    const save=first.locator('.dev-bookmark');
    const id=await first.getAttribute('data-repo-id');
    const key='developers/#saved:'+id;
    const initial=async()=>page.evaluate(key=>[window.briefStore.saved(key),window.briefStore.metadata(key).stage||''],key);
    assert.equal(await cards.locator('.action-row>.dev-bookmark:visible').count(),await cards.count());
    assert.equal(await cards.locator('.action-menu .dev-bookmark').count(),0);
    await activate(save);
    assert.deepEqual(await initial(),[true,'']);
    assert.equal(await save.getAttribute('aria-pressed'),'true');
    assert.equal(await first.locator('.action-menu').evaluate(menu=>menu.open),false);
    await page.reload();
    assert.equal(await save.getAttribute('aria-pressed'),'true');
    await page.goto(site+'saved/');
    await page.waitForSelector('.shelf-item a[href*="/developers/projects/'+id+'/"]');
    for (const layout of ['compact','gallery']) {
      await page.goto(site+path+'?layout='+layout);
      await first.locator('.project-shortcuts>.dev-bookmark:visible').waitFor();
      assert.equal(await save.count(),1);
      assert.equal(await save.getAttribute('aria-pressed'),'true');
      await activate(save);
      assert.deepEqual(await initial(),[false,'']);
      await activate(first.locator('.more-project'));
      await activate(first.locator('.action-row>.dev-bookmark'));
      await activate(first.locator('.more-project'));
      assert.equal(await save.getAttribute('aria-pressed'),'true');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
    }
    await activate(save);
    assert.deepEqual(await initial(),[false,'']);
  }
  await context.close();
  console.log('Quick bookmarks',width,'cards, radar, compact/gallery, saved shelf and independent trial status passed');
}

async function checkHomeViews(width) {
  const phone=width<760;
  const ctx=await browser.newContext({viewport:{width,height:850},isMobile:phone,hasTouch:phone,
    colorScheme:phone?'dark':'light',reducedMotion:'reduce',serviceWorkers:'block'});
  ctx.setDefaultTimeout(6000);
  await ctx.route('**/*',route=>intercept(route).catch(e=>{errors.push(e.message);return route.abort().catch(()=>{});}));
  const page=await ctx.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  const toggle=page.locator('#home-view'), list=page.locator('.dense-list li:visible');
  const detail=page.locator('.dense-detail'), classic=page.locator('.home-columns');
  const choice=page.locator('.dense-open[aria-current=true],.dense-open[aria-expanded=true]');
  const assertFit=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await page.goto(site);
  assert.ok(await classic.isVisible());
  await toggle.click();
  await list.first().waitFor();
  assert.ok(await classic.isHidden());
  const count=await list.count();
  if (phone) {
    assert.equal(await detail.count(),0);
    await list.first().locator('.dense-open').tap();
    assert.ok(await list.first().locator('.dense-detail').isVisible());
    await page.tap('.display-tools summary');
    await page.tap('.display-tools .art-toggle');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('.dense-thumb img,.dense-media img').count(),0);
    assert.ok(await detail.isVisible());
    await list.first().locator('.dense-open').tap();
    assert.equal(await detail.count(),0);
  } else {
    assert.ok(await page.locator('.dense-pane .dense-detail').isVisible());
    const bottom=await page.locator('.dense-actions').evaluate(n=>n.getBoundingClientRect().bottom);
    assert.ok(bottom<=await page.locator('.pocket-nav').evaluate(n=>n.offsetHeight?n.getBoundingClientRect().top:innerHeight));
    const title=await choice.getAttribute('title');
    await page.keyboard.press('j');
    assert.notEqual(await choice.getAttribute('title'),title);
    await page.keyboard.press('k');
    assert.equal(await choice.getAttribute('title'),title);
  }
  await assertFit();
  await page.selectOption('#dense-reader select','7');
  assert.ok(await list.count()>=count);
  await page.click('[data-feed="news"]');
  assert.equal(await page.locator('.dense-project:visible').count(),0);
  const key=await page.locator('#story-1 .item-link').evaluate(a=>
    new URL(a.dataset.editionLink||a.href,location.href).href.slice(document.querySelector('.brand').href.length));
  const lead=page.locator('.dense-list li[data-key="'+key+'"]');
  assert.equal(await page.getAttribute('.dense-unread','aria-pressed'),'true');
  const before=Number(await page.textContent('[data-feed="news"] span'));
  const opened=Date.now();
  await lead.locator('.dense-open').click();
  assert.equal(await detail.locator('h2').textContent(),await lead.locator('.dense-open').getAttribute('title'));
  assert.equal(await lead.getAttribute('data-read'),'false');
  if (phone) await lead.locator('.dense-save').tap();
  else await page.keyboard.press('s');
  assert.equal(await lead.locator('.dense-save').getAttribute('aria-pressed'),'true');
  if (width===768) {
    // The manual shortcut still removes a row immediately.
    await detail.locator('[data-act="read"]').click();
  } else {
    // Automatic reading changes the count without replacing the article in view.
    await page.locator('.dense-list li[data-key="'+key+'"][data-read=true]').waitFor({timeout:5000});
    assert.ok(Date.now()-opened>=3000);
    assert.equal(Number(await page.textContent('[data-feed="news"] span')),before-1);
    assert.equal(await detail.getAttribute('data-key'),key);
    assert.equal(await detail.locator('[data-act="read"]').textContent(),'恢复未读');
    if (phone) await lead.locator('.dense-open').tap();
    else await page.keyboard.press('j');
  }
  assert.ok(await lead.isHidden());
  await page.click('[data-feed="saved"]');
  assert.ok(await page.locator('.dense-empty').isVisible());
  await page.click('.dense-unread');
  assert.equal(await list.count(),1);
  await toggle.click();
  assert.equal(await page.getAttribute('#story-1 .save-story','aria-pressed'),'true');
  assert.equal(await page.getAttribute('#story-1 .read-toggle','aria-pressed'),'true');
  await page.click('#story-1 .save-story');
  await toggle.click();
  assert.ok(await page.locator('.dense-empty').isVisible());
  await page.click('[data-act="reset"]');
  await page.click('[data-feed="project"]');
  const project=list.first();
  const projectKey=await project.getAttribute('data-key'), started=Date.now();
  await project.locator('.dense-open').click();
  assert.equal(await project.getAttribute('data-read'),'false');
  if (width===768) await detail.locator('[data-act="read"]').click();
  else {
    await page.locator('.dense-project[data-key="'+projectKey+'"][data-read=true]').waitFor({timeout:5000});
    assert.ok(Date.now()-started>=3000);
    assert.equal(await detail.getAttribute('data-key'),projectKey);
    assert.equal(await detail.locator('[data-act="read"]').textContent(),'恢复未读');
  }
  assert.equal(await project.getAttribute('data-read'),'true');
  await assertFit();
  await page.goto(await detail.locator('.dense-links a[href*="/developers/projects/"]').evaluate(a=>a.href));
  const progress=page.locator('.project-intro .project-read');
  assert.equal(await progress.getAttribute('aria-pressed'),'true');
  await progress.click();
  await page.reload();
  assert.equal(await progress.getAttribute('aria-pressed'),'false');
  // Restoring unread must cancel a pending timer, even when the detail stays open.
  await progress.click();
  await progress.click();
  await page.waitForTimeout(3150);
  assert.equal(await progress.getAttribute('aria-pressed'),'false');
  await assertFit();
  if (width!==768) {
    await page.goto(site+'developers/?layout=compact');
    const first=page.locator('.dev-card:visible').first(), id=await first.getAttribute('data-repo-id');
    const click=control=>phone ? control.tap() : control.click();
    const toggleAll=async()=>{
      const all=page.locator('[data-expand-all]');
      if (await all.isHidden()) await click(page.locator('details.project-options > summary'));
      await click(all);
    };
    await toggleAll();
    await first.scrollIntoViewIfNeeded();
    await page.waitForTimeout(3150);
    assert.equal(await page.locator('.dev-card[data-project-read=true]').count(),0);
    await toggleAll();
    const more=first.locator('.more-project');
    await click(more);
    await click(more);
    await page.waitForTimeout(3150);
    assert.equal(await first.getAttribute('data-project-read'),'false');
    await click(more);
    await page.locator('#repo-'+id+'[data-project-read=true]').waitFor({timeout:5000});
    // The linked project can be inside a collapsed lane on the radar.
    await page.goto(site+'developers/radar/?layout=large#repo-'+id);
    const radar=page.locator('#repo-'+id);
    assert.equal(await radar.getAttribute('data-project-read'),'true');
    await click(radar.locator('.project-read:visible').first());
    await click(radar.locator('.tech-details > summary'));
    await page.locator('#repo-'+id+'[data-project-read=true]').waitFor({timeout:5000});
    assert.equal(await page.locator('.tech-panel[data-project-read=true]').count(),1);
    await assertFit();
  }
  await page.goto(site);
  await list.first().waitFor();
  await page.goto(site+'#story-1');
  assert.ok(await classic.isVisible());
  await page.goto(site+'?view=classic');
  assert.ok(await classic.isVisible());
  await page.route('**/reader-index.json*',route=>route.abort());
  await page.goto(site+'?view=dense');
  await page.locator('#dense-notice').waitFor();
  assert.ok(await classic.isVisible());
  await ctx.close();
}
try {
  const pc=await device(1280);
  await pc.fill('#web-add [name=address]','docs.example/intro#api');
  await pc.fill('#web-add [name=label]','Docs');
  await pc.fill('#web-add [name=category]','tools');
  await pc.click('#web-add button');
  await pc.click('[aria-label="固定到首页 Docs"]');
  await pc.waitForSelector('[aria-label="取消固定 Docs"]');
  const tab=await pc.context().newPage();
  await tab.goto(site);
  await tab.waitForSelector('.web-strip a.web-link');
  await tab.waitForSelector('.personal-desk .reader-list li');
  const desk=tab.locator('.personal-desk');
  const lead=tab.locator('#story-1 .headline-link');
  if (await lead.count()) {
    assert.ok(await lead.evaluate(a=>a.getBoundingClientRect().top < innerHeight &&
      a.getBoundingClientRect().bottom < document.querySelector('#personal-desk').getBoundingClientRect().top));
    assert.ok(!await desk.locator('.reader-list .pick-content>a').evaluateAll(
      (links,href)=>links.some(a=>a.href===href || a.hash==='#story-1'),await lead.evaluate(a=>a.href)));
  }
  if (await tab.locator('#story-2').count()) {
    for (const [key,number] of [['j',1],['j',2],['k',1]]) {
      await tab.keyboard.press(key);
      await tab.waitForSelector('#story-'+number+':focus[data-reading-current]');
    }
    await tab.keyboard.press('Control+k');
    await tab.keyboard.type('jks');
    assert.equal(await tab.inputValue('.quick-find input'),'jks');
    assert.equal(await tab.locator('#story-1 .save-story').getAttribute('aria-pressed'),'false');
    await tab.keyboard.press('Escape');
  }
  const why=desk.locator('.focus-pick .pick-why');
  if (await why.count()) {
    await why.press('Enter');
    assert.ok(await desk.locator('.pick-facts').isVisible());
    await desk.locator('.focus-pick .pick-feedback summary').click();
    await desk.locator('.pick-facts').waitFor({state:'hidden'});
    assert.equal(await why.getAttribute('aria-expanded'),'false');
    await desk.locator('.focus-pick .pick-feedback summary').click();
  }
  const drawer=desk.locator('[data-unshown]');
  if (await drawer.isVisible()) {
    const extra=drawer.locator('a').first();
    assert.ok(await extra.isHidden());
    await drawer.locator('summary').first().press('Enter');
    assert.ok(await extra.isVisible());
    await drawer.locator('summary').first().press('Enter');
  }
  const activity=tab.locator('#catchup .catch-extra');
  assert.ok(await activity.locator('[data-week-unread]').isHidden());
  await activity.locator(':scope > summary').press('Enter');
  assert.ok(await activity.locator('[data-week-unread]').isVisible());
  await activity.locator(':scope > summary').press('Enter');
  await desk.evaluate(node=>node.scrollIntoView({block:'start',behavior:'instant'}));
  if (await lead.count()) {
    await tab.waitForSelector('.lead-heading.outside-news',{state:'attached'});
    await lead.evaluate(node=>node.scrollIntoView({block:'center',behavior:'instant'}));
    await tab.waitForSelector('.lead-heading:not(.outside-news)',{state:'attached'});
  }
  const inbox=tab.locator('#important-updates');
  if (await inbox.isVisible()) {
    await inbox.locator('summary').click();
    const alerts=inbox.locator('ol>li');
    const count=await alerts.count();
    const title=await alerts.first().locator('a').first().innerText();
    for (const action of ['标为已读','忽略']) {
      await alerts.first().getByRole('button',{name:new RegExp('^'+action)}).click();
      assert.equal(await alerts.count(),count-1);
      await tab.locator('.major-notice button').click();
      assert.equal(await alerts.first().locator('a').first().innerText(),title);
    }
    await inbox.locator('summary').click();
  }
  const brief=tab.locator('#story-1 .quick-tools button');
  if (await brief.count()) {
    assert.equal(await brief.getAttribute('aria-expanded'),'false');
    await tab.locator('#story-1 .summary').first().click({position:{x:6,y:7}});
    assert.equal(await brief.getAttribute('aria-expanded'),'true');
    await brief.press('Enter');
    assert.equal(await brief.getAttribute('aria-expanded'),'false');
    await tab.locator('.lead-heading [data-mode="full"]').click();
    await tab.reload();
    await desk.waitFor();
    assert.equal(await tab.locator('.lead-heading [data-mode="full"]').getAttribute('aria-pressed'),'true');
  }
  const pastStory=tab.locator('.past-story.has-impact').first();
  if (await pastStory.count() && await tab.locator('.lead-heading [data-mode=quick]').count()) {
    await tab.locator('.lead-heading [data-mode=quick]').click();
    await pastStory.locator('.read-toggle').click();
    assert.equal(await pastStory.locator('.summary').isVisible(),false);
    await pastStory.locator('.past-more').click();
    assert.ok(await pastStory.locator('.summary').isVisible());
    await pastStory.locator('.read-toggle').click();
    await tab.locator('.lead-heading [data-mode=full]').click();
  }
  const short=desk.locator('.short-pick').first();
  if (await short.count()) {
    await short.locator('.pick-toggle').click();
    assert.equal(await short.locator('.pick-toggle').getAttribute('aria-expanded'),'true');
    await short.locator('.pick-toggle').click();
  }
  const job=desk.locator('[data-work-job]');
  await desk.locator('[data-work-view="try"]').focus();
  await tab.keyboard.press('Enter');
  assert.equal(await desk.getAttribute('data-work-mode'),'try');
  await job.selectOption('local');
  await tab.reload();
  await desk.waitFor();
  assert.equal(await job.inputValue(),'local');
  // Restoring topic choices must not overwrite the separate work-purpose filter.
  await tab.goto(site+'following/#preferences');
  const preference=tab.locator('#preferences [data-work-job]');
  await preference.waitFor();
  assert.equal(await preference.inputValue(),'local');
  await preference.selectOption('automate');
  assert.equal(await preference.inputValue(),'automate');
  const topic=tab.locator('#preferences select[data-interest]').first();
  await topic.selectOption('less');
  assert.equal(await preference.inputValue(),'automate');
  await topic.selectOption('');
  await tab.reload();
  await preference.waitFor();
  assert.equal(await preference.inputValue(),'automate');
  await tab.goto(site);
  await desk.waitFor();
  assert.equal(await job.inputValue(),'automate');
  await desk.locator('[data-work-view="signals"]').click();
  assert.equal(await desk.locator('.reader-list').isVisible(),false);
  await desk.locator('[data-work-clear]').click();
  assert.equal(await job.inputValue(),'');
  const pairs=await desk.locator('.work-path').evaluateAll(cards=>cards.map(c=>[...c.querySelectorAll('time')].map(t=>t.dateTime)));
  assert.ok(pairs.every(pair=>pair.length===2 && pair[0]!==pair[1]));
  await desk.locator('[data-work-view="daily"]').click();
  const useful=desk.locator('.work-helpful').first();
  if (await useful.count()) {
    const headlines=desk.locator('.reader-reason+a');
    const before=await headlines.allTextContents();
    await useful.click();
    assert.deepEqual(await headlines.allTextContents(),before);
    assert.ok(await useful.evaluate(b=>b===document.activeElement));
    assert.equal(await desk.locator('.work-helpful[aria-pressed=true]').count(),1);
    await desk.locator('[data-reader-status] button').click();
    assert.equal(await desk.locator('.work-helpful[aria-pressed=true]').count(),0);
  }
  const first=desk.locator('li[data-kind]').first();
  if (await first.count()) {
    const original=await first.locator('.reader-reason+a').getAttribute('href');
    await first.locator('.pick-feedback summary').click();
    await first.locator('button[aria-label^="不感兴趣 "]').first().click();
    assert.ok(!await desk.locator('.reader-reason+a').evaluateAll((items,url)=>items.some(a=>a.href===url),original));
    await desk.locator('[data-reader-status] button').click();
    assert.equal(await first.locator('.reader-reason+a').getAttribute('href'),original);
  }
  await tab.goto(site+'?desk=signals#personal-desk');
  await desk.waitFor();
  assert.equal(await desk.getAttribute('data-work-mode'),'signals');
  await desk.locator('[data-work-view="daily"]').click();
  assert.equal(new URL(tab.url()).searchParams.has('desk'),false);
  await tab.keyboard.press('Control+k');
  await tab.fill('.quick-find input','Docs');
  await tab.waitForSelector('#quick-results [data-kind="网站"]');
  await tab.keyboard.press('Escape');
  await tab.click('#desk-open');
  await tab.uncheck('[aria-label="展示我的必读"]');
  await tab.click('[data-apply]');
  assert.equal(new URL(tab.url()).hash,'');
  await tab.reload();
  assert.ok(await tab.locator('[data-recommend][data-desk-fold]').count());
  await pc.evaluate(async()=>{
    const index=await window.briefIndex();
    const key=Object.keys(index.rows).find(k=>k.startsWith('issues/'));
    window.briefStore.setSaved(key,true);
  });
  await note(pc,'local');
  assert.equal(libraryCalls,0);
  await enable(pc);
  const phone=await device(390);
  await enable(phone);
  assert.equal(await phone.inputValue('.shelf-editor textarea'),'local');
  await note(phone,'mobile');
  await phone.click('[data-reconcile]');
  await phone.waitForFunction(()=>document.querySelector('#sync-info').textContent.startsWith('已同步'));
  await pc.fill('.shelf-editor textarea','desktop');
  await pc.click('[data-reconcile]');
  await pc.waitForSelector('#sync-conflicts button');
  assert.match(await pc.innerText('#sync-conflicts'),/mobile/);
  await pc.getByText('保留云端版本').click();
  await pc.waitForFunction(()=>document.querySelector('.shelf-editor textarea').value==='mobile');
  assert.equal(writes,4);
  await pc.click('#web-disconnect');
  await tab.waitForSelector('#web-strip',{state:'hidden'});
  await phone.goto(site+'following/');
  await phone.waitForSelector('#my-tracks:not([hidden])');
  await phone.fill('#keyword','vLLM');
  await phone.click('#keyword-form button');
  await phone.waitForSelector('.watch-chip');
  await phone.waitForSelector('#my-week:not([hidden])');
  assert.ok(await phone.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await phone.goto(site+'developers/radar/');
  const launch=phone.locator('.tech-panel:visible .tech-actions a').first();
  if (await launch.count()) {
    const card=phone.locator('.tech-panel:visible').first();
    assert.ok(await launch.evaluate(a=>a.getBoundingClientRect().bottom<innerHeight));
    await card.locator('.action-menu summary').click();
    assert.ok(await card.locator('[data-compare-id]').isVisible());
    await phone.keyboard.press('Escape');
    await card.locator('.tech-details summary').click();
    assert.ok(await card.locator('.tech-details ul').isVisible());
    await card.locator('.tech-details summary').click();
  }
  const projectSearch=phone.locator('.radar-search input');
  if (await projectSearch.count()) {
    await phone.locator('.project-options>summary').click();
    const view=phone.locator('[data-layout=compact]');
    await view.click();
    assert.equal(await view.getAttribute('aria-pressed'),'true');
    await phone.locator('[data-layout=large]').click();
    await phone.locator('[name=kind]').selectOption('demo');
    assert.equal(new URL(phone.url()).searchParams.get('trial'),'demo');
    await phone.keyboard.press('Escape');
    await phone.locator('.radar-result button').click();
    const first=phone.locator('.tech-panel:visible .project-name').first();
    await projectSearch.fill((await first.innerText()).split('/').at(-1).trim());
    await first.waitFor();
    assert.ok(await first.evaluate(e=>e.getBoundingClientRect().top<innerHeight));
  }
  await phone.goto(site);
  await phone.waitForSelector('#mobile-signals .pulse');
  const board=phone.locator('#mobile-signals .pulse');
  assert.ok(await board.locator('li:visible').count()<=3);
  assert.ok(await board.evaluate(b=>b.getBoundingClientRect().top<document.querySelector('#earlier').getBoundingClientRect().top));
  await phone.setViewportSize({width:1280,height:850});
  await phone.waitForSelector('.home-columns > .daily-side .pulse');
  assert.equal(await phone.locator('#community').count(),1);
  await phone.setViewportSize({width:390,height:850});
  await board.waitFor();
  const growth=board.locator('.pulse-stats').first();
  if (await growth.count()) {
    await growth.locator('summary').press('Enter');
    assert.match(await growth.locator('small').innerText(),/小时/);
    await growth.locator('summary').press('Enter');
    assert.ok(await growth.locator('small').isHidden());
  }
  const totalHot=await board.locator('li').count();
  await phone.click('#desk-open');
  await phone.click('[data-area=side]');
  await phone.locator('[data-panel=pulse] select').selectOption('0');
  await phone.click('[data-apply]');
  await phone.reload();
  await board.waitFor();
  assert.equal(await board.locator('li:visible').count(),totalHot);
  await phone.goto(site+'catchup/?view=mix&range=7&mode=brief');
  const filters=phone.locator('.catch-filters');
  assert.equal(await filters.evaluate(el=>el.open),false);
  await filters.locator('summary').click();
  await phone.click('[data-span="3"]');
  assert.equal(new URL(phone.url()).searchParams.get('range'),'3');
  await phone.click('[data-span="7"]');
  await filters.locator('[data-close-filters]').click();
  assert.equal(await filters.evaluate(el=>el.open),false);
  const group=phone.locator('#news-updates .catch-list > article:visible');
  const meter=phone.locator('.batch-progress progress:visible');
  if (await meter.count()) {
    const titles=await group.locator('h2').allTextContents();
    assert.ok(titles.length>0 && titles.length<=5);
    await phone.click('[data-mark-all]');
    assert.equal(await group.count(),0);
    assert.equal(await meter.evaluate(b=>b.value),titles.length);
    await phone.click('[data-undo-read]');
    assert.deepEqual(await group.locator('h2').allTextContents(),titles);
  }
  // Previewing a title is a temporary hint only for the mixed short batch.
  await tab.goto(site);
  await tab.locator('.desk-peek').filter({hasText:'我的必读'}).click();
  const preview=tab.locator('#personal-desk .reader-list .pick-content>a').first();
  await preview.waitFor();
  await preview.scrollIntoViewIfNeeded();
  const path=await preview.evaluate(a=>a.href.slice(document.querySelector('.brand').href.length));
  if (/^(issues|developers\/projects)\//.test(path)) {
    await tab.waitForFunction(key=>JSON.parse(sessionStorage.getItem(document.querySelector('.brand').href+
      '#previewed-headlines')||'[]').some(([id])=>id===key),path);
  }
  await tab.goto(site+'catchup/?view=mix&mode=brief&range=7');
  const entry=tab.locator('.catch-list article:visible').first();
  if (await entry.count()) {
    const id=await entry.locator('h2 a').evaluate(a=>a.href.slice(document.querySelector('.brand').href.length));
    await tab.evaluate(key=>sessionStorage.setItem(document.querySelector('.brand').href+
      '#previewed-headlines',JSON.stringify([[key,Date.now()]])),id);
    await tab.reload();
    const rows=tab.locator('.catch-list article:visible');
    if (await rows.count()>1) {
      assert.notEqual(await rows.first().locator('h2 a').evaluate(a=>a.href),new URL(id,site).href);
    }
    await tab.locator('.catch-filters summary').first().click();
    await tab.locator('[data-mode-read=unread]').click();
    assert.ok(await tab.locator('.catch-list article:visible h2 a').evaluateAll((links,key)=>
      links.some(a=>a.href===new URL(key,document.querySelector('.brand').href).href),id));
  }
  await checkProgress();
  await checkPreferences();
  await checkResume();
  await checkArrivalQueue();
  for (const width of [1280,390]) await checkPersonalWeek(width);
  for (const width of [1280,390]) await checkInbox(width);
  for (const width of [1280,390]) await checkVersions(width);
  for (const width of [1280,390]) await checkTools(width);
  for (const width of [1280,390]) await checkFlashes(width);
  for (const width of [1280,390]) await checkProjectBookmarks(width);
  for (const width of [1280,768,390]) await checkHomeViews(width);
  assert.deepEqual(errors,[]);
  console.log('Reader, cross-device progress, mock GitHub and Worker passed. Both home layouts passed at desktop, tablet and phone widths.');
} finally {await browser.close();}
