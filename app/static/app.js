const $ = s => document.querySelector(s), H = {'x-stt': '1'};
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const hms = t => { t = Math.max(0, Math.floor(t)); const h = Math.floor(t / 3600), m = String(Math.floor(t / 60) % 60).padStart(2, '0'), s = String(t % 60).padStart(2, '0'); return h ? `${h}:${m}:${s}` : `${m}:${s}`; };
async function api(path, o = {}) {
  const r = await fetch('api/' + path, {...o, headers: {...H, ...(o.headers || {})}});
  if (!r.ok) { let d; try { d = (await r.json()).detail; } catch { d = '服务器没有正常回应（' + r.status + '）'; } const e = Error(d); e.status = r.status; throw e; }
  return r.json();
}
const post = (p, b) => api(p, {method: 'POST', body: b === undefined ? undefined : JSON.stringify(b)});
function say(t, bad) { const m = $('#msg'); m.hidden = !t; m.textContent = t || ''; m.className = bad ? 'bad' : ''; }
for (let i = 2; i <= 8; i++) $('#spk').add(new Option(i + ' 个人', i));
for (const id of ['spk', 'lang']) { try { const v = localStorage[id]; if (v) $('#' + id).value = v; } catch {} $('#' + id).onchange = e => { try { localStorage[id] = e.target.value; } catch {} }; }
const opts = () => ({speakers: +$('#spk').value, language: $('#lang').value});

// ---------- upload ----------
let busy = false;
const sent = new Set();                       // jobs this page is uploading or recording right now
function send(id, i, file, on) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest(); x.open('POST', `api/jobs/${id}/files/${i}`); x.setRequestHeader('x-stt', '1');
    x.upload.onprogress = e => on(e.loaded);
    x.onload = () => { if (x.status < 300) return ok(); let d = x.status === 413 ? '文件太大，被服务器或 Nginx 拒绝' : '上传失败（' + x.status + '）'; try { d = JSON.parse(x.responseText).detail; } catch {} no(Error(d)); };
    x.onerror = () => no(Error('上传中断，请检查网络后再试')); x.send(file);
  });
}
async function upload(files) {
  if (busy) return say('请等当前上传完成', true);
  files = [...files].filter(f => f.size); if (!files.length) return say('文件是空的', true);
  files.sort((a, b) => a.name.localeCompare(b.name, 'zh', {numeric: true}));
  const groups = $('#merge').checked ? [files] : files.map(f => [f]), all = files.reduce((n, f) => n + f.size, 0);
  let done = 0; busy = true;
  try {
    for (const g of groups) {
      const j = await post('jobs', {files: g.map(f => f.name), ...opts()}); sent.add(j.id);
      try {
        for (let i = 0; i < g.length; i++) { await send(j.id, i, g[i], n => say(`正在上传 ${Math.floor((done + n) / all * 100)}%，请不要关闭页面`)); done += g[i].size; }
        await post(`jobs/${j.id}/start`);
      } catch (e) { await api('jobs/' + j.id, {method: 'DELETE'}).catch(() => {}); throw e; }
      finally { sent.delete(j.id); }
      load();
    }
    say('上传完成，正在转写。现在可以关闭页面。');
  } catch (e) { say(e.message, true); }
  busy = false; load();
}
$('#file').onchange = e => { const f = [...e.target.files]; e.target.value = ''; if (f.length) upload(f); };
const drop = $('#drop');
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); }; drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); upload(e.dataTransfer.files); };

