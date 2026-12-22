(() => {
  const script = document.currentScript;
  const status = document.querySelector('[data-reader-status]');
  const prefs = document.getElementById('preferences');
  const follow = document.querySelector('[data-following]');
  const rec = document.querySelector('[data-recommend]');
  const desk = rec?.classList.contains('personal-desk');
  const library = document.getElementById('saved-sections');
  if (!follow && !rec && !library) return;
  const {home, today, saved, metadata, setSaved} = window.briefStore;
  const preferenceKey = home + '#interests';
  const deskHistory = home + '#desk-picks-v1';
  const dayMs = 86400000;
  function message(text) { if (status) status.textContent = text; }
  function node(name, text, cls) {
    const el = document.createElement(name);
    el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }
  const glyphs={
    star:'M12 2c1.1 6.4 3.6 8.9 10 10-6.4 1.1-8.9 3.6-10 10-1.1-6.4-3.6-8.9-10-10C8.4 10.9 10.9 8.4 12 2Z',
    news:'M5 3h14v18H5zM9 8h6M9 12h6M9 16h3',
    code:'M8 7l-5 5 5 5m8-10 5 5-5 5M14 4l-4 16',
    book:'M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14',
    save:'M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4Z',
    up:'M8 10l5-8c2 0 3 1 2 4l-1 4h6a2 2 0 0 1 2 2.5l-2 7A2 2 0 0 1 18 21H8m0-11v11H3V10Z',
    plus:'M5 12h14M12 5v14', more:'M5 12h.1M12 12h.1M19 12h.1', down:'M6 9l6 6 6-6'
  };
  function icon(name) {
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    svg.setAttribute('class','desk-icon '+name);
    const path=document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d',glyphs[name]);
    svg.append(path);
    return svg;
  }
  function link(href, title) {
    const el = node('a', title);
    el.href = new URL(href, home).href;
    return el;
  }
  function button(text, action, label) {
    const el = node('button', text);
    el.type = 'button';
    if (label) el.setAttribute('aria-label', label);
    el.addEventListener('click', action);
    return el;
  }
  function readPrefs() {
    let raw;
    try { raw = JSON.parse(localStorage.getItem(preferenceKey)); } catch {}
    return {words: [], ...raw,topics:raw?.topics || {},hidden:Array.isArray(raw?.hidden)?raw.hidden:[],
      dismissed:raw?.dismissed || {}};
  }
  function setup({rows, interests, jobs={},paths={}}) {
    const watch=window.briefWatch;
    const all = Object.entries(rows).map(([key, row]) => ({...row, key,
      text: [row.title,row.summary,row.tags,row.impact].join(' ').normalize('NFKC').toLowerCase()}));
    // Legacy bookmarks have no reliable creation date. Start tracking from
    // the first local visit, without counting them as additions this week.
    for (const row of all) {
      if (saved(row.key) && !metadata(row.key).seen) {
        try { window.briefStore.saveMeta(row.key, {seen:today()}); }
        catch { message('存储空间不足，暂时无法记录收藏进展。'); }
      }
    }
    let options = readPrefs();
    const back=performance.getEntriesByType('navigation')[0]?.type==='back_forward' && history.state?.briefDesk;
    const requested=back?.mode || new URL(location.href).searchParams.get('desk');
    let mode=['daily','try','signals'].includes(requested) ? requested : 'daily';
    const skipped=new Set(Array.isArray(back?.skipped) ? back.skipped : []);
    let pageKeys=[], rewind=false;
    const filters=document.querySelectorAll('[data-work-job]');
    for (const filter of filters) {
      for (const [key,name] of Object.entries(jobs)) filter.add(new Option(name,key));
      filter.addEventListener('change',()=>changeJob(filter.value));
    }
    function changeJob(job) {
      options.job=job;
      skipped.clear();
      persist(job?'已选择「'+jobs[job]+'」 · 保存在此浏览器':'已恢复全部用途');
    }
    function switchPicks() {
      refresh();
      const panel=rec.querySelector(mode==='signals'?'.work-signals':'.reader-list');
      if (panel?.animate && matchMedia('(prefers-reduced-motion: no-preference)').matches) {
        panel.animate([{opacity:.55,transform:'translateY(4px)'},{opacity:1,transform:'none'}],
          {duration:190,easing:'ease-out'});
      }
    }
    if (desk) {
      for (const tab of rec.querySelectorAll('[data-work-view]')) {
        tab.addEventListener('click',()=>{
          mode=tab.dataset.workView;
          const url=new URL(location.href);
          if (url.searchParams.has('desk')) {
            if (mode==='daily') url.searchParams.delete('desk');
            else url.searchParams.set('desk',mode);
            try { history.replaceState(history.state,'',url); } catch {}
          }
          skipped.clear();
          message('');
          switchPicks();
        });
      }
      rec.querySelector('[data-work-clear]').onclick=()=>{changeJob('');rec.querySelector('select').focus({preventScroll:true});};
      rec.querySelector('[data-work-next]').onclick=()=>{
        if (rewind) skipped.clear();
        else pageKeys.forEach(key=>skipped.add(key));
        message('');
        switchPicks();
        const first=rec.querySelector('.reader-list a') || rec.querySelector('[aria-pressed=true]');
        first?.focus({preventScroll:true});
        rec.scrollIntoView({block:'nearest'});
      };
    }
    const newest = all.reduce((day, r) => day > r.day ? day : r.day, '1970-01-01');
    const cutoff = Date.parse(newest) - 13 * dayMs;
    const inbox = document.getElementById('important-updates');
    const notice = document.querySelector('.major-notice');
    const majorKeys = new Set(all.filter(r=>r.milestone).map(r=>r.flash?r.key:r.url));
    function showUpdates() {
      if (inbox && !inbox.hidden && location.hash==='#important-updates') {
        inbox.open=true;
        inbox.scrollIntoView({block:'start',behavior:'instant'});
      }
    }
    if (inbox) window.addEventListener('hashchange',showUpdates);
    function readChange(row) {
      if (row.repoId && window.projectProgress) return window.projectProgress.seen(row.repoId,row.readAt || row.day);
      return window.briefReading?.read(row.flash?row.key:row.url,row.day,row.late) ?? !!metadata(row.key).read;
    }
    function refreshChanges(items) {
      if (!inbox) return;
      const rank=window.briefRank.changePriority;
      const rows=items.filter(r=>rank(r)>0).sort((a,b)=>rank(b)-rank(a) || b.score-a.score);
      inbox.hidden=!rows.length;
      inbox.querySelector('[data-major-count]').textContent=rows.length+' 条未读';
      const list=inbox.querySelector('ol');
      list.replaceChildren();
      function feedback(text, undo, position) {
        notice.textContent=text+' ';
        if (undo) notice.append(button('撤销',()=>{
          notice.textContent='';
          undo();
          (list.children[position]?.querySelector('a') || inbox.querySelector('summary')).focus({preventScroll:true});
        }));
        const next=list.children[Math.min(position,list.children.length-1)];
        (next?.querySelector('a') || notice).focus({preventScroll:true});
      }
      rows.forEach((r,i)=>{
        const li=node('li','');
        const title=link(r.url,r.title);
        const meta=node('span',r.day.slice(5)+' · '+r.milestone.label+' · '+(r.proof>1?r.proof+' 个出处':'有官方依据'));
        const content=node('div','');
        content.append(meta,title);
        if (r.timeline) {
          const path=link(r.timeline,'查看进展时间线 →');
          path.className='major-history';
          content.append(path);
        }
        const done=button('标为已读',()=>{
          try {
            const key=r.flash?r.key:r.url;
            window.briefReading.set(key,true);
            feedback('已从未读移出',()=>window.briefReading.set(key,false),i);
          } catch { feedback('浏览器未能保存阅读进度',null,i); }
        },'标为已读 · '+r.title);
        const ignore=button('忽略',()=>{
          options=readPrefs();
          options.hidden=[...new Set([...options.hidden,r.key])];
          try { localStorage.setItem(preferenceKey,JSON.stringify(options)); window.dispatchEvent(new Event('brief:preferences-edit')); }
          catch { options=readPrefs();feedback('浏览器未能保存偏好',null,i);return; }
          refresh();
          feedback('已忽略本条，不影响同类推荐',()=>{
            options=readPrefs();
            options.hidden=options.hidden.filter(k=>k!==r.key);
            persist('已恢复这条进展');
          },i);
        },'忽略本条 · '+r.title);
        li.append(content,done,ignore);
        list.append(li);
      });
      window.dispatchEvent(new Event('brief:inbox'));
    }
    function current(key) {
      const setting = options.topics[key];
      return setting?.until && setting.until <= today() ? '' : setting?.mode || '';
    }
    function persist(text,undo,display=refresh) {
      try { localStorage.setItem(preferenceKey, JSON.stringify(options)); window.dispatchEvent(new Event('brief:preferences-edit')); }
      catch { options = readPrefs(); text = '当前浏览器无法保存偏好。'; undo=null; }
      message(text);
      display();
      if (undo && status) status.append(' ',button('撤销',()=>{
        options=readPrefs();
        undo();
        persist('已撤销',null,display);
      }));
    }
    function preferences() {
      if (!Object.hasOwn(jobs,options.job)) options.job='';
      for (const filter of filters) filter.value=options.job;
      if (!prefs) return;
      prefs.hidden = false;
      prefs.querySelector('summary span').textContent = ' · ' + Object.keys(interests).filter(key => current(key) === 'follow').length + ' 个方向';
      for (const s of prefs.querySelectorAll('select[data-interest]')) {
        s.value = current(s.dataset.interest);
        s.parentElement.dataset.mode = s.value;
      }
      document.querySelector('[data-restore]').hidden = !options.hidden.length;
      prefs.querySelector('[data-learn]').checked=options.learn!==false;
    }
    if (prefs) {
      prefs.open = location.hash === '#preferences';
      window.addEventListener('hashchange',()=>{ if (location.hash==='#preferences') prefs.open=true; });
      prefs.addEventListener('change', e => {
        if (e.target.hasAttribute('data-learn')) {
          options.learn=e.target.checked;
          persist(options.learn?'已启用本机兴趣学习':'已停止根据有用标记、收藏、试用和隐藏记录调整排序');
          return;
        }
        const key = e.target.dataset.interest;
        if (!key) return;
        const mode = e.target.value;
        const until = mode === 'mute' ? today(Date.now() + 14 * dayMs) : '';
        options.topics[key] = {mode, until};
        persist(interests[key] + (until ? ' 将在 ' + until + ' 恢复推荐' : ' 偏好已保存'));
      });
      prefs.querySelector('#reset-interest').addEventListener('click', () => {
        try { localStorage.removeItem(deskHistory); } catch {}
        options = {...options,topics:{},job:"",hidden:[],dismissed:{},helpful:{},trial:{},learn:true};
        persist('已恢复默认推荐，关注、收藏和笔记已保留');
      });
      document.querySelector('[data-restore]').addEventListener('click', () => {
        options.hidden = [];
        options.dismissed = {};
        persist('已恢复隐藏的条目');
      });
    }
    const tracker=watch.mount({all,button,link,node,message,options:()=>options,save:persist,refresh});
    const week=window.briefWeekly?.({all,newest,interests,jobs,paths,node,link,button,message,useful});
    function hide(row,focus) {
      options.hidden=[...new Set([...options.hidden,row.key])];
      options.dismissed[row.key]=today();
      persist('已隐藏「'+row.title+'」',()=>{
        options.hidden=options.hidden.filter(k=>k!==row.key);
        delete options.dismissed[row.key];
      });
      focus();
    }
    function useful(row,name='') {
      const marked=()=>{
        const when=options.helpful?.[row.key];
        return !!when && when<=today() && Date.parse(today())-Date.parse(when)<14*dayMs;
      };
      const control=button('',()=>{
        const prior=options.helpful;
        const history=Object.entries(prior || {}).filter(([,d])=>d<=today() && Date.parse(today())-Date.parse(d)<14*dayMs);
        const active=marked();
        options.helpful=Object.fromEntries(history.slice(-99));
        if (active) delete options.helpful[row.key];
        else options.helpful[row.key]=today();
        // Keep the current page and keyboard focus stable. Apply learning at the next selection.
        persist(active?'已取消标记':'已标为有用，接下来两周优先考虑相似用法。',()=>{
          options.helpful=prior;
        },paint);
      });
      function paint() {
        const active=marked();
        const label=(name?name+' · ':'')+(active?'有用 ✓':'有用');
        const caption=control.querySelector('span');
        if (caption) {caption.textContent=label;control.title=label;}
        else control.textContent=label;
        control.setAttribute('aria-label',(active?'取消标记有用 ':'标记有用 ')+row.title);
        control.setAttribute('aria-pressed',String(active));
      }
      control.className='work-helpful';
      paint();
      return control;
    }
    function feedback(row,focus) {
      const panel=node('details','','pick-feedback');
      panel.append(node('summary','调整推荐'));
      const actions=node('div','','feedback-choices');
      const topic=row.rank.topic;
      for (const r of [row,row.match].filter(Boolean)) {
        const name=r.repoId?r.title.split('/').at(-1):'';
        if (row.match && options.learn!==false) actions.append(useful(r,name));
        if (r.repoId && (row.match || !desk)) {
          actions.append(button('想试试 '+name,()=>{
            try {
              if (!saved(r.key)) setSaved(r.key,true);
              window.briefStore.saveMeta(r.key,{stage:'想试试'});
              window.dispatchEvent(new CustomEvent('brief:stage',{detail:r.key}));
              message('已收藏 '+name+'，并标记为想试试');
            } catch { message('未能保存项目状态，请检查浏览器存储。'); }
            focus();
          },'想试试 '+r.title));
        }
        if (row.match) {
          actions.append(button('收藏 '+name,()=>{
            try { setSaved(r.key,true); message('已收藏 '+name); }
            catch { message('未能保存收藏'); }
            focus();
          },'收藏 '+r.title));
        }
        actions.append(button(row.match?'隐藏 '+name:'不感兴趣',()=>hide(r,focus),'不感兴趣 '+r.title));
      }
      const job=row.rank.job;
      if (job && jobs[job] && options.job!==job) {
        actions.append(button('只看「'+jobs[job]+'」',()=>{
          changeJob(job);
          focus();
        }));
      }
      if (topic && interests[topic]) {
        for (const [mode,label] of [['follow','多看'],['less','少看']]) {
          if (current(topic)===mode) continue;
          const text=label+'「'+interests[topic]+'」';
          actions.append(button(text,()=>{
            const old=options.topics[topic];
            options.topics[topic]={mode,until:''};
            persist('已设置'+text,()=>{
              if (old) options.topics[topic]=old;
              else delete options.topics[topic];
            });
            focus();
          }));
        }
      }
      panel.append(actions);
      return panel;
    }
    function formatPick(content,row,feature) {
      const headline=content.querySelector('a');
      if (row.anchor) {
        headline.setAttribute('href','#'+row.anchor);
        if (feature) {
          const jump=node('div','','pick-links');
          const article=link(row.url,'阅读报道 ↓');
          article.setAttribute('href','#'+row.anchor);
          jump.append(article);
          content.append(jump);
        } else headline.append(document.createTextNode(' ↓'));
        content.append(node('p',row.impact || row.summary,'pick-copy'));
        return;
      }
      const short=r=>r.title.split('/').at(-1);
      if (row.repoId) {
        headline.textContent=short(row);
        headline.title=row.title;
        if (row.match) {
          const pair=link(row.match.url,short(row.match));
          pair.title=row.match.title;
          headline.after(node('span','  /  ','pair-slash'),pair);
        }
      }
      const copy=node('p',row.kind==='报道' && row.impact ? row.impact : row.summary,'pick-copy');
      if (row.match) {
        copy.replaceChildren();
        for (const r of [row,row.match]) {
          const name=short(r);
          const text=r.summary.trim();
          if (copy.childNodes.length) copy.append(node('br',''));
          copy.append(node('b',name+' '),document.createTextNode(
            text.toLowerCase().startsWith(name.toLowerCase()+' ')?text.slice(name.length+1):text));
        }
      }
      const controls=node('div','','pick-links');
      if (row.important && row.milestone.source?.startsWith('https://'))
        controls.append(link(row.milestone.source,'官方说明 ↗'));
      else if (feature && row.kind==='报道') controls.append(link(row.url,'阅读报道 →'));
      const extra=node('details','','pick-detail');
      extra.append(node('summary',row.repoId?'环境与上手':row.check?'怎么试 · 入选依据':'入选依据'));
      if (row.check) {
        extra.append(node('p','本站建议 · '+row.check.text),link(row.check.href,row.check.caption+' ↗'));
      }
      for (const r of [row,row.match].filter(Boolean)) {
        if (r.repoId) {
          const title=row.match ? short(r)+' ' : '';
          const action=feature && !row.match ? (/\/(examples?|demo)\b/i.test(r.trial)?'打开示例':'立即试用') : '试用';
          const trial=link(r.trial,title+action+' ↗');
          trial.dataset.trialKey=r.key;
          controls.append(trial);
          if (row.match) extra.append(node('strong',short(r)));
        }
        const facts=[['第一步',r.step],['适用条件',r.audience],['注意',r.caveat],['',r.kind==='报道'?r.summary:r.impact]];
        for (const [label,text] of facts) {
          if (!text || text===copy.textContent || r.practice || (mode==='try' && r.repoId && !row.match && text===r.step)) continue;
          const line=node('p',text);
          if (feature && r.repoId && label) line.prepend(node('b',label,'fact-label'));
          extra.append(line);
        }
        if (r.surge) {
          const {rank,gain,start,end}=r.surge;
          const time=s=>s.slice(5,16).replace('T',' ');
          extra.append(node('p','本周单段净增第 '+rank+' · '+time(start)+' 至 '+time(end)+' 增加 '+gain.toLocaleString()+' 星。'));
          extra.append(link('reports/#selection-review','核对观察记录 →'));
        }
        const interval=r.interval;
        if (interval?.start && interval?.end && interval?.minutes) {
          const when=s=>s.slice(5,16).replace('T',' ');
          extra.append(node('p',when(interval.start)+' 至 '+when(interval.end)+' · 净增 '+interval.gain+' 星'));
        }
        if (r.launch) {
          extra.append(node('p',r.tags));
          for (const channel of r.channels) extra.append(link(channel.url,channel.label+' ↗'));
          if (r.thread) extra.append(link(r.thread,'HN 讨论 ↗'));
        } else if (r.practice) {
          if (r.tags!==r.title) extra.append(node('p',r.tags));
          extra.append(node('p',(r.tool?'工具首见 ':'发布日期 ')+r.day+' · 核对 '+r.checked.slice(0,10)));
          if (r.thread) extra.append(link(r.thread,'查看 HN 讨论 ↗'));
        } else if (r.original && r.check?.href!==r.original) extra.append(link(r.original,r.repoId?'GitHub 仓库 ↗':'核对原文 ↗'));
      }
      if (row.match) {
        if (feature) extra.append(...controls.children);
        controls.append(link('developers/compare/?a='+row.repoId+'&b='+row.match.repoId,feature?'对比项目 →':'对比 →'));
      }
      const why=[row.reason,row.rank.basis].filter(Boolean).join(' · ');
      if (row.rank.personal>0) extra.append(node('p','本机的有用标记、收藏或试用记录提高了这类内容的推荐顺序。','minor'));
      extra.append(node('p',why+'。'+(row.growth==null?'缺少可比增长数据，按中性处理。':''),'minor'));
      if (row.launch) {
        headline.textContent=row.title;
        if (!row.important) controls.append(link(row.url,'官方说明 ↗'));
        extra.querySelector('summary').textContent='相关平台与来源';
      } else if (row.practice) {
        copy.textContent=row.step || (row.tool?'打开互动页面，在浏览器里试用。':row.tags!==row.title?row.tags:'');
        copy.hidden=!copy.textContent;
        controls.append(link(row.url,row.tool?'打开工具 ↗':'读原文 ↗'));
        extra.querySelector('summary').textContent='来源与核对';
      } else if (row.kind==='材料') {
        headline.textContent=row.summary.replace(/。$/,'');
        headline.title=row.title;
        copy.textContent=row.step;
        controls.append(link(row.url,feature?'查看教程 ↗':row.tags+' · 原教程 ↗'));
      }
      content.append(copy);
      if (mode==='try' && row.repoId && !row.match && row.step && row.step!==row.summary) {
        const start=node('p',row.step,'work-first');
        start.prepend(node('strong','第一步 '));
        content.append(start);
      }
      content.append(controls,extra);
    }
    function labelPick(content,row,feature) {
      const meta=content.querySelector('.reader-reason');
      const project=row.kind==='项目', news=row.kind==='报道';
      const kind=project?'项目':news?'报道':row.launch?'快讯':row.tool?'工具':row.tutorial?'教程':'材料';
      const label=feature ? (news?(row.day===rec.dataset.newsDate?'本期报道':'往期精选'):project?'首选项目':'精选'+kind) : kind;
      const purpose=node('strong',label,'pick-purpose');
      purpose.prepend(icon(feature?'star':project?'code':news?'news':'book'));
      meta.replaceChildren(purpose);
      meta.title=row.reason;
      if (feature) {
        const topic=row.important ? row.milestone.label : row.reason.split(' · ').at(-1);
        if (topic) meta.append(node('span',topic,'pick-topic'));
        if (row.access?.length) meta.append(node('span',row.access.join(' · '),'work-access'));
        const day=node('time',row.day.slice(5,7)+' 月 '+row.day.slice(8)+' 日');
        day.dateTime=row.day;
        meta.append(day);
      }
    }
    // Keep the first action and feedback in one row. Open supporting material below it.
    function primaryTools(item,content,actions) {
      const tools=node('div','','desk-toolbar'), bar=node('div','','pick-bar');
      const links=content.querySelector('.pick-links'), extra=content.querySelector('.pick-detail');
      if (links) bar.append(links);
      tools.append(bar);
      const feedback=actions.querySelector('.pick-feedback');
      if (extra) {
        const heading=extra.querySelector('summary');
        const facts=node('div','','pick-facts');
        facts.id='desk-first-details';
        facts.hidden=true;
        const toggle=button('',()=>{
          facts.hidden=!facts.hidden;
          toggle.setAttribute('aria-expanded',String(!facts.hidden));
          if (!facts.hidden && feedback) feedback.open=false;
        },heading.textContent);
        toggle.className='pick-why';
        const label=heading.textContent;
        const compact=label==='环境与上手'?'上手':label==='来源与核对'?'来源':label.startsWith('怎么试')?'怎么试':'依据';
        toggle.append(node('span',label.split(' · ')[0]),node('span',compact,'compact-why'),icon('down'));
        toggle.setAttribute('aria-expanded','false');
        toggle.setAttribute('aria-controls',facts.id);
        heading.remove();
        facts.append(...extra.childNodes);
        extra.remove();
        bar.append(toggle);
        tools.append(facts);
        if (feedback) feedback.ontoggle=()=>{
          if (feedback.open) {facts.hidden=true;toggle.setAttribute('aria-expanded','false');}
        };
      }
      if (feedback) {
        const summary=feedback.querySelector('summary');
        summary.title=summary.textContent;
        summary.setAttribute('aria-label',summary.textContent);
        summary.replaceChildren(icon('more'));
        tools.append(feedback);
      }
      for (const btn of actions.querySelectorAll('button')) {
        const name=btn.classList.contains('desk-try')?'plus':btn.classList.contains('work-helpful')?'up':'save';
        btn.title=btn.textContent;
        btn.replaceChildren(icon(name),node('span',btn.textContent.replace('＋ ','')));
      }
      if (actions.childElementCount) bar.append(actions);
      item.append(tools);
    }
    function renderSignals(rows,limit) {
      const target=rec.querySelector('.work-signals');
      target.replaceChildren();
      const groups=window.briefRank.directions(rows,10,options.job,paths);
      const other=node('details','','work-more');
      other.append(node('summary','再看 '+Math.max(0,groups.length-limit)+' 个方向'));
      for (const [i,{route,signal,example}] of groups.entries()) {
        const card=node('article','','work-path');
        const heading=node('h3',route.title);
        card.append(heading);
        for (const r of [signal,example]) {
          const line=node('div','','work-source');
          const type=r.tool?'工具首见':r.practice?'原文':r.kind==='项目'?(r.guide?'指南':'项目'):r.kind;
          const stamp=node('time',r.day.slice(5)+' · '+type);
          stamp.dateTime=r.day;
          const name=r.repoId ? r.title.split('/').at(-1)+' · '+r.summary : r.title;
          line.append(stamp,link(r.url,name+(r.access?.length?' · '+r.access.join(' / '):'')));
          card.append(line);
        }
        const action=node('p','');
        action.append(link(example.trial,'试用 '+example.title.split('/').at(-1)+' ↗'),document.createTextNode(' '+route.action));
        card.append(action);
        (i<limit ? target : other).append(card);
      }
      if (groups.length>limit) target.append(other);
      if (!groups.length) target.append(node('p','本周暂未找到不同日期、能互相参照的 AI 实例。可切到「马上能试」浏览单个工具。','minor'));
      // Surface dated single releases even when a second independent example
      // is not yet available. Never label a lone announcement a weekly trend.
      const used=new Set(groups.flatMap(g=>[g.signal.key,g.example.key]));
      const eligible=rows.filter(r=>r.age>=0 && r.age<=6 && !r.rank.less && !r.rank.digest &&
        (!options.job || r.rank.selected));
      const launches=eligible.filter(r=>r.central && r.frontier && !r.repoId && !used.has(r.key));
      if (launches.length) {
        const section=node('details','','work-releases');
        section.append(node('summary','更多 AI 新进展 · '+Math.min(launches.length,6)+' 条'));
        for (const r of launches.slice(0,6)) {
          const item=node('div','','weekly-item');
          item.append(node('time',r.day.slice(5)),link(r.url,r.title+(r.access?.length?' · '+r.access.join(' / '):'')));
          section.append(item);
        }
        target.append(section);
      }
      // Make the high-growth list reachable even if all feature seats were
      // taken. Its public rank and interval remain independent of this filter.
      const leaders=eligible.filter(r=>r.surge).sort((a,b)=>a.surge.rank-b.surge.rank);
      if (leaders.length) {
        const section=node('details','','work-growth');
        section.append(node('summary','增长前十里可试的项目 · '+leaders.length+' 个'),
          node('p','取近七天内净增最多的一段，间隔为 24 小时左右。仅列有上手材料且符合当前偏好的项目。','minor'));
        for (const r of leaders) {
          const {rank,start,end,gain,picked}=r.surge;
          const item=node('div','','weekly-item');
          const title=link(r.url,r.title.split('/').at(-1));
          title.title=r.title;
          const body=node('div','');
          body.append(title, node('small',picked?' 本周精选':' 项目指南'),node('p',r.summary));
          const times=s=>s.slice(5,16).replace('T',' ');
          body.append(node('small',times(start)+' 至 '+times(end)+' · +'+gain.toLocaleString()+' 星'));
          item.append(node('span','#'+rank),body,link(r.trial,'上手 ↗'));
          section.append(item);
        }
        section.append(link('reports/#selection-review','查看完整排名与收录记录 →'));
        target.append(section);
      }

    }
    function showUnshown(rows,history,log,results,explore) {
      const panel=rec.querySelector('[data-unshown]');
      if (!panel) return;
      panel.hidden=true;
      if (mode!=='daily' || rec.hasAttribute('data-desk-fold')) return;
      const rank=window.briefRank;
      const displayed=Array.isArray(log?.[newest]) ? log[newest].filter(k=>typeof k==='string') : [];
      const shown=new Set([...history.recent,...displayed.map(k=>k.startsWith('repo-')?k.split('@')[0]:k),...skipped]);
      const urls=new Set();
      const remember=r=>{
        if (!r) return;
        shown.add(rank.identity(r));
        if (r.original) urls.add(r.original);
      };
      results.forEach(r=>{remember(r);remember(r.match);});
      remember(explore);
      const available=rows.filter(r=>r.age>=0 && r.age<=6 && !r.rank.less && !r.rank.digest &&
        !r.anchor && (!options.job || r.rank.selected) && !readChange(r) &&
        (r.target || r.focus || r.rank.selected || r.ai && r.central!==false && !r.specialist) &&
        (rank.changePriority(r) || r.rank.hands || (r.practice && r.checked) || r.check));
      const list=panel.querySelector('ol');
      list.replaceChildren();
      const groups=new Set();
      for (const distinct of [true,false]) {
        for (const r of available) {
          if (list.childElementCount===5) break;
          if ((distinct && groups.has(r.kind)) || shown.has(rank.identity(r)) || urls.has(r.original)) continue;
          remember(r);
          groups.add(r.kind);
          const entry=node('li','');
          entry.append(node('small',r.day.slice(5)+' · '+r.kind),link(r.url,r.title));
          list.append(entry);
        }
      }
      panel.querySelector('.desk-unseen').hidden=!list.childElementCount;
      const count=list.childElementCount+Number(!!explore);
      panel.querySelector('summary span').textContent=count+' 条';
      panel.hidden=!count;
    }
    function renderDesk(picks,rows) {
      try {
        window.history.replaceState({...window.history.state,briefDesk:{mode,skipped:[...skipped]}},'');
      } catch { /* A restricted history must not block reading. */ }
      let log;
      try { log=JSON.parse(localStorage.getItem(deskHistory)); } catch {}
      const rank=window.briefRank, history=rank.historyFor(log,newest,all);
      const ul=rec.querySelector('.reader-list'), limit=Number(ul.dataset.limit);
      const signals=mode==='signals', daily=mode==='daily';
      rec.querySelector('[data-unshown]')?.setAttribute('hidden','');
      rec.dataset.workMode=mode;
      for (const tab of rec.querySelectorAll('[data-work-view]'))
        tab.setAttribute('aria-pressed',String(mode===tab.dataset.workView));
      rec.hidden=false;
      ul.hidden=signals;
      const signalsPanel=rec.querySelector('.work-signals');
      signalsPanel.hidden=!signals;
      const hint=rec.querySelector('[data-work-caption]');
      const start=new Date(Date.parse(newest)-6*dayMs).toISOString().slice(5,10);
      hint.textContent=daily?'近七天 · 优先展示本机还没推荐过的进展，未读内容保留在重大进展中':
        signals?start+' 至 '+newest.slice(5)+' · 同一用途的跨日实例，日期按报道或收录时间标注':
        '近七天 · 只看有示例、实操步骤或交互界面的工具';
      const more=rec.querySelector('.desk-explore');
      const next=rec.querySelector('[data-work-next]');
      const clear=rec.querySelector('[data-work-clear]');
      more.replaceChildren();
      more.hidden=true;
      next.hidden=true;
      clear.hidden=!options.job;
      if (signals) {
        ul.replaceChildren();
        renderSignals(rows,limit);
        return;
      }
      signalsPanel.replaceChildren();
      const {results,explore,hasMore}=rank.compose(daily && !options.job ? picks : rows,limit,
        history.recent,{...history,mode,issueDay:rec.dataset.newsDate,skip:skipped,job:options.job});
      const empty=skipped.size?'这一组已经看完了。':daily?'近七天没有新的匹配项，可以看看「马上能试」或本期行业报道。':
        '当前用途下暂无可以直接试用的内容。';
      list(rec,results,empty);
      const jump=document.querySelector('.priority-jump');
      if (jump) {
        const first=results[0];
        jump.hidden=!first || rec.hasAttribute('data-desk-fold');
        if (!jump.hidden) {
          jump.querySelector('b').textContent=first.launch?'官方首发':first.repoId?'优先试':'为我精选';
          const title=first.repoId ? first.title.split('/').pop()+' · '+first.summary : first.title;
          jump.querySelector('strong').textContent=first.launch
            ? title.replace(first.publisher+' 发布 ','').replace(/^(Claude .+?) 与 Claude /,'$1 与 ') : title;
          jump.title=title;
        }
      }
      showUnshown(picks,history,log,results,explore);
      pageKeys=results.flatMap(r=>[r,r.match].filter(Boolean).map(rank.identity));
      rewind=!hasMore;
      next.hidden=!hasMore && !skipped.size;
      next.title=rewind?'回到第一组':'换一组';
      next.setAttribute('aria-label',next.title);
      next.querySelector('span').textContent=next.title;
      more.hidden=!explore;
      if (explore) {
        more.append(node('span','换个方向'),link(explore.url, explore.title.split('/').at(-1)),
          node('span',explore.summary),link(explore.trial,'试用 ↗'),
          feedback(explore,()=>rec.querySelector('.desk-explore:not([hidden]) a, [data-unshown]:not([hidden])>summary, .reader-reason+a')?.focus({preventScroll:true})));
      }
      const drawer=rec.querySelector('[data-unshown]');
      function recordPicks() {
        if (!daily || rec.hasAttribute('data-desk-fold') || document.documentElement.hasAttribute('data-dense') ||
            (!results.length && !explore)) return;
        try {
          const value=JSON.stringify(history.record({results,explore:drawer.open?explore:null}));
          if (value!==localStorage.getItem(deskHistory)) {
            localStorage.setItem(deskHistory,value);
            window.dispatchEvent(new Event('brief:preferences-edit'));
          }
        } catch { /* Reading remains available without a recommendation history. */ }
      }
      drawer.ontoggle=()=>{if (drawer.open && explore) recordPicks();};
      recordPicks();
    }
    function pickPhoto(row) {
      const pic=row.photo;
      if (!pic || ![pic.source,pic.url,pic.preview].every(v=>/^https:\/\//i.test(v))) return null;
      const figure=node('figure','','brief-visual press-frame pick-image');
      figure.dataset.kind='source';
      const preview=link(pic.source,'');
      preview.className='inspect-visual';
      preview.rel='noreferrer';
      preview.setAttribute('aria-label','查看大图 · '+row.title);
      Object.assign(preview.dataset,{photo:pic.preview,original:pic.url,description:pic.alt || row.title});
      if (pic.backup?.startsWith('https://')) preview.dataset.backup=pic.backup;
      const caption=node('figcaption','');
      const credit=link(pic.source,(pic.credit||'原图来源')+' ↗');
      credit.rel='noreferrer';
      caption.append(credit);
      figure.append(preview,caption);
      return figure;
    }
    // Only a single-project recommendation has an unambiguous reading target.
    function watchPick(item,row) {
      item.addEventListener('click',event=>{
        const button=event.target.closest('.pick-toggle,.pick-why,.pick-detail>summary');
        if (!button || event.defaultPrevented) return;
        const {repoId:id,readAt:at}=row, store=window.projectProgress;
        if (!store || !id || row.match) return window.briefReadTimer?.stop();
        const fold=button.matches('summary');
        const opening=fold ? !button.parentElement.open : button.getAttribute('aria-expanded')==='true';
        if (!opening) {
          if (!fold || !item.hasAttribute('data-expanded')) window.briefReadTimer.stop(id);
          return;
        }
        const target=item.querySelector('.pick-facts') || item;
        store.watch(id,at,target,()=>{
          store.set(id,at,true);
          store.save();
          window.dispatchEvent(new Event('brief:inbox'));
        });
      });
    }
    function list(section, matches, empty) {
      if (!section) return;
      section.hidden = false;
      const ul = section.querySelector('.reader-list');
      ul.replaceChildren();
      if (!matches.length) ul.append(node('li', empty, 'minor'));
      for (const row of matches.slice(0, Number(ul.dataset.limit))) {
        const item = node('li', '');
        const content = node('div', '');
        content.append(node('span', row.day.slice(5) + ' · ' + row.kind + ' · ' + row.reason, 'reader-reason'),
          link(row.url, row.title + (row.kind === '材料' ? ' ↗' : '')));
        if (section===follow) {
          if (!row.viewed) item.dataset.fresh='';
          content.querySelector('a').addEventListener('click',()=>{
            if (watch.mark([row])) {
              delete item.dataset.fresh;
              setTimeout(refresh,0);
            }
          });
          if (tracker && row.update && row.summary && row.tracks) content.append(node('p',row.summary));
        }
        const feature = section===rec && desk && mode==='daily' && !ul.childElementCount;
        if (section===rec && desk) {
          watchPick(item,row);
          item.dataset.kind=row.kind;
          if (row.important) item.dataset.important='';
          content.className='pick-content';
          const currentNews=row.kind==='报道' && row.day===rec.dataset.newsDate;
          if (currentNews) item.dataset.currentNews='';
          if (mode==='daily') labelPick(content,row,feature);
          else {
            if (row.access?.length) content.querySelector('.reader-reason').append(node('span',row.access.join(' · '),'work-access'));
            if (row.surge) content.querySelector('.reader-reason').append(node('span','净增第 '+row.surge.rank,'work-gain'));
          }
          formatPick(content,row,feature);
          if (mode==='daily' && !feature) {
            const context=[row.day.slice(5),row.reason,...(row.access||[])].filter(Boolean);
            content.querySelector('.pick-copy').before(node('small',context.join(' · '),'short-context'));
          }
          if (mode==='daily' && !feature && row.repoId) {
            const job=row.match ? row.jobs?.find(k=>row.match.jobs?.includes(k)) : row.rank.job;
            if (jobs[job]) {
              const lastTitle=Array.from(content.children).filter(el=>el.tagName==='A').at(-1);
              lastTitle.after(node('span',jobs[job],'short-use'));
            }
          }
        } else if (section===rec) content.append(node('p',row.summary));
        if (feature) item.classList.add('focus-pick');
        const preview = section===rec && desk && !row.match ? pickPhoto(row) : null;
        if (preview && feature) content.querySelector('a').after(preview);
        else if (preview) item.append(preview);
        else if (section === rec && row.thumb?.startsWith('media/')) {
          const art=document.createElement('img');
          art.alt=''; art.className='reader-art'; art.loading='lazy'; art.decoding='async';
          art.width=74; art.height=52; art.src=new URL(row.thumb,home);
          item.append(art);
        }
        item.append(content);
        const actions = node('div', '', 'reader-actions');
        function restoreFocus() {
          const i = Number(item.dataset.position);
          const target = ul.children[Math.min(i, ul.childElementCount - 1)]?.querySelector('a')
            || section.querySelector('.shelf-heading a, .shelf-heading button:not([hidden])');
          target?.focus({preventScroll:true});
        }
        item.dataset.position = ul.childElementCount;
        if (section===rec && desk && row.repoId && !row.match) {
          const later=button('＋ 想试',()=>{
            try {
              if (!saved(row.key)) setSaved(row.key,true);
              window.briefStore.saveMeta(row.key,{stage:'想试试'});
              window.dispatchEvent(new CustomEvent('brief:stage',{detail:row.key}));
              message('已将 '+row.title.split('/').at(-1)+' 加入想试清单。');
              status.append(link('saved/?scope=try#library-controls','查看清单 →'));
            } catch { message('未能保存项目状态，请检查浏览器存储。'); }
            restoreFocus();
          },'加入想试清单 · '+row.title);
          later.className='desk-try';
          actions.append(later);
        }
        if ((row.kind !== '材料' || row.flash) && !row.update && !row.match) {
          const active = saved(row.key);
          actions.append(button(active ? '已收藏' : '收藏', () => {
            try { setSaved(row.key, !active); message(active ? '已移除收藏' : '已加入我的收藏'); restoreFocus(); }
            catch { message('无法更改本机收藏'); }
          }, (active ? '取消收藏 ' : '收藏 ') + row.title));
        }
        if (section===rec && options.learn!==false && !row.match && (row.jobs?.length || row.topics.length))
          actions.append(useful(row));
        if (section === rec) actions.append(feedback(row,restoreFocus));
        if (feature) primaryTools(item,content,actions);
        else if (actions.childElementCount) item.append(actions);
        if (section===rec && desk && mode==='daily' && !feature) {
          const toggle=button('',()=>{
            const opened=item.toggleAttribute('data-expanded');
            toggle.setAttribute('aria-expanded',String(opened));
            toggle.title=opened?'收起':'展开摘要和操作';
            toggle.setAttribute('aria-label',toggle.title+' · '+row.title);
          },'查看摘要和操作 · '+row.title);
          toggle.className='pick-toggle';
          toggle.title='展开摘要和操作';
          const date=node('time',row.day.slice(5));
          date.dateTime=row.day;
          toggle.append(date,icon('down'));
          toggle.setAttribute('aria-expanded','false');
          item.classList.add('short-pick');
          item.append(toggle);
        }
        ul.append(item);
      }
      if (section===rec && desk) window.dispatchEvent(new Event('brief:pick-photos'));
    }
    function refresh() {
      options = readPrefs();
      preferences();
      const targets=watch.targets(options);
      tracker?.controls(targets);
      const pins = all.filter(r => saved(r.key));
      const {boosts:signals,avoid,affinity,stages,work}=window.briefRank.feedback(all,pins,metadata,options,today());
      const summary=document.querySelector('[data-feedback-summary]');
      const weekFeedback=document.querySelector('[data-week-feedback]');
      if (weekFeedback) {
        const {useful,skip,total}=window.briefRank.feedbackSummary(options,today());
        weekFeedback.hidden=options.learn===false;
        weekFeedback.textContent=total ? '近七天主动反馈 '+total+' 条 · 有用 '+useful+' 条 · 不感兴趣或隐藏 '+skip+
          ' 条。已标有用占主动反馈的 '+Math.round(100*useful/total)+'%，未反馈和自动已读不计入。' :
          '近七天还没有主动反馈。速读正文中可标记「有用」，也可以展开推荐依据选择「不感兴趣」。';
      }
      if (summary) {
        const strong=Object.keys(signals).sort((a,b)=>signals[b]-signals[a]).slice(0,3).map(k=>interests[k]);
        const less=Object.keys(avoid).map(k=>interests[k]);
        const samples=Object.entries(stages).map(([stage,n])=>stage+' '+n+' 条');
        summary.textContent=options.learn===false?'兴趣学习已关闭。仍保留手动关注和隐藏设置。':
          [...samples,Object.keys(work).filter(k=>jobs[k] && work[k]>0).map(k=>jobs[k]).slice(0,3).join('、'),
          strong.length?'优先 '+strong.join('、'):'',
          less.length?'近期少推 '+less.join('、'):'',options.hidden.length?'已隐藏 '+options.hidden.length+' 条':'']
          .filter(Boolean).join(' · ') || '尚无收藏和隐藏反馈，按默认兴趣推荐。';
      }
      const updates = [];
      for (const r of pins) {
        const meta = metadata(r.key);
        if (meta.stage === window.projectLibrary.ignored) continue;
        const event = window.projectLibrary.updates(r,meta).sort((a,b) => b[0].localeCompare(a[0]))[0];
        const waiting = meta.stage === window.projectLibrary.waiting;
        if (event) updates.push({...r, update:true, waiting, day:event[0],
          reason:waiting ? '等待条件有进展 · 请核对' : '收藏有新进展', title:r.title + ' · ' + event[1], url:event[2]});
      }
      const candidates = [], unreadChanges = [];
      for (const r of all) {
        if (!window.briefRank.eligible(r) || options.hidden.includes(r.key) || Date.parse(r.day) < cutoff) continue;
        const pinned=saved(r.key);
        if (pinned && !r.milestone) continue;
        if (r.topics.some(t => current(t) === 'mute')) continue;
        if (desk && readChange(r)) continue;
        if (inbox && r.milestone && (Date.parse(today())-Date.parse(r.day))>=7*dayMs) continue;
        const direct=r.repoId && targets.find(t=>t.kind==='GitHub 仓库' && watch.matches(t,r));
        const target=direct || targets.find(t=>watch.matches(t,r));
        const word=target?.name;
        const followed = r.topics.find(t => current(t) === 'follow');
        const related = r.topics.filter(t=>signals[t]).sort((a,b)=>signals[b]-signals[a])[0];
        const age=(Date.parse(newest)-Date.parse(r.day))/dayMs;
        const penalty=avoid[window.briefRank.evaluate(r).topic] || 0;
        const rank=window.briefRank.evaluate(r,{current,word,followed,related:signals[related],avoid:penalty,affinity,work,job:options.job,age});
        const reason = word ? target.kind+' · ' + word : followed ? '关注 · ' + interests[followed] :
          rank.selected ? jobs[rank.job] : related ? '收藏相关 · ' + interests[related] :
          jobs[rank.job] || (r.frontier?'AI 新能力':interests[rank.topic] || '近期收录');
        const ranked={...r,exact:!!direct, focus:!!followed && !word, reason, age, rank, related,avoid:penalty,target:!!word,score:rank.score+(direct?25:0)};
        if (r.milestone && (!options.job || rank.selected)) unreadChanges.push(ranked);
        if (!pinned) candidates.push(ranked);
      }
      refreshChanges(unreadChanges);
      candidates.sort((a,b) => b.score - a.score || b.day.localeCompare(a.day));
      const watched=watch.activeRows(all,targets,cutoff,current,options.hidden);
      const viewState=watch.seen(), shown=new Map();
      for (const r of [...watched,...updates,...candidates.filter(r=>r.focus)]) {
        const key=new URL(r.url,home).href;
        if (!shown.has(key)) shown.set(key,{...r,viewed:viewState.has(watch.idFor(r))});
      }
      const ranked=[...shown.values()].sort((a,b)=>Number(a.viewed)-Number(b.viewed) ||
        b.day.localeCompare(a.day) || Number(!!b.tracks)-Number(!!a.tracks));
      const focus=tracker ? tracker.feed(ranked,viewState) : ranked;
      const emptyFollow=tracker?.empty() || '选择方向或关注技术后，这里会展示近两周收录和收藏进展。';
      if (!desk) list(follow,focus,emptyFollow);
      week?.update({targets,options,current,pins,signals,avoid,affinity,work});
      const used = new Set(focus.slice(0, Number(follow?.querySelector('ul').dataset.limit || 0)).map(r => r.key));
      const existing = new Set([...document.querySelectorAll('.daily-stream .must-read .headline-link, .dev-picks h3 a, .game-brief:not(.practical-links) a')].map(a => a.href));
      const jumps=new Map([...document.querySelectorAll('.daily-stream .must-read .headline-link')]
        .map(a=>[a.href,a.closest('article')?.id]));
      const seen = new Set();
      const picks = candidates.filter(r => {
        const url = new URL(r.url, home).href;
        if (desk && r.kind==='报道' && r.day===rec.dataset.newsDate) r.anchor=jumps.get(url);
        if (r.anchor==='story-1' || (!desk && used.has(r.key)) || (existing.has(url) && !r.anchor) || seen.has(url)) return false;
        seen.add(url);
        return true;
      });
      if (desk) {
        const project=window.projectLibrary;
        const trials=pins.filter(r=>r.repoId && project.pending(metadata(r.key).stage));
        rec.querySelector('[data-trial-list]').textContent='想试清单'+(trials.length?' · '+trials.length:'');
        const active=updates.filter(r=>r.repoId && metadata(r.key).stage==='已经在用' &&
          !options.hidden.includes(r.key) && !r.topics.some(t=>current(t)==='mute')).sort((a,b)=>b.day.localeCompare(a.day));
        const notice=rec.querySelector('.tool-return');
        notice.hidden=!active.length;
        notice.replaceChildren();
        if (active.length) {
          const top=active[0];
          notice.append(node('strong','在用工具更新'),link(top.url,top.day.slice(5)+' · '+top.title),
            link('saved/?scope=changed#library-controls','查看新进展 →'));
        }
        renderDesk(picks,candidates.filter(r=>r.anchor!=='story-1'));
        const top=new Set([...rec.querySelectorAll('a')].filter(a=>!a.closest('[data-unshown]')).map(a=>a.href));
        list(follow,focus.filter(r=>!top.has(new URL(r.url,home).href)),emptyFollow);
      } else list(rec, picks, '当前偏好下暂无更多内容，可调整关注设置。');
      if (library) rec.hidden = !pins.length;
    }
    window.addEventListener('storage',e=>{
      if (e.key===deskHistory) return;
      if (!e.key || e.key.startsWith(home)) refresh();
    });
    window.addEventListener('brief:tracks',refresh);
    window.addEventListener('brief:feedback',()=>{options=readPrefs();});
    if (inbox) window.addEventListener('brief:read',event=>{
      if (!event.detail || majorKeys.has(event.detail)) refresh();
    });
    window.addEventListener('brief:layout',refresh);
    window.addEventListener('brief:saves', refresh);
    window.addEventListener('brief:stage', refresh);
    window.addEventListener('pageshow', e => { if (e.persisted) refresh(); });
    if (library) window.startLibrary(rows, {node, button, link, interests});
    refresh();
    if (!back) showUpdates();
    if (desk && !back && location.hash==='#personal-desk' && !rec.hasAttribute('data-desk-fold') && scrollY<30)
      rec.scrollIntoView({block:'start',behavior:'instant'});
    if (prefs && ['#my-week','#my-tracks','#preferences'].includes(location.hash)) {
      const target=document.getElementById(location.hash.slice(1));
      if (target && !target.hidden && scrollY<30) target.scrollIntoView();
    }
  }
  try { localStorage.getItem(preferenceKey); }
  catch { if (desk) rec.hidden=false; message('当前浏览器禁用了本地存储，无法读取收藏与偏好。'); return; }
  // The recommendations are inserted above projects after the static index arrives.
  // Restore this history entry after layout, without overriding a new scroll gesture.
  let restore = null;
  if (rec && document.querySelector('.daily-stream')) {
    const previous = history.state?.briefViewport;
    if (performance.getEntriesByType('navigation')[0]?.type === 'back_forward'
        && previous?.url === location.href && previous.width === innerWidth) restore = previous;
    const cancel = () => { restore = null; };
    for (const event of ['pointerdown','touchstart','keydown','wheel','hashchange'])
      window.addEventListener(event, cancel, {once:true,passive:true});
    document.addEventListener('click', e => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey ||
          !e.target.closest('a, .story, .dev-picks li, .reader-list li')) return;
      try {
        history.replaceState({...history.state,briefViewport:{url:location.href,width:innerWidth,y:scrollY}},'');
      } catch {}
    },true);
  }
  if (desk) rec.setAttribute('aria-busy','true');
  const index = window.briefIndex ? window.briefIndex() : fetch(script.dataset.reader).then(res => {
    if (!res.ok) throw Error('index unavailable');
    return res.json();
  });
  index.then(data => {
    setup(data);
    if (!restore) return;
    const resume = () => requestAnimationFrame(() => {
      if (restore && restore.url === location.href) window.scrollTo({top:restore.y,behavior:'instant'});
      restore = null;
    });
    if (document.readyState === 'complete') resume();
    else window.addEventListener('pageshow', resume, {once:true});
  }).catch(() => {
    if (desk) rec.hidden=false;
    message('阅读索引暂时无法打开，请刷新重试。本机收藏未更改。');
  }).finally(()=>rec?.removeAttribute('aria-busy'));
})();
