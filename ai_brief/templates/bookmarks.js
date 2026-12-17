// Independent of the local news/project library. Only the short-lived service
// session travels between these pages, never the GitHub token or a URL cache.
(() => {
  'use strict';
  const service = document.currentScript.dataset.service;
  const byId = id => document.getElementById(id);
  const shelf = byId('websites'), strip = byId('web-strip');
  if (!shelf && !strip) return;
  const group = (shelf || strip).querySelector('.web-grid,.web-shortcuts');
  const connect = byId('web-connect'), disconnect = byId('web-disconnect');
  const retry = byId('web-retry'), form = byId('web-add'), dialog = byId('web-confirm');
  const status = byId('web-status'), count = byId('web-count'), library = byId('web-library');
  const prefix = 'brief.web.' + service + '.';
  const login = prefix + 'login', key = prefix + 'session', logout = prefix + 'logout';
  const errors = {
    authorization:'GitHub 未完成授权，请重新连接。',
    owner:'这个 GitHub 账号没有查看收藏的权限。',
    repository:'请检查 GitHub App 对私有收藏仓库的读写权限。',
    session:'连接已过期，请重新连接 GitHub。',
    missing:'找不到收藏文件。请检查仓库或从历史版本恢复。',
    damaged:'无法读取收藏文件，已停止写入。请检查文件格式。',
    full:'收藏文件过大，请先移除不需要的网站。',
    invalid:'请检查网站名称和网址。',
    conflict:'另一台设备也在修改收藏，请重试。',
    limit:'GitHub 请求暂时受限，请稍后重试。',
    storage:'浏览器未允许会话存储，暂时无法连接。',
  };
  let auth, timeout, task, removing, generation = 0, working = false;

  function notify(message, state='') {
    if (!status) return;
    status.textContent = message;
    status.dataset.state = state;
  }

  if (!service) {
    if (shelf) {
      shelf.hidden = false;
      notify('网站同步尚未配置。新闻与项目收藏可照常使用。');
    }
    return;
  }

  const encoded = bytes => btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
  const nonce = () => encoded(crypto.getRandomValues(new Uint8Array(32)));
  const randomChallenge = async verifier => encoded(new Uint8Array(
    await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));

  async function request(route, data, ticket=auth?.session) {
    const headers = {};
    if (ticket) headers.Authorization = 'Bearer ' + ticket;
    if (data) headers['Content-Type'] = 'application/json';
    const response = await fetch(service + route, {
      method:data ? 'POST' : 'GET', body:data ? JSON.stringify(data) : undefined, headers,
      credentials:'omit', cache:'no-store', redirect:'error', referrerPolicy:'no-referrer',
      signal:AbortSignal.timeout(30000)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'unavailable');
    return result;
  }

  function busy(value) {
    working = value;
    if (!shelf) return;
    shelf.setAttribute('aria-busy',String(value));
    for (const el of shelf.querySelectorAll('button,input')) el.disabled = value && el !== disconnect;
  }

  function hidePrivate() {
    generation++;
    clearTimeout(timeout);
    task = removing = null;
    group.replaceChildren();
    if (strip) strip.hidden = true;
    if (shelf) {
      if (dialog.open) dialog.close();
      dialog.querySelector('p').textContent = '';
      form.reset();
      count.textContent = '';
      library.hidden = retry.hidden = disconnect.hidden = true;
      busy(false);
    }
  }

  function forget(message) {
    hidePrivate();
    auth = null;
    try { sessionStorage.removeItem(key); sessionStorage.removeItem(login); } catch {}
    if (connect) connect.hidden = false;
    notify(message || '连接 GitHub，在手机和电脑上使用同一份网站收藏。', message ? 'error' : '');
  }

  function expire() {
    forget(errors.session);
  }

  function watchExpiry() {
    clearTimeout(timeout);
    timeout = setTimeout(expire, Math.max(0,auth.expires - Date.now()));
  }

  function element(tag, className, label) {
    const node = document.createElement(tag);
    node.className = className;
    if (label) node.textContent = label;
    return node;
  }

  function address(value) {
    const text = value.trim();
    if (!text || /[\u0000-\u001f\u007f\\]/.test(text)) throw new Error('invalid');
    const hasScheme = /^[a-z][\w+.-]*:/i.test(text) && !/^[\w.-]+:\d+(?:[/?#]|$)/.test(text);
    const url = new URL(hasScheme ? text : 'https://' + text);
    if (!['https:','http:'].includes(url.protocol) || url.username || url.password || url.href.length>4096)
      throw new Error('invalid');
    return url;
  }

  function siteLink(site) {
    const url = address(site.url);
    const host = url.hostname.replace(/^www\./,'');
    const link = element('a','web-link');
    link.href = url.href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.title = site.name + ' · ' + url.href;
    const mark = element('span','web-icon',Array.from(site.name)[0].toUpperCase());
    mark.setAttribute('aria-hidden','true');
    mark.style.setProperty('--hue',String([...host].reduce((n,c)=>(n*31+c.charCodeAt(0))%360,0)));
    const label = element('span','web-name');
    label.append(element('strong','',site.name));
    if (shelf) label.append(element('small','',site.name===host ? url.pathname + url.search + url.hash : host));
    link.append(mark,label);
    return link;
  }

  function display(sites) {
    const nodes = (strip ? sites.slice(0,6) : sites).map(site => {
      const link = siteLink(site);
      if (strip) return link;
      const item = element('li','web-card');
      const remove = element('button','web-remove','×');
      remove.type = 'button';
      remove.setAttribute('aria-label','移除 ' + site.name);
      remove.title = '移除网站';
      remove.onclick = () => {
        removing = site;
        dialog.returnValue = '';
        dialog.querySelector('p').textContent = '从所有设备的清单中移除「' + site.name + '」。';
        dialog.showModal();
      };
      item.append(link,remove);
      return item;
    });
    group.replaceChildren(...nodes);
    if (strip) strip.hidden = !sites.length;
    if (shelf) {
      count.textContent = sites.length ? String(sites.length) : '';
      library.hidden = false;
    }
  }

  async function sync(change) {
    if (working || !auth) return;
    if (auth.expires <= Date.now()) return expire();
    const current = generation;
    busy(true);
    if (shelf) {
      retry.hidden = true;
      disconnect.hidden = false;
      notify(change ? '正在保存…' : '正在读取网站收藏…');
    }
    try {
      const result = await request('/bookmarks',change);
      if (current !== generation) return;
      display(result.sites);
      task = null;
      if (change?.op==='add') form.reset();
      notify(result.unchanged && change?.op==='add' ? '已收藏这个网址。' :
        (result.sites.length ? '已同步至 GitHub' : '已连接 GitHub，粘贴网址即可添加。'),'ok');
    } catch (error) {
      if (current !== generation) return;
      if (error.message==='session') return expire();
      if (error.message==='repository' || error.message==='owner') return forget(errors[error.message]);
      task = change;
      if (retry) retry.hidden = false;
      notify(errors[error.message] || (change ? '尚未确认保存，请重试。' : '未能读取收藏，请重试。'),'error');
    } finally {
      if (current === generation) busy(false);
    }
  }

  async function start() {
    const current = generation;
    if (shelf) shelf.hidden = false;
    try {
      const params = new URL(location.href).searchParams;
      if (shelf && (params.has('code') || params.has('error'))) {
        history.replaceState(history.state,'',location.pathname+'#websites');
        const pending = JSON.parse(sessionStorage.getItem(login));
        sessionStorage.removeItem(login);
        if (!pending || !params.get('code') || params.get('state')!==pending.state
            || pending.until<Date.now()) return forget(errors.authorization);
        notify('正在确认 GitHub 授权…');
        const result = await request('/session',{code:params.get('code'),verifier:pending.verifier},null);
        if (current !== generation) return;
        if (!result.session || !Number.isFinite(result.expires)) return forget(errors.authorization);
        sessionStorage.setItem(key,JSON.stringify(result));
      }
      auth = JSON.parse(sessionStorage.getItem(key));
      if (!auth) return forget();
      if (typeof auth.session !== 'string' || !Number.isFinite(auth.expires)) return expire();
      if (auth.expires<=Date.now()) return expire();
      watchExpiry();
      if (connect) connect.hidden = true;
      await sync();
    } catch (error) {
      if (current===generation) forget(errors[error.message] ||
        (error.name==='SecurityError' ? errors.storage : '连接未完成，请重试。'));
    }
  }

  if (shelf) {
    connect.onclick = async () => {
      try {
        const state = nonce(), verifier = nonce();
        const challenge = await randomChallenge(verifier);
        sessionStorage.setItem(login,JSON.stringify({state,verifier,until:Date.now()+600000}));
        location.assign(service+'/connect?'+new URLSearchParams({state,challenge}));
      } catch { notify(errors.storage,'error'); }
    };
    disconnect.onclick = async () => {
      const ticket = auth?.session;
      forget();
      try { localStorage.setItem(logout,crypto.randomUUID()); } catch {}
      const current = generation;
      try { await request('/disconnect',{},ticket); }
      catch { if (!auth && current===generation) notify('已在此浏览器断开，未能确认远端授权失效。'); }
    };
    form.onsubmit = event => {
      event.preventDefault();
      if (working || library.hidden) return;
      try {
        const url = address(form.elements.address.value);
        const name = form.elements.label.value.trim() || url.hostname.replace(/^www\./,'').slice(0,120);
        sync({op:'add',url:url.href,name,id:crypto.randomUUID()});
      } catch {
        notify('请填写有效的 HTTP 或 HTTPS 网址。','error');
        form.elements.address.focus();
      }
    };
    form.oninput = () => {
      if (task) { task = null; retry.hidden = true; notify('填写后点「添加网站」保存。'); }
    };
    retry.onclick = () => sync(task);
    dialog.onclose = () => {
      if (removing && dialog.returnValue==='remove') sync({op:'remove',id:removing.id});
      removing = null;
      dialog.querySelector('p').textContent = '';
    };
  }
  window.addEventListener('storage',event=>{ if (event.key===logout || event.key===null) forget(); });
  window.addEventListener('pagehide',hidePrivate);
  window.addEventListener('pageshow',event=>{ if (event.persisted) start(); });
  start();
})();
