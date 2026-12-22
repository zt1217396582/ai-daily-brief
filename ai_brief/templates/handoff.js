// One shared entry point for the classic edition, reader and project pages.
(() => {
  const store=window.briefStore,main=document.querySelector('#main');
  if (!main || !store || window.briefHandoff || !window.briefIndex) return;
  const {home,metadata,setSaved,saved,saveMeta}=store, local=home+'#recent-reading';
  const device=()=>matchMedia('(max-width:760px)').matches?'phone':'desktop';
  const label=row=>row.caption?.[0] || row.title;
  const project=id=>'developers/#saved:'+id;
  const keyFor=raw=>/^\d{1,20}$/.test(raw)?project(raw):raw.replace(/\/(item-[0-9a-f]{16})\/$/,'/#$1');
  function recent(){
    let here=[];
    try {here=JSON.parse(localStorage.getItem(local)||'[]');} catch {}
    const byKey=new Map();
    for (const point of [...(Array.isArray(here)?here:[]),...window.briefResume?.history()||[]]
        .filter(p=>p?.[1]?.key).sort((a,b)=>b[2]-a[2])) {
      if (!byKey.has(point[1].key)) byKey.set(point[1].key,point);
    }
    // Progress-only records have no device, section or filter provenance.
    // Fill empty slots only. A read flag must never displace an actual checkpoint.
    for(const point of window.briefProgressSync?.history?.()||[]) {
      if(!byKey.has(point[1].key)) byKey.set(point[1].key,point);
    }
    return [...byKey.values()].slice(0,3);
  }
  function remember(value){
    const at=Date.now(), key=value.key;
    try {
      const previous=JSON.parse(localStorage.getItem(local)||'[]');
      const list=[['position',{...value,baseline:[]},at],...previous.filter(p=>p[1].key!==key)].slice(0,3);
      localStorage.setItem(local,JSON.stringify(list));
      localStorage.setItem(home+'#inbox-position',key);
      localStorage.setItem(home+'#inbox-position-at',String(at));
    } catch {}
    window.briefResume?.save(value);
    schedule();
  }
  function fromPage(raw,el){
    const key=keyFor(String(raw));
    if (!/^(?:developers\/#saved:\d{1,20}|issues\/\d{4}-\d\d-\d\d\/#item-[a-f0-9]{16}|references\/[a-f0-9]{18})$/.test(key)) return;
    const panel=el.querySelector('.version-delta[open]')?'update':el.querySelector('details[open]')?'impact':'start';
    remember({key,device:device(),panel,range:'7',scope:'all',onlyUnread:false,baseline:[]});
  }
  const node=(tag,text='',cls='')=>{
    const el=document.createElement(tag);
    if (tag==='button') el.type='button';
    el.textContent=text;el.className=cls;return el;
  };
  const paused=key=>saved(key) && metadata(key).stage==='准备尝试';
  const controls=new Map();
  function updateButton(button,key){
    const item=saved(key)&&metadata(key), pending=item?.stage==='准备尝试';
    button.textContent=pending?'✓ 已留到电脑':'留到电脑试';
    button.setAttribute('aria-pressed',String(pending));
    button.title=pending?'从待试清单移除，保留收藏和笔记':'保存到收藏的「准备尝试」清单';
    button.hidden=!!item?.stage && !['稍后阅读','想试试','准备尝试'].includes(item.stage);
  }
  function attach(parent,key){
    if (!parent || !key || parent.querySelector('.desk-later')) return;
    const button=node('button','','desk-later');
    const status=node('span','','handoff-status');
    status.setAttribute('role','status');
    parent.append(button,status);
    controls.set(button,key);
    updateButton(button,key);
    button.onclick=()=>{
      try {
        const undo=paused(key);
        if (!saved(key)) setSaved(key,true);
        saveMeta(key,{stage:undo?'稍后阅读':'准备尝试'});
        updateButton(button,key);
        status.replaceChildren();
        if (!undo && !window.briefLibraryEnabled?.()) {
          const a=node('a','仅本机 · 开启收藏同步');
          a.href=home+'saved/#library-sync';status.append(a);
        } else status.textContent=undo?'已移回稍后阅读':'已加入待试清单';
        window.dispatchEvent(new CustomEvent('brief:stage',{detail:key}));
      } catch { status.textContent='未能保存，请检查浏览器存储'; }
    };
  }
  window.briefHandoff={remember,fromPage,attach,recent};
  const tray=node('details','','handoff-tray'), title=node('summary'), body=node('div');
  tray.hidden=true;tray.append(title,body);
  let frame,index;
  function schedule(){
    if (!frame) frame=requestAnimationFrame(()=>{frame=0;draw().catch(()=>{});});
  }
  function entry(key,row,point){
    const line=node('div','','handoff-line'), a=node('a',label(row));
    const url=new URL(row.url,home);
    if (url.protocol!=='https:' && url.origin!==location.origin) return;
    a.href=url.href;
    if (url.origin!==location.origin) a.rel='noreferrer';
    a.onclick=e=>{
      if(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const chosen=point || ['position',{key,scope:'all',onlyUnread:false,panel:'start',range:'7'},0];
      if(!window.dispatchEvent(new CustomEvent('brief:continue',{detail:chosen,cancelable:true}))) {
        e.preventDefault();tray.open=false;
      }
    };
    line.append(a);
    if(point) {
      const source=point[1].device==='recent'?'已读记录':point[1].device==='phone'?'手机':'电脑';
      line.append(node('small',source+' · '+new Date(point[2]).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})));
    } else {
      const done=node('button','完成试用');
      done.onclick=()=>{try{saveMeta(key,{stage:'已经验证'});schedule();}catch{done.textContent='保存失败'}};
      line.append(done);
    }
    body.append(line);
  }
  async function draw(){
    for(const [btn,key] of controls) if(btn.isConnected) updateButton(btn,key);else controls.delete(btn);
    if (!tray.isConnected) return;
    const history=recent();
    if (!history.length && !index && !Object.keys(localStorage).some(k=>k.startsWith(home+'#reading:'))) return;
    index ||= (await window.briefIndex()).rows;
    const points=history.filter(p=>index[p[1].key]);
    const pending=Object.keys(index).filter(paused).sort((a,b)=>(metadata(b).time||0)-(metadata(a).time||0));
    const anchor=main.querySelector('.dense-list .dense-detail,.story:target');
    const oldTop=anchor?.getBoundingClientRect().top;
    tray.hidden=!points.length && !pending.length;
    if (anchor && oldTop<innerHeight && oldTop>0) {
      const shift=anchor.getBoundingClientRect().top-oldTop;
      if (Math.abs(shift)>1) window.scrollBy({top:shift,behavior:'instant'});
    }
    if (tray.hidden) return;
    title.textContent=[pending.length?'留到电脑试 '+pending.length:'',points.length?'最近阅读 '+points.length:''].filter(Boolean).join('　·　');
    body.replaceChildren();
    if (pending.length) {
      body.append(node('b','准备尝试'));
      for (const k of pending.slice(0,5)) entry(k,index[k]);
      if (pending.length>5) {
        const more=node('a','查看全部收藏 →');more.href=home+'saved/';body.append(more);
      }
    }
    if(points.length) body.append(node('b','最近阅读'));
    for(const point of points)entry(point[1].key,index[point[1].key],point);
  }
  document.addEventListener('DOMContentLoaded',()=>{
    const dense=main.querySelector('#dense-reader'), intro=main.querySelector('.mast,.dev-mast,.project-intro');
    if (dense) dense.before(tray);
    else if (intro) intro.after(tray);
    else if (main.querySelector('[data-repo-id],.story,#library-sync')) main.prepend(tray);
    for(const b of main.querySelectorAll('article.story .read-toggle[data-read-key]')){
      const details=b.closest('article').querySelector('.story-details');
      attach(details || b.parentElement,keyFor(b.dataset.readKey));
    }
    for(const el of main.querySelectorAll('[data-repo-id][data-project-at]')){
      const actions=el.querySelector('.project-info,.tech-details,.project-intro-title,.project-shortcuts');
      if(actions) attach(actions,project(el.dataset.repoId));
    }
    schedule();
  });
  for(const event of ['brief:stage','brief:saves','brief:annotation','brief:resume','storage','pageshow'])
    window.addEventListener(event,schedule);
})();
