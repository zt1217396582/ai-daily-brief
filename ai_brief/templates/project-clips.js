// Explicit review list, bound to both repository ID and owner/name. A remote README cannot inject media.
(() => {
  const clips={
  "774497032": {
    "repo": "MervinPraison/PraisonAI",
    "label": "终端连接 MCP 工具",
    "src": "https://raw.githubusercontent.com/MervinPraison/PraisonAI/HEAD/.github/images/readme/mcp-connect.gif",
    "size": 0.065,
    "doc": "https://github.com/MervinPraison/PraisonAI#readme"
  },
  "834369920": {
    "repo": "jingyaogong/minimind",
    "label": "MiniMind 3 演示",
    "src": "https://raw.githubusercontent.com/jingyaogong/minimind/HEAD/images/minimind-3.gif",
    "size": 6,
    "doc": "https://github.com/jingyaogong/minimind#readme"
  },
  "897268988": {
    "repo": "thesysdev/openui",
    "label": "生成式界面",
    "src": "https://raw.githubusercontent.com/thesysdev/openui/HEAD/assets/demo.gif",
    "size": 12.28,
    "doc": "https://github.com/thesysdev/openui#readme"
  },
  "950633623": {
    "repo": "dcc-mcp/dcc-mcp-maya",
    "label": "Maya 角色绑定",
    "src": "https://raw.githubusercontent.com/dcc-mcp/dcc-mcp-maya/HEAD/docs/images/maya-voxy-rig-showcase.mp4",
    "size": 2.44,
    "doc": "https://github.com/dcc-mcp/dcc-mcp-maya#readme"
  },
  "1007292684": {
    "repo": "DeGGeD/ShaderStory",
    "label": "菲涅耳反射效果",
    "src": "https://degged.github.io/ShaderStory/Resources/Images/Chapters/Lighting/Models/Fresnel/DA_Lighting_Models_Fresnel_Demo_01.gif",
    "size": 2.83,
    "doc": "https://degged.github.io/ShaderStory/Lighting/Models/Fresnel/"
  },
  "1177402105": {
    "repo": "heygen-com/hyperframes",
    "label": "从网页生成发布短片",
    "src": "https://static.heygen.ai/hyperframes-oss/homepage/showcase/hq/website-to-launch-v1.mp4",
    "size": 4.74,
    "doc": "https://github.com/heygen-com/hyperframes#readme"
  },
  "1336502227": {
    "repo": "CopilotKit/OpenBot",
    "label": "OpenBot 使用演示",
    "src": "https://github.com/user-attachments/assets/c60f07da-8b6d-46eb-a573-17fc1e65a644",
    "size": 8.76,
    "doc": "https://github.com/CopilotKit/OpenBot#readme"
  },
  "1495321479": {
    "repo": "cilesizemre/ai-orchestrator",
    "label": "多个编程助手协作",
    "src": "https://raw.githubusercontent.com/cilesizemre/ai-orchestrator/HEAD/docs/media/demo.gif",
    "size": 2.59,
    "doc": "https://github.com/cilesizemre/ai-orchestrator#readme"
  }
};
  if (!window.HTMLDialogElement?.prototype.showModal) return;
  const html=document.documentElement;
  const enabled=()=>html.classList.contains('source-images') && !html.classList.contains('text-only') && !document.hidden;
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const hover=matchMedia('(hover:hover) and (pointer:fine)');
  let active=null, pending, modal;
  function stop(){
    clearTimeout(pending);
    if (!active) return;
    const {media,frame,timer}=active;
    active=null;
    clearTimeout(timer);
    if (media.tagName==='VIDEO') media.pause();
    media.remove();
    media.removeAttribute('src');
    if (media.tagName==='VIDEO') media.load();
    frame.classList.remove('motion-ready','motion-loading');
  }
  function cancel(){
    if(modal?.open) modal.close();
    stop();
  }
  function show(frame,clip,manual=false){
    stop();
    if (!enabled()) return;
    const video=!clip.src.endsWith('.gif');
    const media=document.createElement(video?'video':'img');
    active={media,frame};
    media.className='project-motion';
    frame.classList.add('motion-loading');
    if(video) {
      media.playsInline=true;
      media.muted=true;
      media.controls=manual;
      media.loop=!manual;
      media.setAttribute('aria-label',clip.label);
    } else {
      media.alt=clip.label;
      media.referrerPolicy='no-referrer';
    }
    const ready=()=>{
      if(active?.media!==media) return;
      frame.classList.remove('motion-loading');
      frame.classList.add('motion-ready');
      if (!manual) active.timer=setTimeout(stop,10000);
      else modal.querySelector('[role=status]').textContent=clip.label;
    };
    const failed=()=>{
      if(active?.media!==media)return;
      stop();
      if(manual)modal.querySelector('[role=status]').textContent='演示暂时无法播放，可打开项目原文。';
    };
    media.addEventListener(video?'playing':'load',ready,{once:true});
    media.addEventListener('error',failed,{once:true});
    if (!manual) media.setAttribute('aria-hidden','true');
    frame.append(media);
    media.src=clip.src;
    if(video)media.play().catch(failed);
  }
  function watch(clip,origin){
    if (!enabled()) return;
    if(!modal) {
      modal=document.createElement('dialog');
      modal.className='demo-viewer';
      modal.setAttribute('aria-label','项目官方演示');
      modal.innerHTML='<div class="demo-header"><strong></strong><button type="button" autofocus>关闭 ×</button></div>'+
        '<div class="demo-screen"></div><div class="demo-footer"><span role="status"></span><a rel="noreferrer">项目原文 ↗</a></div>';
      document.body.append(modal);
      modal.querySelector('button').addEventListener('click',cancel);
      modal.addEventListener('click',e=>{ if (e.target===modal) cancel(); });
      modal.addEventListener('close',stop);
    }
    modal.querySelector('strong').textContent=clip.repo;
    modal.querySelector('a').href=clip.doc;
    modal.querySelector('[role=status]').textContent='正在载入 '+clip.label;
    modal.showModal();
    modal.addEventListener('close',()=>origin.focus({preventScroll:true}),{once:true});
    show(modal.querySelector('.demo-screen'),clip,true);
  }
  const observer=window.IntersectionObserver && new IntersectionObserver(entries=>{
    for (const e of entries) if (!e.isIntersecting && active?.frame===e.target) stop();
  });
  for (const card of document.querySelectorAll('article,.project-intro')) {
    const id=card.querySelector('.dev-bookmark')?.dataset.repo;
    const clip=clips[id];
    const name=card.querySelector('.project-name,h2 a') || (card.matches('.project-intro') && document.querySelector('.dev-mast h1'));
    if (!clip || !name || name.textContent.trim()!==clip.repo) continue;
    const figure=card.querySelector('.brief-visual');
    const preview=figure?.querySelector('.inspect-visual');
    if(!preview)continue;
    const play=document.createElement('button');
    play.className='play-demo';
    play.type='button';
    play.textContent='▶ 演示';
    const size=clip.size>=1 ? clip.size.toFixed(1)+' MB' : Math.round(clip.size*1000)+' KB';
    play.title='播放官方演示 · '+clip.label+' · 约 '+size;
    play.setAttribute('aria-label',play.title);
    play.addEventListener('click',()=>watch(clip,play));
    figure.classList.add('has-motion');
    figure.append(play);
    // Long or large recordings are always opt-in. Short previews require a deliberate dwell.
    if (clip.size>5) continue;
    observer?.observe(preview);
    preview.addEventListener('pointerenter',e=>{
      if (e.pointerType!=='mouse'||!hover.matches||motion.matches||navigator.connection?.saveData||
          ['slow-2g','2g'].includes(navigator.connection?.effectiveType)||preview.clientWidth<175||!enabled()) return;
      clearTimeout(pending);
      pending=setTimeout(()=>{
        if(preview.matches(':hover') && !modal?.open && preview.clientWidth>=175 &&
           preview.classList.contains('inspect-visual') && !motion.matches)show(preview,clip);
      },550);
    });
    preview.addEventListener('pointerleave',()=>{clearTimeout(pending); if(active?.frame===preview)stop();});
    preview.addEventListener('click',()=>{ if(active?.frame===preview)stop(); });
  }
  window.dispatchEvent(new Event('brief:clips'));
  for(const event of ['brief:layout','brief:photos','pagehide']) window.addEventListener(event,cancel);
  document.addEventListener('visibilitychange',()=>{ if(document.hidden)cancel(); });
  document.addEventListener('keydown',e=>{ if(e.key==='Escape')cancel(); });
  motion.addEventListener?.('change',cancel);
})();