// ---------- recording: every few seconds a piece goes to the server, so a crash loses little ----------
let R = null;
async function startRec() {
  if (!navigator.mediaDevices || !window.MediaRecorder) return say('浏览器只允许在 HTTPS 地址上录音。请用 https:// 打开，或先用手机自带的录音机录好再上传。', true);
  let stream; try { stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: false, noiseSuppression: true, autoGainControl: true}}); }
  catch { return say('没有麦克风权限，请在浏览器里允许后再试', true); }
  const type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t));
  const d = new Date(), p = n => String(n).padStart(2, '0'), title = `录音 ${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  let j; try { j = await post('jobs', {files: [title], title, recording: true, ...opts()}); } catch (e) { stream.getTracks().forEach(t => t.stop()); return say(e.message, true); }
  sent.add(j.id);
  const r = R = {id: j.id, stream, parts: [], off: 0, t0: Date.now(), running: null, stopped: false, late: false};
  r.mr = new MediaRecorder(stream, {...(type ? {mimeType: type} : {}), audioBitsPerSecond: 48000});
  r.mr.ondataavailable = e => { if (e.data.size) { r.parts.push(e.data); pump(r); } };
  r.mr.onstop = () => finish(r); r.mr.start(4000);
  stream.getTracks()[0].onended = () => stopRec();
  const lockScreen = async () => { try { if (R === r && !document.hidden) r.wl = await navigator.wakeLock?.request('screen'); } catch {} };
  lockScreen(); r.vis = lockScreen; document.addEventListener('visibilitychange', r.vis);
  r.timer = setInterval(() => { $('#rec span').textContent = '停止并转写  ' + hms((Date.now() - r.t0) / 1000); say(r.late ? '网络断开，录音仍在继续，恢复后会自动补传。请不要关闭页面。' : '正在录音。请保持屏幕亮着，不要切换到别的 App。', r.late); }, 500);
  $('#rec').classList.add('on'); load();
}
function pump(r) {
  return r.running ||= (async () => {
    while (r.parts.length) {
      const n = r.parts.length, b = new Blob(r.parts.slice(0, n));
      try { await api(`jobs/${r.id}/files/0?offset=${r.off}`, {method: 'POST', body: b}); r.off += b.size; r.parts.splice(0, n); r.late = false; }
      catch (e) { if (e.status && e.status < 500) { r.fatal = e.message; r.parts = []; stopRec(); break; } r.late = true; await new Promise(z => setTimeout(z, 3000)); }
    }
  })().finally(() => { r.running = null; });
}
function stopRec() { const r = R; if (!r || r.stopped) return; r.stopped = true; if (r.mr.state !== 'inactive') r.mr.stop(); else finish(r); }
async function finish(r) {
  if (r.done) return; r.done = true;
  clearInterval(r.timer); document.removeEventListener('visibilitychange', r.vis); r.wl?.release().catch(() => {}); r.stream.getTracks().forEach(t => t.stop());
  $('#rec').classList.remove('on'); $('#rec').disabled = true; $('#rec span').textContent = '开始录音'; say('正在保存录音，请不要关闭页面');
  try { while (r.parts.length || r.running) await pump(r); if (r.fatal) throw Error(r.fatal); await post(`jobs/${r.id}/start`); say('录音已保存，正在转写。现在可以关闭页面。'); }
  catch (e) { say(e.message, true); }
  sent.delete(r.id); R = null; $('#rec').disabled = false; load();
}
$('#rec').onclick = () => R ? stopRec() : startRec();
onbeforeunload = e => { if (busy || R) e.preventDefault(); };

// ---------- list ----------
const STAGE = {decode: '读取音频', encode: '准备音频', speakers: '区分说话人', vad: '查找语音', asr: '识别文字'};
let sig = '', timer;
async function load() {
  clearTimeout(timer);
  if (!$('#home').hidden) {
    try { const a = await api('jobs'); const s = JSON.stringify([a, [...sent]]); if (s !== sig) { sig = s; draw(a); } timer = setTimeout(load, a.some(j => ['queued', 'running'].includes(j.status)) ? 1500 : 10000); }
    catch (e) { if (!busy && !R) say('连不上服务器：' + e.message, true); timer = setTimeout(load, 5000); }
  }
}
function draw(a) {
  $('#list').replaceChildren(...a.map(j => {
    const li = el('li'), when = new Date(j.created * 1000).toLocaleString('zh-CN', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'});
    if (j.status === 'done') { li.className = 'open'; const b = el('button', 't', j.title); li.append(b); li.onclick = () => { location.hash = j.id; }; }
    else li.append(el('div', 't', j.title));
    const st = {done: j.duration ? '时长 ' + hms(j.duration) : '', queued: '排队中', running: '', error: '', uploading: sent.has(j.id) ? '上传中' : '上传未完成', recording: sent.has(j.id) ? '录音中' : '录音没有正常结束'}[j.status];
    li.append(el('div', 'm', [when, st].filter(Boolean).join(' · ')));
    if (j.status === 'done') li.append(el('div', 'p', j.preview || '没有听到说话声'));
    if (j.status === 'running') { const p = el('progress'), g = j.progress; p.max = 1; p.value = g.frac; li.append(el('div', 'm', `${STAGE[g.stage] || ''} ${Math.floor(g.frac * 100)}%`), p); }
    if (j.status === 'error') li.append(el('div', 'err', j.error));
    if (j.status !== 'done' && !sent.has(j.id)) {
      const row = el('div', 'row');
      if (['error', 'recording'].includes(j.status)) { const b = el('button', '', j.status === 'error' ? '重试' : '转写已录部分'); b.onclick = () => post(`jobs/${j.id}/start`).then(load, e => say(e.message, true)); row.append(b); }
      const b = el('button', 'danger', '删除'); b.onclick = () => ask(b, () => api('jobs/' + j.id, {method: 'DELETE'}).then(load, e => say(e.message, true))); row.append(b); li.append(row);
    }
    return li;
  }));
}
function ask(b, yes) { if (b.dataset.sure) { b.disabled = true; return yes(); } b.dataset.sure = 1; const t = b.textContent; b.textContent = '确定删除？'; setTimeout(() => { delete b.dataset.sure; b.textContent = t; }, 4000); }

// ---------- detail ----------
let J = null; const au = $('#audio');
async function show() {
  const id = location.hash.slice(1);
  $('#home').hidden = !!id; $('#detail').hidden = !id; $('#back').hidden = !id; $('#head').textContent = '录音转文字'; $('#head').contentEditable = 'false';
  if (!id) { J = null; au.pause(); au.removeAttribute('src'); sig = ''; return load(); }
  $('#text').replaceChildren(); $('#people').replaceChildren(); $('#note').hidden = true;
  try { J = await api('jobs/' + encodeURIComponent(id)); } catch (e) { location.hash = ''; return say(e.message, true); }
  if (J.status !== 'done') { location.hash = ''; return; }
  const h = $('#head'); h.textContent = J.title; editable(h, v => api('jobs/' + J.id, {method: 'PATCH', body: JSON.stringify({title: v})}).then(() => J.title = v), () => J.title);
  $('[data-a=txt]').href = `api/jobs/${J.id}/export.txt`; $('[data-a=srt]').href = `api/jobs/${J.id}/export.srt`;
  $('#player').hidden = !J.audio; if (J.audio) au.src = `api/jobs/${J.id}/audio`;
  if (J.result.skipped.length) note('这些文件没有可用的声音，已跳过：' + J.result.skipped.join('、'));
  scrollTo(0, 0); body();
}
function note(t) { $('#note').hidden = false; $('#note').textContent = t; }
function editable(e, save, old) {
  e.contentEditable = 'plaintext-only'; if (e.contentEditable !== 'plaintext-only') e.contentEditable = 'true'; e.spellcheck = false;
  e.onkeydown = k => { if (k.key === 'Enter' && !k.isComposing) { k.preventDefault(); e.blur(); } };
  e.onblur = () => { const v = e.textContent.trim(); if (!v) e.textContent = old(); else if (v !== old()) save(v).catch(x => { note('没有保存：' + x.message); }); };
}
function body() {
  const {segments: S, speakers: P, starts} = J.result, box = $('#text'), many = J.files.length > 1; let last = -1, file = -1;
  $('#people').replaceChildren(...Object.entries(P).map(([k, n]) => { const b = el('button', 'c' + k % 6, n + ' ✎'); b.title = '改名'; b.onclick = () => rename(b, k); return b; }));
  if (!S.length) return box.replaceChildren(el('p', 'note', '没有听到说话声。'));
  box.replaceChildren(...S.flatMap((s, i) => {
    const out = []; if (many && s.file !== file) { out.push(el('div', 'file', J.files[s.file].name)); file = s.file; last = -1; }
    const d = el('div', 'seg'); d.dataset.i = i;
    if (P[s.speaker] && s.speaker !== last) d.append(el('div', 'w c' + s.speaker % 6, P[s.speaker])); last = s.speaker;
    const t = el('time', '', hms(s.start - (many ? starts[s.file] || 0 : 0))); t.tabIndex = 0; t.setAttribute('role', 'button'); t.onclick = () => { au.currentTime = s.start; au.play(); }; t.onkeydown = e => { if (e.key === 'Enter') t.onclick(); };
    const p = el('p', '', s.text); editable(p, v => api('jobs/' + J.id, {method: 'PATCH', body: JSON.stringify({segment: i, text: v})}).then(() => { s.text = v; }), () => s.text);
    d.append(t, p); out.push(d); return out;
  }));
}
function rename(b, k) {
  const i = el('input'); i.value = J.result.speakers[k]; i.maxLength = 60; i.setAttribute('aria-label', '说话人名字'); i.style.cssText = 'font:inherit;font-size:16px;height:40px;width:9em;padding:0 10px;border-radius:10px;border:1px solid var(--acc);background:var(--card);color:var(--ink)';
  b.replaceWith(i); i.focus(); i.select(); let end = false;
  const save = async ok => { if (end) return; end = true; const v = i.value.trim(); if (ok && v) try { await api('jobs/' + J.id, {method: 'PATCH', body: JSON.stringify({speaker: k, name: v})}); J.result.speakers[k] = v; } catch (e) { note('没有保存：' + e.message); } body(); };
  i.onblur = () => save(true); i.onkeydown = e => { if (e.isComposing) return; if (e.key === 'Enter') save(true); if (e.key === 'Escape') save(false); };
}
au.ontimeupdate = () => { if (!J) return; const S = J.result.segments, t = au.currentTime; let k = -1; for (let i = 0; i < S.length && S[i].start <= t; i++) k = i; const o = $('.seg.now'), n = document.querySelector(`.seg[data-i="${k}"]`); if (o !== n) { o?.classList.remove('now'); n?.classList.add('now'); } };
$('[data-a=copy]').onclick = async e => {
  const b = e.target, t = await (await fetch(`api/jobs/${J.id}/export.txt`)).text(); let ok = true;
  try { await navigator.clipboard.writeText(t); } catch { const a = el('textarea'); a.value = t; document.body.append(a); a.select(); ok = document.execCommand('copy'); a.remove(); }
  b.textContent = ok ? '已复制' : '复制失败'; setTimeout(() => b.textContent = '复制全文', 2000);
};
$('[data-a=del]').onclick = e => ask(e.target, () => api('jobs/' + J.id, {method: 'DELETE'}).then(() => { e.target.disabled = false; location.hash = ''; }, x => { e.target.disabled = false; note(x.message); }));
$('#back').onclick = () => { location.hash = ''; };
onhashchange = show; document.onvisibilitychange = () => { if (!document.hidden) load(); }; show();
