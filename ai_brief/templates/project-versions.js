// Two clocks matter here. Arrival drives unread state. Publication orders releases.
(() => {
  const valid=v=>v?.tag && /^https?:\/\//i.test(v.url) && Number.isFinite(Date.parse(v.published));
  function delta(versions=[],at,read=0) {
    const entries=versions.filter(v=>valid(v) && Date.parse(v.at)<=Date.parse(at))
      .sort((a,b)=>Date.parse(b.published)-Date.parse(a.published));
    const additional=read>0 ? entries.filter(v=>Date.parse(v.at)>read) : [];
    const candidates=additional.length ? additional : entries;
    const latest=candidates.find(v=>v.stable)||candidates[0];
    if (!latest) return null;
    // Compare like with like. Backports and different packages are separate notices.
    const comparable=v=>v.stable===latest.stable && v.line===latest.line && v.tag!==latest.tag;
    const prior=entries.find(v=>comparable(v) && (!additional.length || Date.parse(v.at)<=read));
    const leading=v=>v.tag.slice(v.line.length).match(/^\d+(?:\.\d+)*/)?.[0].split('.').map(Number)||[];
    const a=leading(latest), b=prior ? leading(prior) : [];
    const changed=a.findIndex((n,i)=>n!==b[i]);
    const pair=prior && Date.parse(prior.published)<Date.parse(latest.published) &&
      a.length===b.length && changed>=0 && a[changed]>b[changed] ? prior : null;
    const status=latest.stable?'正式版':'预览版';
    return {latest,pair,status,entries,additional,label:status+' '+(pair?pair.tag+' → ':'')+latest.tag};
  }
  function compareUrl(a,b) {
    if (!a || !b) return '';
    const match=v=>v.url.match(/^(https:\/\/github\.com\/[\w.-]+\/[\w.-]+)\/releases\/tag\/([^?#]+)$/);
    const x=match(a), y=match(b);
    if (!x || !y || x[1]!==y[1] || ![a,b].every(v=>/^[\w.@+-]+$/.test(v.tag) && !v.tag.includes('..'))) return '';
    if (x[2]!==a.tag || y[2]!==b.tag) return '';
    return x[1]+'/compare/'+encodeURIComponent(a.tag)+'...'+encodeURIComponent(b.tag);
  }
  function panel(change,expanded=false) {
    if (!change) return;
    const {latest,pair,entries,additional,label}=change, count=additional.length;
    const el=(tag,text='',cls='')=>{
      const node=document.createElement(tag);
      node.textContent=text;
      if (cls) node.className=cls;
      return node;
    };
    const link=(url,title)=>{
      const a=el('a',title+' ↗');
      a.href=url; a.target='_blank'; a.rel='noopener noreferrer';
      return a;
    };
    const box=el('details','','version-delta'), heading=el('summary');
    box.open=expanded;
    if (count) heading.append(el('span','上次读后 +'+count,'version-new'));
    heading.append(el('strong',label));
    box.append(heading);
    const notes=el('div','','version-list');
    box.append(notes);
    const diff=compareUrl(pair,latest);
    const ordered=[latest,...entries.filter(v=>v!==latest && additional.includes(v)),
      ...entries.filter(v=>v!==latest && !additional.includes(v))];
    const more=el('details','','version-more');
    more.append(el('summary','其余 '+(ordered.length-1)+' 条发布记录'));
    for (const [i,v] of ordered.entries()) {
      const row=el('div','','version-release');
      const info=el('div','','version-line');
      info.append(link(v.url,i?(v.stable?'正式版 ':'预览版 ')+v.tag:'发布说明'),el('span',v.published.slice(0,10)+' 发布'));
      if (i===0 && diff) info.append(link(diff,'对比代码'));
      if (i && additional.includes(v)) info.append(el('span','新收录','version-new'));
      row.append(info);
      if (v.at.slice(0,10)!==v.published.slice(0,10)) row.append(el('small',v.at.slice(0,10)+' 收录'));
      if (v.text || v.quote) row.append(el('p',v.text||'原文摘录 · '+v.quote));
      if (!i) {
        const body=v.text||v.quote||'';
        const cue=!v.stable ? '先用独立环境试预览版，保留当前正式版。' :
          /breaking change|deprecat|migration|不兼容|迁移|弃用/i.test(body) ?
            '发布说明涉及兼容性，先核对迁移步骤。' :
          !body ? '本站只收录了版本信息，试用前先核对发布说明。' : '';
        if (cue) row.append(el('p',cue,'version-cue'));
      }
      (i?more:notes).append(row);
    }
    if (ordered.length>1) notes.append(more);
    return box;
  }
  window.briefVersions={delta,panel,compareUrl};
})();
