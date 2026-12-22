// Pointer interactions enhance the same list and action buttons used by keyboard readers.
window.installDenseTools=({reader,toolbar,mobile,store,advance})=>{
  const sheet=reader.querySelector('.dense-sheet'),divider=reader.querySelector('.dense-divider');
  const key=store.home+'#inbox-width',root=document.documentElement;
  let preferred=54,drag=null;
  try {
    const saved=Number(localStorage.getItem(key));
    if (saved>=36 && saved<=64) preferred=saved;
  } catch {}
  function width(pct=preferred,persist=false) {
    const span=sheet.clientWidth;
    if (!span || mobile.matches) return;
    const min=Math.min(50,Math.max(36,Math.ceil(32000/span)));
    const clipped=Math.max(min,Math.min(100-min,Math.round(pct)));
    sheet.style.setProperty('--split',clipped+'%');
    divider.setAttribute('aria-valuenow',String(clipped));
    divider.setAttribute('aria-valuemin',String(min));
    divider.setAttribute('aria-valuemax',String(100-min));
    divider.setAttribute('aria-valuetext','列表 '+clipped+'%，正文 '+(100-clipped)+'%');
    if (persist) {
      preferred=clipped;
      try {localStorage.setItem(key,String(clipped));} catch {}
    }
  }
  if (window.ResizeObserver) new ResizeObserver(()=>{if (!drag) width();}).observe(sheet);
  divider.addEventListener('keydown',e=>{
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const at=Number(divider.getAttribute('aria-valuenow'));
    const next={ArrowLeft:at-2,ArrowRight:at+2,Home:36,End:64,Enter:54};
    if (!Object.hasOwn(next,e.key)) return;
    e.preventDefault();
    width(next[e.key],true);
  });
  divider.addEventListener('dblclick',()=>width(54,true));
  divider.addEventListener('pointerdown',e=>{
    if (e.button!==0 || !e.isPrimary || mobile.matches) return;
    drag={id:e.pointerId,box:sheet.getBoundingClientRect(),x:e.clientX};
    divider.setPointerCapture(e.pointerId);
    sheet.classList.add('adjusting');
  });
  function update(e) {
    if (drag?.id===e.pointerId && Math.abs(drag.x-e.clientX)>2)
      width(100*(e.clientX-drag.box.left)/drag.box.width,e.type==='pointerup');
  }
  divider.addEventListener('pointermove',update);
  divider.addEventListener('pointerup',update);
  divider.addEventListener('lostpointercapture',()=>{
    drag=null;
    sheet.classList.remove('adjusting');
    width();
  });

  // Reuse the pixels of a loaded thumbnail. Hover must not contact another origin.
  const preview=document.createElement('div');
  preview.className='dense-peek';
  preview.setAttribute('aria-hidden','true');
  preview.hidden=true;
  reader.append(preview);
  let hover;
  function dismiss() {
    clearTimeout(hover);
    preview.hidden=true;
    preview.replaceChildren();
  }
  reader.addEventListener('pointerover',e=>{
    const thumb=e.target.closest('.dense-thumb');
    if (!thumb || e.pointerType!=='mouse' || mobile.matches || thumb.contains(e.relatedTarget)) return;
    const image=thumb.querySelector('img.ready');
    if (!image?.naturalWidth) return;
    dismiss();
    hover=setTimeout(()=>{
      if (reader.hidden || !thumb.matches(':hover') || !image.isConnected || root.classList.contains('text-only')) return;
      const box=thumb.getBoundingClientRect(),bottom=toolbar.getBoundingClientRect().bottom;
      const w=Math.min(420,innerWidth-box.right-32), h=Math.min(295,innerHeight-bottom-42);
      if (h<100 || w<160) return;
      const scale=Math.min(w/image.naturalWidth,h/image.naturalHeight,1.7);
      const canvas=document.createElement('canvas');
      canvas.width=Math.round(image.naturalWidth*scale);
      canvas.height=Math.round(image.naturalHeight*scale);
      const context=canvas.getContext('2d');
      if (!context) return;
      context.drawImage(image,0,0,canvas.width,canvas.height);
      preview.append(canvas);
      preview.style.left=(box.right+12)+'px';
      preview.style.top=Math.max(bottom+4,Math.min(innerHeight-canvas.height-24,box.top-canvas.height/2+box.height/2))+'px';
      preview.hidden=false;
    },260);
  });
  reader.addEventListener('pointerout',e=>{
    const thumb=e.target.closest('.dense-thumb');
    if (thumb && !thumb.contains(e.relatedTarget)) dismiss();
  });
  for (const evt of ['keydown','pointerdown','brief:photos','resize','blur'])
    window.addEventListener(evt,dismiss,{passive:true});

  // Fold the bottom navigation only while the open article occupies the reading area.
  let frame;
  function fit() {
    if (frame) return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      const detail=!reader.hidden && mobile.matches && reader.querySelector('.dense-detail');
      const box=detail && detail.getBoundingClientRect();
      const reading=box && box.top<innerHeight*.62 && box.bottom>toolbar.getBoundingClientRect().bottom+62;
      root.toggleAttribute('data-pocket-reader',!!reading);
    });
  }
  window.addEventListener('scroll',()=>{fit();if (!preview.hidden) dismiss();},{passive:true});
  window.addEventListener('resize',fit);
  if (window.ResizeObserver) new ResizeObserver(fit).observe(reader);
  let start;
  reader.addEventListener('touchstart',e=>{
    start=null;
    const touch=e.touches[0],detail=e.target.closest('.dense-detail');
    if (!mobile.matches || !detail || e.touches.length!==1 || e.target.closest('a,button,summary,input,select,textarea,figure') ||
        touch.clientX<32 || touch.clientX>innerWidth-32) return;
    start={x:touch.clientX,y:touch.clientY,time:e.timeStamp,detail};
  },{passive:true});
  reader.addEventListener('touchmove',e=>{
    if (start && (e.touches.length!==1 || Math.abs(e.touches[0].clientY-start.y)>45)) start=null;
  },{passive:true});
  reader.addEventListener('touchcancel',()=>{start=null;});
  reader.addEventListener('touchend',e=>{
    const from=start;
    start=null;
    if (!from?.detail.isConnected || e.touches.length || e.timeStamp-from.time>800 ||
        !window.getSelection()?.isCollapsed || document.querySelector('dialog[open]')) return;
    const touch=e.changedTouches[0],dx=touch.clientX-from.x,dy=touch.clientY-from.y;
    if (Math.abs(dx)>=Math.max(72,innerWidth*.18,2.2*Math.abs(dy))) advance(dx<0?1:-1);
  },{passive:true});
  return {fit,width,dismiss};
};
