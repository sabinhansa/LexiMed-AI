{
/* LexiMed web app. No build step: plain DOM, the Web Animations API, and
   one small API layer that talks to server.py, or to a built-in demo when
   the page runs without it (the live preview). */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const RM = matchMedia('(prefers-reduced-motion: reduce)');
const E = {
  out: 'cubic-bezier(.22,1,.36,1)', inout: 'cubic-bezier(.65,0,.35,1)',
  in: 'cubic-bezier(.55,0,1,.45)', spring: 'cubic-bezier(.34,1.56,.64,1)',
};
function anim(el, kf, opt) {
  if (!el || RM.matches || !el.animate) return {finished: Promise.resolve(), cancel() {}};
  return el.animate(kf, {fill: 'both', ...opt});
}

/* ------------------------------------------------------------------ */
/* Dates, names                                                        */
/* ------------------------------------------------------------------ */
const MONTHS = ['ian', 'feb', 'mar', 'apr', 'mai', 'iun', 'iul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const pad = n => String(n).padStart(2, '0');
function dayLabel(iso) {
  if (!iso) return '';
  const d = new Date(iso), now = new Date();
  const day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 864e5);
  if (diff === 0) return 'Azi';
  if (diff === 1) return 'Ieri';
  return `${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() !== now.getFullYear() ? ' ' + d.getFullYear() : ''}`;
}
const timeLabel = iso => { const d = new Date(iso); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const clock = s => `${pad(Math.floor(s / 60))}:${pad(Math.floor(s % 60))}`;
const initials = n => (n || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
const hue = s => { let h = 0; for (const c of s || '') h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
const avatarColor = s => `hsl(${hue(s)} 38% 46%)`;
const fmtTok = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1) + 'k' : String(n || 0);
const STATUS = {
  salvat: ['Salvat', 'run'], transcriere: ['Se transcrie', 'run'], codex: ['Codex scrie', 'run'],
  documente: ['Documente', 'run'], gata: ['Gata', 'ok'], eroare: ['Eroare', 'err'],
};

/* ------------------------------------------------------------------ */
/* Demo data for the preview (no server)                              */
/* ------------------------------------------------------------------ */
const demo = (() => {
  const ago = (d, h = 10, m = 0) => { const x = new Date(); x.setDate(x.getDate() - d); x.setHours(h, m, 0, 0); return x.toISOString(); };
  // Sample patients live in demo-data.json (shared with scripts/seed_demo.py).
  let patients = [], consults = {}, profile = {}, NEWC = null;
  const at = (d, hm) => { const [h, m] = hm.split(':').map(Number); return ago(d, h, m); };
  async function load() {
    if (NEWC) return;
    const D = await (await fetch('demo-data.json', {cache: 'no-store'})).json();
    profile = D.profile; NEWC = D.new_consultation;
    patients = D.patients.map(p => ({...p}));
    for (const c of D.consultations) {
      const {days_ago, time, ...rest} = c;
      consults[c.id] = {...rest, created_at: at(days_ago, time), status: 'gata'};
    }
    patients.forEach(p => p.consultations = Object.values(consults).filter(c => c.patient_id === p.id).sort((a, b) => b.created_at.localeCompare(a.created_at)).map(c => c.id));
    patients.sort((a, b) => (consults[b.consultations[0]]?.created_at || '').localeCompare(consults[a.consultations[0]]?.created_at || ''));
  }
  let settings = {backend: 'auto', codex_model: '', effort: 'low', text_size: 'normal'};
  const ACTS = [
    ['fisa_consultatie', 'Fișa consultației', 'Ce s-a spus, pe scurt'], ['reteta', 'Rețetă', 'Medicamente prescrise'],
    ['trimitere_clinica', 'Bilet de trimitere', 'Către specialist sau internare'], ['trimitere_paraclinica', 'Trimitere analize', 'Analize și investigații'],
    ['concediu_medical', 'Concediu medical', 'Certificat de concediu'], ['adeverinta_medicala', 'Adeverință medicală', 'Pentru școală, serviciu, examen'],
    ['scrisoare_medicala', 'Scrisoare medicală', 'Către medicul de familie'],
  ].map(([key, label, hint]) => ({key, label, hint}));
  const actOf = k => ACTS.find(a => a.key === k);
  const name = p => `${p.nume} ${p.prenume}`.trim();
  const metaOf = c => ({...c, documents: c.documents.map(k => typeof k === 'string' ? actOf(k) : k), transcript: undefined, record: undefined});
  const card = p => { const last = consults[p.consultations[0]]; return {id: p.id, name: name(p), cnp: p.cnp, varsta: p.varsta, sex: p.sex, visits: p.consultations.length, last_visit: last?.created_at || '', last_summary: last?.summary || ''}; };
  const fold = s => (s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  let n = 10;
  const demoBin = {};
  function runDemo(c, transcriptText) {
    const steps = [['transcriere', 1300], ['codex', 2600], ['documente', 900], ['gata', 0]];
    let t = 500;
    for (const [s, d] of steps) {
      setTimeout(() => {
        c.status = s;
        if (s === 'gata') {
          let p = patients.find(x => x.id === c.patient_id);
          if (!p) p = patients.find(x => x.cnp === NEWC.patient.cnp);
          if (!p) { p = {id: 'p' + (++n), ...NEWC.patient, consultations: []}; patients.unshift(p); }
          c.patient_id = p.id;
          p.consultations.unshift(c.id);
          patients.splice(patients.indexOf(p), 1); patients.unshift(p);
          c.summary = NEWC.summary;
          c.documents = [...NEWC.documents];
          c.transcript = transcriptText || NEWC.transcript;
          c.record = JSON.parse(JSON.stringify(NEWC.record));
        }
      }, t);
      t += d;
    }
  }
  return {
    profile: () => profile, actOf,
    async route(method, path, body) {
      await load();
      await sleep(90);
      const [p0, qs] = path.split('?');
      const seg = p0.split('/').filter(Boolean).slice(1);
      if (seg[0] === 'health') return {ok: true, codex: true, demo: true, acts: ACTS};
      if (seg[0] === 'patients' && !seg[1] && method === 'GET') {
        const q = fold(new URLSearchParams(qs).get('q') || ''), dg = q.replace(/\D/g, '');
        return patients.filter(p => !q || fold(name(p)).includes(q) || (dg && p.cnp.includes(dg))).map(card);
      }
      if (seg[0] === 'patients' && seg[1] && method === 'DELETE') {
        const i = patients.findIndex(x => x.id === seg[1]);
        demoBin[seg[1]] = patients.splice(i, 1)[0];
        return {ok: true};
      }
      if (seg[0] === 'patients' && seg[2] === 'restore') { patients.unshift(demoBin[seg[1]]); delete demoBin[seg[1]]; return {ok: true}; }
      if (seg[0] === 'patients' && seg[1]) {
        const p = patients.find(x => x.id === seg[1]);
        if (method === 'PATCH') Object.assign(p, body);
        return {...p, name: name(p), visits: p.consultations.map(id => metaOf(consults[id]))};
      }
      if (seg[0] === 'consultations' && !seg[1]) {
        const id = 'c' + (++n);
        const c = consults[id] = {id, patient_id: body.get('patient_id') || '', created_at: new Date().toISOString(), duration_s: +body.get('duration_s') || 0, status: 'salvat', summary: '', documents: []};
        runDemo(c, body.get('transcript'));
        return metaOf(c);
      }
      if (seg[0] === 'consultations' && seg[2] === 'docs') {
        const c = consults[seg[1]], k = seg[3];
        c.edits = c.edits || {};
        const docs = c.documents.map(x => typeof x === 'string' ? {...actOf(x)} : x);
        const doc = docs.find(x => x.key === k);
        if (method === 'PUT') { c.edits[k] = body.html; doc.edited = true; }
        if (method === 'DELETE') { delete c.edits[k]; delete doc.edited; }
        c.documents = docs;
        return metaOf(c);
      }
      if (seg[0] === 'consultations' && seg[1] && !seg[2] && method === 'DELETE') {
        const c = consults[seg[1]], p = patients.find(x => x.id === c.patient_id);
        if (p) p.consultations = p.consultations.filter(id => id !== c.id);
        c.deleted = true;
        return {ok: true, patient_id: c.patient_id};
      }
      if (seg[0] === 'consultations' && seg[2] === 'restore') {
        const c = consults[seg[1]], p = patients.find(x => x.id === c.patient_id);
        delete c.deleted;
        if (p) p.consultations = [...p.consultations, c.id].sort((a, b) => consults[b].created_at.localeCompare(consults[a].created_at));
        return {ok: true, patient_id: c.patient_id};
      }
      if (seg[0] === 'consultations' && seg[2] === 'retry') { consults[seg[1]].status = 'salvat'; runDemo(consults[seg[1]]); return metaOf(consults[seg[1]]); }
      if (seg[0] === 'consultations') { const c = consults[seg[1]]; return {...metaOf(c), transcript: c.transcript || '', record: c.record || null, edits: c.edits || {}}; }
      if (seg[0] === 'profile') { if (method === 'PUT') profile = {...profile, ...body}; return profile; }
      if (seg[0] === 'settings') { if (method === 'PUT') settings = {...settings, ...body}; return settings; }
      if (seg[0] === 'usage') {
        const days = [...Array(7)].map((_, i) => ({day: ago(6 - i), tokens: [42e3, 81e3, 12e3, 0, 133e3, 96e3, 58e3][i]}));
        return {found: true, plan: 'plus', limits: [{label: 'Fereastră 5 ore', percent: 23, resets_at: new Date(Date.now() + 3 * 36e5 + 12 * 6e4).toISOString()}, {label: 'Săptămânal', percent: 41, resets_at: new Date(Date.now() + 4 * 864e5).toISOString()}], today: 58e3, week: 422e3, days, app_runs: 14, app_tokens: 96e3};
      }
      throw new Error('not found');
    },
    sheet(key, c, p) {
      // A faithful-looking sketch of the printed act, for the preview only.
      const r = c.record || {}, a = (r.acte || {})[key] || {};
      const pr = profile, nm = p ? `${p.nume} ${p.prenume}` : '';
      const f = (l, v) => `<div class="f"><b>${esc(l)}</b>${esc(v || ' ')}</div>`;
      const list = x => (x || []).join('; ');
      const head = `<div class="hd"><div><b>${esc(pr.unitate)}</b><br>${esc(pr.adresa_unitate)}<br>CUI ${esc(pr.cui)}</div><div style="text-align:right">${esc(pr.casa_asigurari)}<br>Contract ${esc(pr.nr_contract)}<br>Data: ${new Date(c.created_at).toLocaleDateString('ro-RO')}</div></div>`;
      const body = {
        fisa_consultatie: () => f('Pacient', nm) + f('Rezumatul consultației', r.rezumat) + f('Relatat de pacient', list(r.relatat_de_pacient)) + f('Constatările medicului', list(r.constatari_medic)) + f('Tratament', list(r.tratament)) + f('Recomandări', list(r.recomandari)) + f('Control', r.control),
        reteta: () => f('Asigurat', nm) + f('CID / CNP', p?.cnp) + f('Medicamente', (a.medicamente || []).map(m => `${m.denumire} · ${m.doza} ${m.frecventa} ${m.durata} · cant. ${m.cantitate}`).join('\n')) + f('Număr zile', a.numar_zile),
        trimitere_clinica: () => f('1. Către specialitatea clinică', a.specialitate) + f('3. Date pacient', `${nm} · CNP ${p?.cnp || ''}`) + f('4. Diagnostic prezumtiv', a.diagnostic_prezumtiv) + f('6. Motivul trimiterii', a.motiv) + f('7. Investigații și tratamente efectuate', a.investigatii_tratamente_efectuate),
        trimitere_paraclinica: () => f('2. Date asigurat', nm) + f('3. Diagnostic', a.diagnostic) + f('4. Investigații recomandate', (a.investigatii || []).map((x, i) => `${i + 1}. ${x.toUpperCase()}`).join('   ')),
        concediu_medical: () => f('3. Inițial / în continuare', a.initial === false ? 'În continuare' : 'Inițial') + f('6. Cod indemnizație', a.cod_indemnizatie ? `${a.cod_indemnizatie} – Boală obișnuită` : '') + f('8–9. Nume, CNP', `${nm} · ${p?.cnp || ''}`) + f('15. Nr. zile', a.numar_zile) + f('17. Diagnostic', a.diagnostic),
        adeverinta_medicala: () => f('Se adeverește că', nm) + f('Constatări', a.constatari) + f('Concluzie', a.concluzie) + f('Se eliberează spre a-i servi la', a.scop),
        scrisoare_medicala: () => f('2. Pacient', nm) + f('4. Motivele prezentării', a.motive_prezentare) + f('6. Diagnostic', a.diagnostic) + f('13. Tratament recomandat', a.tratament_recomandat || list(r.tratament)),
      }[key];
      return `${head}<h1>${esc(actOf(key).label.toUpperCase())}</h1>${body ? body() : ''}<p style="margin-top:28px;display:flex;justify-content:space-between"><span>Data ……………</span><span>Semnătura și parafa · ${esc(pr.nume_medic)} · ${esc(pr.cod_parafa)}</span></p>`;
    },
  };
})();

/* ------------------------------------------------------------------ */
/* API                                                                 */
/* ------------------------------------------------------------------ */
const api = {
  real: false,
  async init() {
    try {
      const r = await fetch('/api/health', {cache: 'no-store'});
      const j = r.ok && (r.headers.get('content-type') || '').includes('json') ? await r.json() : null;
      if (j && j.ok) { this.real = true; return j; }
    } catch {}
    return demo.route('GET', '/api/health');
  },
  async call(method, path, body) {
    if (!this.real) return demo.route(method, path, body);
    const opt = {method, cache: 'no-store'};
    if (body instanceof FormData) opt.body = body;
    else if (body) { opt.body = JSON.stringify(body); opt.headers = {'Content-Type': 'application/json'}; }
    const r = await fetch(path, opt);
    const ct = r.headers.get('content-type') || '';
    const data = ct.includes('json') ? await r.json() : await r.text();
    if (!r.ok) throw new Error((data && data.detail) || `Eroare ${r.status}`);
    return data;
  },
  get: p => api.call('GET', p),
  put: (p, b) => api.call('PUT', p, b),
  post: (p, b) => api.call('POST', p, b),
  patch: (p, b) => api.call('PATCH', p, b),
  del: p => api.call('DELETE', p),
};

/* ------------------------------------------------------------------ */
/* State                                                               */
/* ------------------------------------------------------------------ */
const S = {
  acts: {}, profile: {}, settings: {}, patients: [], query: '',
  view: 'home', forPatient: null, current: null, pending: new Set(), watching: null,
};
const main = $('#main');

/* ------------------------------------------------------------------ */
/* Views: pose to pose. Old pose leaves quickly, new pose settles in.  */
/* ------------------------------------------------------------------ */
let viewToken = 0;
async function show(html, {cls = 'view', after} = {}) {
  const token = ++viewToken;
  const old = main.firstElementChild;
  if (old) {
    await anim(old, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(-8px) scale(.99)'}], {duration: 140, easing: E.in}).finished;
  }
  if (token !== viewToken) return null;
  Sel.clear();
  main.innerHTML = `<section class="${cls}">${html}</section>`;
  main.scrollTop = 0;
  const el = main.firstElementChild;
  $$('.settle', el).forEach(g => [...g.children].forEach((c, i) => c.style.setProperty('--i', i)));
  anim(el, [{opacity: 0, transform: 'translateY(12px)'}, {opacity: 1, transform: 'none'}], {duration: 320, easing: E.out});
  after && after(el);
  return el;
}

function setFocusMode(on) { document.body.classList.toggle('focus', on); }

/* ------------------------------------------------------------------ */
/* Patient list (sidebar)                                              */
/* ------------------------------------------------------------------ */
async function loadPatients({animate = true} = {}) {
  S.patients = await api.get('/api/patients' + (S.query ? '?q=' + encodeURIComponent(S.query) : ''));
  const ul = $('#plist');
  $('#pcount').textContent = S.patients.length ? `· ${S.patients.length}` : '';
  ul.classList.toggle('stagger', animate);
  ul.innerHTML = S.patients.length ? S.patients.map((p, i) => `
    <li style="--i:${Math.min(i, 14)}"><button class="prow" type="button" data-pid="${esc(p.id)}" aria-current="${S.current === p.id && S.view === 'patient'}">
      <span class="avatar" style="--c:${avatarColor(p.name)}">${esc(initials(p.name))}</span>
      <span><span class="pname">${esc(p.name)}</span>
      <span class="pmeta">${p.visits} ${p.visits === 1 ? 'consultație' : 'consultații'} · ${esc(dayLabel(p.last_visit))}</span></span>
    </button></li>`).join('')
    : `<li class="empty">${S.query ? 'Niciun pacient găsit. Verificați numele sau CNP-ul.' : 'Pacienții apar aici automat după prima consultație.'}</li>`;
}
function markCurrentRow() {
  $$('.prow').forEach(b => b.setAttribute('aria-current', String(S.view === 'patient' && b.dataset.pid === S.current)));
}

/* ------------------------------------------------------------------ */
/* Home                                                                */
/* ------------------------------------------------------------------ */
const MIC = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/></svg>';
function greeting() {
  const h = new Date().getHours();
  const g = h < 11 ? 'Bună dimineața' : h < 18 ? 'Bună ziua' : 'Bună seara';
  return S.profile.nume_medic ? `${g}, ${S.profile.nume_medic}` : g;
}
async function goHome() {
  S.view = 'home'; S.current = null; markCurrentRow(); setFocusMode(false);
  const recent = [];
  for (const p of S.patients.slice(0, 5)) if (p.last_visit) recent.push(p);
  const fp = S.forPatient;
  await show(`
    <div class="home settle">
      <p class="hello">${esc(greeting())}</p>
      ${fp ? `<div class="for-chip">Pentru: ${esc(fp.name)} <button type="button" id="clearFor" aria-label="Fără pacient ales">×</button></div>` : ''}
      <button class="orb" id="recBtn" type="button" aria-label="Începe consultația">${MIC}</button>
      <p class="orb-label">Începe consultația</p>
      <p class="orb-sub">Apăsați o dată și vorbiți normal cu pacientul. La final apăsați „Încheie”. Actele se scriu singure.</p>
      <button class="link" type="button" id="uploadBtn">sau încărcați o înregistrare ori un text</button>
      <input type="file" id="fileIn" hidden accept="audio/*,video/mp4,.m4a,.mp3,.wav,.webm,.ogg,.aac,.txt,text/plain">
      ${recent.length ? `<div class="recent"><h2 class="h2">Recent</h2><ul class="vlist stagger">${recent.map((p, i) => `
        <li style="--i:${i}"><button type="button" class="visit" data-pid="${esc(p.id)}">
          <span class="when">${esc(dayLabel(p.last_visit))}<br>${esc(timeLabel(p.last_visit))}</span>
          <span><span class="who">${esc(p.name)}</span><span class="what sub">${esc(p.last_summary)}</span></span>
          <span class="tag">${p.visits}</span>
        </button></li>`).join('')}</ul></div>` : ''}
    </div>`, {cls: ''});
}

/* Anticipation: the orb winds down under the finger, then springs. */
function windUp(el) {
  el._wind = anim(el, [{transform: 'scale(1)'}, {transform: 'scale(.9, .86)'}], {duration: 160, easing: E.out});
}
function release(el) {
  el._wind?.cancel();
  return anim(el, [
    {transform: 'scale(.9, .86)'}, {transform: 'scale(.94, 1.12)', offset: .35},
    {transform: 'scale(1.08, .96)', offset: .7}, {transform: 'scale(1)'},
  ], {duration: 380, easing: E.out}).finished;
}

/* ------------------------------------------------------------------ */
/* Recording                                                           */
/* ------------------------------------------------------------------ */
const R = {stream: null, mr: null, chunks: [], ctx: null, an: null, raf: 0, t0: 0, acc: 0, paused: false, sim: false, timer: 0, mime: ''};

async function startRecording() {
  R.chunks = []; R.acc = 0; R.paused = false; R.sim = false;
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('no-mic');
    R.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, channelCount: 1}});
  } catch (e) {
    if (api.real) {
      if (window.pywebview?.api?.open_mic_settings) {
        // macOS asks only once; after a refusal open the Microphone page of System Settings.
        window.pywebview.api.open_mic_settings();
        toast('Activați LexiMed la Microfon, apoi apăsați din nou.', 'err');
      } else toast('Microfonul nu este permis. Permiteți accesul din setările browserului, apoi încercați din nou.', 'err');
      return;
    }
    R.sim = true; R.stream = null;
  }
  if (R.stream) {
    R.mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm', 'audio/ogg'].find(t => window.MediaRecorder?.isTypeSupported?.(t)) || '';
    R.mr = new MediaRecorder(R.stream, R.mime ? {mimeType: R.mime} : undefined);
    R.mr.ondataavailable = e => e.data.size && R.chunks.push(e.data);
    R.mr.start(1000);
    try {
      R.ctx = new (window.AudioContext || window.webkitAudioContext)();
      R.an = R.ctx.createAnalyser(); R.an.fftSize = 128; R.an.smoothingTimeConstant = .7;
      R.ctx.createMediaStreamSource(R.stream).connect(R.an);
    } catch { R.an = null; }
  }
  R.t0 = performance.now();
  S.view = 'rec'; setFocusMode(true);
  const fp = S.forPatient;
  await show(`
    <div class="rec settle">
      <span class="live" id="live"><i></i><span id="liveTxt">Se înregistrează</span></span>
      ${fp ? `<p class="rec-for">Pacient: <b>${esc(fp.name)}</b></p>` : ''}
      <div class="clock" id="clock">00:00</div>
      <div class="wave" id="wave" aria-hidden="true">${'<i></i>'.repeat(36)}</div>
      <div class="rec-actions">
        <button class="btn danger" type="button" id="stopBtn"><i class="dot"></i>Încheie consultația</button>
        <button class="btn" type="button" id="pauseBtn">Pauză</button>
      </div>
      <button class="link" type="button" id="cancelBtn">Anulează, nu salva</button>
      ${R.sim ? '<p class="sim">Previzualizare: microfonul nu este disponibil aici, sunetul este simulat.</p>' : ''}
    </div>`, {cls: ''});
  tick();
}

function elapsed() { return R.acc + (R.paused ? 0 : (performance.now() - R.t0) / 1000); }

function tick() {
  cancelAnimationFrame(R.raf);
  const bars = $$('#wave i'), c = $('#clock');
  const data = R.an ? new Uint8Array(R.an.frequencyBinCount) : null;
  let t = 0;
  const loop = () => {
    if (S.view !== 'rec') return;
    t += 1;
    if (c) c.textContent = clock(elapsed());
    if (t % 2 === 0) {
      if (data && !R.paused) R.an.getByteFrequencyData(data);
      bars.forEach((b, i) => {
        let v;
        if (R.paused) v = .05;
        else if (data) { const k = Math.abs(i - bars.length / 2) / (bars.length / 2); v = (data[Math.floor(k * data.length * .7)] / 255) * (1 - k * .35); }
        else v = Math.max(.06, (Math.sin(t / 7 + i * .55) * .5 + .5) * (Math.sin(t / 23 + i) * .35 + .45) * (1 - Math.abs(i - 18) / 26));
        b.style.transform = `scaleY(${Math.max(.05, Math.min(1, v)).toFixed(3)})`;
      });
    }
    R.raf = requestAnimationFrame(loop);
  };
  loop();
}

function togglePause() {
  const btn = $('#pauseBtn');
  if (!R.paused) { R.acc = elapsed(); R.paused = true; R.mr?.state === 'recording' && R.mr.pause(); }
  else { R.t0 = performance.now(); R.paused = false; R.mr?.state === 'paused' && R.mr.resume(); }
  btn.textContent = R.paused ? 'Continuă' : 'Pauză';
  $('#live').classList.toggle('paused', R.paused);
  $('#liveTxt').textContent = R.paused ? 'Pauză' : 'Se înregistrează';
}

function stopTracks() {
  cancelAnimationFrame(R.raf);
  R.stream?.getTracks().forEach(t => t.stop());
  R.ctx?.close?.().catch(() => {});
  R.stream = R.ctx = R.an = null;
}

async function finishRecording() {
  const duration = elapsed();
  let blob = null;
  if (R.mr) {
    const done = new Promise(r => R.mr.onstop = r);
    if (R.mr.state !== 'inactive') R.mr.stop();
    await done;
    blob = new Blob(R.chunks, {type: R.mr.mimeType || R.mime || 'audio/webm'});
  }
  stopTracks(); R.mr = null;
  const fd = new FormData();
  if (blob) {
    const ext = (blob.type.includes('mp4') ? 'm4a' : blob.type.includes('ogg') ? 'ogg' : 'webm');
    fd.append('audio', blob, `consultatie.${ext}`);
  } else if (api.real) {
    toast('Nu s-a înregistrat nimic. Verificați microfonul.', 'err'); return goHome();
  }
  fd.append('patient_id', S.forPatient?.id || '');
  fd.append('duration_s', String(Math.round(duration)));
  await submitConsult(fd);
}

async function cancelRecording() {
  if (R.mr && R.mr.state !== 'inactive') { R.mr.onstop = null; R.mr.stop(); }
  stopTracks(); R.mr = null;
  toast('Înregistrarea a fost anulată și nu a fost salvată.');
  goHome();
}

/* ------------------------------------------------------------------ */
/* Upload instead of recording (audio or text both accepted)           */
/* ------------------------------------------------------------------ */
async function uploadFile(file) {
  if (!file) return;
  const fd = new FormData();
  const isText = file.type.startsWith('text/') || /\.txt$/i.test(file.name);
  if (isText) fd.append('transcript', await file.text());
  else fd.append('audio', file, file.name);
  fd.append('patient_id', S.forPatient?.id || '');
  fd.append('duration_s', '0');
  await submitConsult(fd);
}

/* ------------------------------------------------------------------ */
/* Processing                                                          */
/* ------------------------------------------------------------------ */
const STEPS = [
  ['salvat', 'Înregistrare salvată', 'Este în siguranță pe acest calculator'],
  ['transcriere', 'Transcriere', 'Se scrie tot ce s-a spus'],
  ['codex', 'Codex scrie actele', 'Doar ce a spus medicul, fără opinii'],
  ['documente', 'Documente gata', 'Se salvează în istoricul pacientului'],
];
const CHECK = '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';

async function submitConsult(fd) {
  setFocusMode(false);
  let meta;
  // Doherty: show the next pose at once, while the upload runs.
  S.view = 'proc';
  const shown = showProcessing(null);
  try {
    meta = await api.post('/api/consultations', fd);
  } catch (e) {
    await shown;
    toast('Nu am putut salva consultația: ' + e.message, 'err');
    return goHome();
  }
  await shown;
  S.forPatient = null;
  S.pending.add(meta.id);
  S.watching = meta.id;
  renderSteps(meta);
  poll();
}

function showProcessing() {
  return show(`
    <div class="proc">
      <p class="eyebrow">Consultație nouă</p>
      <h1 class="title">Se pregătesc actele</h1>
      <ol class="steps stagger" id="steps">${STEPS.map(([k, t, s], i) => `
        <li class="step ${i === 0 ? 'now' : ''}" data-k="${k}" style="--i:${i}"><span class="mark">${CHECK}</span><span><b>${t}</b><small>${s}</small></span></li>`).join('')}</ol>
      <div id="procExtra" class="proc-note">
        <span>Puteți începe următoarea consultație. Aceasta se termină singură.</span>
        <button class="btn" type="button" id="nextBtn"><i class="dot"></i>Consultație nouă</button>
      </div>
    </div>`, {cls: ''});
}

function renderSteps(meta) {
  if (S.view !== 'proc' || S.watching !== meta.id) return;
  const idx = meta.status === 'gata' ? 4 : Math.max(0, STEPS.findIndex(s => s[0] === meta.status));
  $$('#steps .step').forEach((li, i) => {
    const state = i < idx || meta.status === 'gata' ? 'done' : i === idx && meta.status !== 'eroare' ? 'now' : '';
    if (li.dataset.state !== state) {
      li.dataset.state = state;
      li.className = 'step ' + state;
      if (state === 'done') anim(li, [{transform: 'translateX(0)'}, {transform: 'translateX(6px)'}, {transform: 'translateX(0)'}], {duration: 360, easing: E.spring});
    }
  });
  const extra = $('#procExtra');
  if (meta.status === 'eroare' && extra && !$('#retryBtn')) {
    extra.outerHTML = `<div class="errbox" id="procExtra"><b>Nu s-au putut genera actele.</b><p>${esc(meta.error || 'Eroare necunoscută.')}</p>
      <div class="rec-actions" style="justify-content:flex-start"><button class="btn primary" type="button" id="retryBtn" data-cid="${esc(meta.id)}">Încearcă din nou</button>
      <button class="btn" type="button" id="homeBtn">Înapoi</button></div><p class="sub" style="margin:12px 0 0">Înregistrarea este salvată și nu se pierde.</p></div>`;
  }
}

let pollTimer = 0;
function poll() {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(async () => {
    for (const cid of [...S.pending]) {
      let c;
      try { c = await api.get(`/api/consultations/${cid}`); } catch { continue; }
      renderSteps(c);
      if (c.status === 'gata' || c.status === 'eroare') {
        S.pending.delete(cid);
        await loadPatients({animate: false});
        if (c.status === 'gata') onDone(c);
        else if (S.watching !== cid || S.view !== 'proc') toast('O consultație nu a putut fi procesată.', 'err', 'Vezi', () => openConsult(cid));
      }
    }
    if (S.pending.size) poll();
  }, 650);
}

async function onDone(c) {
  const p = S.patients.find(x => x.id === c.patient_id);
  if (S.view === 'proc' && S.watching === c.id) {
    // Exaggerated, short confirmation, then the documents themselves.
    const steps = $('#steps');
    steps && anim(steps, [{transform: 'scale(1)'}, {transform: 'scale(1.03)'}, {transform: 'scale(1)'}], {duration: 420, easing: E.spring});
    await sleep(650);
    await openConsult(c.id, {fresh: true});
  } else {
    toast(`Actele pentru ${p ? p.name : 'pacient'} sunt gata.`, 'ok', 'Deschide', () => openConsult(c.id));
  }
  const row = $(`.prow[data-pid="${CSS.escape(c.patient_id)}"]`);
  const from = $('.doc') || $('.toast:last-child');
  if (row && from) flyArc(from, row);
}

/* Arc: a little sheet of paper flies from the result to the patient's row. */
async function flyArc(fromEl, toEl) {
  if (RM.matches) { pulse(toEl); return; }
  const a = fromEl.getBoundingClientRect(), b = toEl.getBoundingClientRect();
  if (!b.width || b.bottom < 0 || b.top > innerHeight) return pulse(toEl);
  const fly = document.createElement('div'); fly.className = 'flyer'; document.body.append(fly);
  const x0 = a.left + a.width / 2 - 27, y0 = a.top + a.height / 2 - 33;
  const x2 = b.left + 30 - 27, y2 = b.top + b.height / 2 - 33;
  const x1 = (x0 + x2) / 2, y1 = Math.min(y0, y2) - 160; // control point above: a real arc
  const kf = [];
  for (let i = 0; i <= 16; i++) {
    const t = i / 16, u = 1 - t;
    const x = u * u * x0 + 2 * u * t * x1 + t * t * x2, y = u * u * y0 + 2 * u * t * y1 + t * t * y2;
    const s = 1 - .55 * t, rot = -14 * Math.sin(Math.PI * t);
    kf.push({transform: `translate(${x}px,${y}px) rotate(${rot}deg) scale(${s})`, opacity: t > .92 ? 0 : 1});
  }
  await anim(fly, kf, {duration: 720, easing: E.inout}).finished;
  fly.remove();
  pulse(toEl);
}
function pulse(el) {
  el.classList.remove('pulse'); void el.offsetWidth; el.classList.add('pulse');
  anim(el, [{transform: 'scale(1)'}, {transform: 'scale(1.04)'}, {transform: 'scale(1)'}], {duration: 420, easing: E.spring});
}

/* ------------------------------------------------------------------ */
/* Consultation result                                                 */
/* ------------------------------------------------------------------ */
const BACK = '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>';
const TICK = '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const PRINTER = '<svg viewBox="0 0 24 24"><path d="M7 9V3h10v6M7 17H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2M7 14h10v7H7z"/></svg>';
const PDFI = '<svg viewBox="0 0 24 24"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>';
const XMARK = '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
const BIN = '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>';
const actMeta = k => S.acts[k] || {key: k, label: k, hint: ''};
const docObj = d => typeof d === 'string' ? actMeta(d) : d;

async function openConsult(cid, {fresh = false} = {}) {
  const c = await api.get(`/api/consultations/${cid}`);
  if (c.status !== 'gata') {
    S.view = 'proc'; S.watching = cid;
    await showProcessing(); renderSteps(c);
    if (c.status !== 'eroare') { S.pending.add(cid); poll(); }
    return;
  }
  const p = S.patients.find(x => x.id === c.patient_id) || {name: 'Pacient'};
  S.view = 'consult'; S.current = c.patient_id; markCurrentRow(); setFocusMode(false);
  const r = c.record || {};
  const li = (t, xs) => xs && xs.length ? `<div><h3>${t}</h3><ul>${xs.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '';
  const one = (t, x) => x ? `<div><h3>${t}</h3><p>${esc(x)}</p></div>` : '';
  const docs = (c.documents || []).map(docObj);
  await show(`
    <div class="settle">
      <button class="back" type="button" data-pid="${esc(c.patient_id)}">${BACK}${esc(p.name)}</button>
      <div>
        <p class="eyebrow">${esc(dayLabel(c.created_at))}, ${esc(timeLabel(c.created_at))}${c.duration_s ? ` · ${Math.max(1, Math.round(c.duration_s / 60))} min` : ''}</p>
        <h1 class="title">${esc(p.name)}</h1>
      </div>
      <div class="card summary" id="summary"><span class="k">Rezumat</span>${esc(c.summary || r.rezumat || 'Nu s-a putut face un rezumat.')}</div>
      <h2 class="h2">Documente · ${docs.length}</h2>
      <div class="docs stagger">${docs.map((d, i) => `
        <button type="button" class="doc k-${esc(d.key)}${d.edited ? ' edited' : ''}" data-cid="${esc(c.id)}" data-key="${esc(d.key)}" style="--i:${i}">
          <span class="paper"></span><span class="dtxt"><b>${esc(d.label)}</b><small>${esc(d.hint || '')}</small></span>
        </button>`).join('')}</div>
      <details class="more"><summary>Ce s-a spus în consultație</summary><div class="body said">
        ${li('Relatat de pacient', r.relatat_de_pacient)}${li('Constatările medicului', r.constatari_medic)}
        ${one('Diagnostic, cum l-a spus medicul', r.diagnostic_medic)}${li('Tratament', r.tratament)}
        ${li('Recomandări', r.recomandari)}${one('Control', r.control)}
      </div></details>
      <details class="more"><summary>Transcriere completă</summary><div class="body"><p class="transcript">${esc(c.transcript)}</p></div></details>
      <button type="button" class="btn danger-quiet" data-del="${esc(c.id)}">${BIN}Șterge consultația</button>
    </div>`);
  if (fresh) {
    const sum = $('#summary');
    sum && pulse(sum);
  }
}

/* ------------------------------------------------------------------ */
/* Patient                                                             */
/* ------------------------------------------------------------------ */
/* Delete a consultation. It goes to trash on the server, so the toast can undo it. */
async function deleteConsult(cid, trigger) {
  const item = trigger.closest('.tl');
  trigger.disabled = true;
  let res;
  try { res = await api.del(`/api/consultations/${encodeURIComponent(cid)}`); }
  catch (err) { trigger.disabled = false; return toast(err.message, 'err'); }
  const pid = res.patient_id;
  if (item) {
    // Fold the card away, then let the rest of the timeline close the gap.
    const h = item.offsetHeight;
    item.style.overflow = 'hidden';
    await anim(item, [{opacity: 1, height: h + 'px', marginBottom: getComputedStyle(item).marginBottom},
                      {opacity: 0, height: '0px', marginBottom: '0px'}],
               {duration: 260, easing: E.inout}).finished;
    item.remove();
    const left = document.querySelectorAll('.timeline .tl').length;
    const h2 = [...document.querySelectorAll('.h2')].find(x => x.textContent.startsWith('Istoric'));
    if (h2) h2.textContent = `Istoric · ${left} ${left === 1 ? 'consultație' : 'consultații'}`;
    if (!left) document.querySelector('.timeline')?.insertAdjacentHTML('afterend', '<p class="empty">Nicio consultație încă.</p>');
  } else if (pid) await openPatient(pid);
  else await goHome();
  loadPatients({animate: false});
  toast('Consultația a fost ștearsă.', 'ok', 'Anulează', async () => {
    try {
      await api.post(`/api/consultations/${encodeURIComponent(cid)}/restore`);
      await loadPatients({animate: false});
      if (pid && (S.view === 'patient' || S.view === 'consult') && S.current === pid) await openPatient(pid);
      else if (S.view === 'home') await goHome();
      toast('Consultația a fost recuperată.', 'ok');
    } catch (err) { toast(err.message, 'err'); }
  });
}

/* ------------------------------------------------------------------ */
/* Selecting consultations in the patient history                      */
/* A square in each card's corner; a bar at the bottom acts on all the */
/* documents of the selected consultations, filtered by kind of act.   */
/* ------------------------------------------------------------------ */
const Sel = (() => {
  const picked = new Set(), off = new Set();   // off: kinds of act left out
  let bar = null;
  const visits = () => (S.patientDetail?.visits || []).filter(v => picked.has(v.id));
  const items = () => visits().flatMap(v => (v.documents || []).map(docObj).filter(d => !off.has(d.key)).map(d => ({cid: v.id, key: d.key})));
  const kinds = () => {
    const m = new Map();
    for (const v of visits()) for (const d of (v.documents || []).map(docObj)) m.set(d.key, {...d, n: (m.get(d.key)?.n || 0) + 1});
    return [...m.values()];
  };
  const ready = () => (S.patientDetail?.visits || []).filter(v => v.status === 'gata').map(v => v.id);
  function paint() {
    $$('.pick').forEach(b => {
      const on = picked.has(b.dataset.pick);
      b.setAttribute('aria-checked', String(on));
      b.closest('.card')?.classList.toggle('picked', on);
    });
    document.body.classList.toggle('selecting', picked.size > 0);
    if (!picked.size) { hide(); return; }
    if (!bar) {
      bar = document.createElement('div'); bar.id = 'selbar'; bar.className = 'selbar'; bar.setAttribute('role', 'toolbar');
      document.body.append(bar);
      anim(bar, [{opacity: 0, transform: 'translate(-50%, 24px)'}, {opacity: 1, transform: 'translate(-50%, 0)'}], {duration: 280, easing: E.out});
    }
    const n = items().length;
    bar.innerHTML = `
      <div class="sel-top">
        <b>${picked.size} ${picked.size === 1 ? 'consultație' : 'consultații'} · ${n} ${n === 1 ? 'document' : 'documente'}</b>
        <button type="button" class="linkish" data-sel="all">${picked.size === ready().length ? 'Deselectează tot' : 'Selectează tot'}</button>
        <button type="button" class="sel-x" data-sel="clear" aria-label="Închide selecția">${XMARK}</button>
      </div>
      <div class="sel-kinds" aria-label="Ce acte">${kinds().map(k => `
        <button type="button" class="kind" data-kind="${esc(k.key)}" aria-pressed="${!off.has(k.key)}">${TICK}${esc(k.label)}${k.n > 1 ? ` <i>${k.n}</i>` : ''}</button>`).join('')}</div>
      <div class="sel-acts">
        <button type="button" class="btn primary" data-sel="print" ${n ? '' : 'disabled'}>${PRINTER}Tipărește</button>
        <button type="button" class="btn" data-sel="pdf" ${n ? '' : 'disabled'}>${PDFI}Salvează PDF</button>
        <button type="button" class="btn danger-quiet" data-sel="delete">${BIN}Șterge</button>
      </div>`;
  }
  async function hide() {
    if (!bar) return;
    const b = bar; bar = null;
    await anim(b, [{opacity: 1, transform: 'translate(-50%, 0)'}, {opacity: 0, transform: 'translate(-50%, 24px)'}], {duration: 180, easing: E.in}).finished;
    b.remove();
  }
  async function pdfBlob() {
    const r = await fetch('/api/bundle/pdf', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({items: items()})});
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Eroare ${r.status}`);
    const name = (r.headers.get('content-disposition') || '').match(/filename="?([^";]+)/)?.[1] || 'acte.pdf';
    return [await r.blob(), decodeURIComponent(name)];
  }
  async function busy(btn, job) {
    const was = btn.innerHTML; btn.disabled = true; btn.classList.add('working');
    try { await job(); } catch (err) { toast(err.message || String(err), 'err'); }
    finally { if (btn.isConnected) { btn.disabled = false; btn.classList.remove('working'); btn.innerHTML = was; } }
  }
  const act = {
    async print(btn) {
      if (!api.real) return toast('Tipărirea mai multor acte merge în aplicația de pe Mac.');
      await busy(btn, async () => {
        if (window.pywebview?.api?.print_doc) return window.pywebview.api.print_doc(items());
        const [blob] = await pdfBlob();
        const f = document.createElement('iframe'); f.className = 'print-frame'; f.src = URL.createObjectURL(blob);
        f.onload = () => { f.contentWindow.focus(); f.contentWindow.print(); };
        document.body.append(f); setTimeout(() => f.remove(), 60000);
      });
    },
    async pdf(btn) {
      if (!api.real) return toast('PDF-ul se salvează din aplicația de pe Mac.');
      await busy(btn, async () => {
        if (window.pywebview?.api?.save_pdf) {
          const where = await window.pywebview.api.save_pdf(items());
          if (where) toast(`PDF salvat: ${where.split('/').pop()}`, 'ok');
          return;
        }
        const [blob, name] = await pdfBlob();
        const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
        document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        toast('PDF salvat în Descărcări.', 'ok');
      });
    },
    async delete(btn) {
      const ids = [...picked], pid = S.patientDetail.id;
      await openPop(btn, `<h2>Ștergeți ${ids.length === 1 ? 'consultația' : `cele ${ids.length} consultații`}?</h2>
        <p class="sub">Se șterg cu toate actele lor. Puteți anula imediat după.</p>
        <div class="row-end"><button class="btn" type="button" id="selNo">Renunță</button><button class="btn danger" type="button" id="selYes">${BIN}Șterge</button></div>`);
      $('#selNo').onclick = () => closeLayer();
      $('#selYes').onclick = async () => {
        await closeLayer();
        const done = [];
        for (const id of ids) {
          try { await api.del(`/api/consultations/${encodeURIComponent(id)}`); done.push(id); }
          catch (err) { toast(err.message, 'err'); }
        }
        await loadPatients({animate: false});
        await openPatient(pid);
        if (done.length) toast(done.length === 1 ? 'Consultația a fost ștearsă.' : `${done.length} consultații șterse.`, 'ok', 'Anulează', async () => {
          for (const id of done) { try { await api.post(`/api/consultations/${encodeURIComponent(id)}/restore`); } catch {} }
          await loadPatients({animate: false});
          if (S.current === pid) await openPatient(pid);
          toast('Consultațiile au fost recuperate.', 'ok');
        });
      };
    },
  };
  return {
    size: () => picked.size,
    toggle(cid) { picked.has(cid) ? picked.delete(cid) : picked.add(cid); paint(); },
    clear() { if (!picked.size && !bar) return; picked.clear(); off.clear(); paint(); },
    click(t) {
      if (t.dataset.kind) { off.has(t.dataset.kind) ? off.delete(t.dataset.kind) : off.add(t.dataset.kind); return paint(); }
      const k = t.dataset.sel;
      if (k === 'clear') return this.clear();
      if (k === 'all') {
        const all = ready();
        if (picked.size === all.length) picked.clear(); else all.forEach(id => picked.add(id));
        return paint();
      }
      if (act[k]) return act[k](t);
    },
  };
})();

/* Delete a patient: ask first (it takes all their consultations), then offer Undo. */
async function confirmDeletePatient(trigger) {
  const p = S.patientDetail, n = p.visits.length;
  await openPop(trigger, `<h2>Ștergeți pacientul?</h2>
    <p class="sub">Se șterg <b>${esc(p.name || 'pacientul')}</b> și ${n === 1 ? 'consultația sa' : `toate cele ${n} consultații ale sale`}, cu actele generate.</p>
    <div class="row-end"><button class="btn" type="button" id="delPNo">Renunță</button><button class="btn danger" type="button" id="delPYes">${BIN}Șterge</button></div>`);
}
async function deletePatient() {
  const p = S.patientDetail, pid = p.id;
  try { await api.del(`/api/patients/${encodeURIComponent(pid)}`); }
  catch (err) { await closeLayer(); return toast(err.message, 'err'); }
  await closeLayer();
  const row = document.querySelector(`.prow[data-pid="${CSS.escape(pid)}"]`)?.closest('li');
  if (row) {
    row.style.overflow = 'hidden';
    await anim(row, [{opacity: 1, height: row.offsetHeight + 'px'}, {opacity: 0, height: '0px'}], {duration: 260, easing: E.inout}).finished;
  }
  S.current = null;
  await loadPatients({animate: false});
  await goHome();
  toast(`${p.name || 'Pacientul'} a fost șters.`, 'ok', 'Anulează', async () => {
    try {
      await api.post(`/api/patients/${encodeURIComponent(pid)}/restore`);
      await loadPatients({animate: false});
      await openPatient(pid);
      toast('Pacientul a fost recuperat.', 'ok');
    } catch (err) { toast(err.message, 'err'); }
  });
}

async function openPatient(pid) {
  const p = await api.get(`/api/patients/${pid}`);
  S.view = 'patient'; S.current = pid; markCurrentRow(); setFocusMode(false);
  const facts = [p.cnp && `CNP ${p.cnp}`, p.varsta && `${p.varsta} ani`, p.sex, p.adresa].filter(Boolean).join(' · ');
  await show(`
    <div class="settle">
      <div class="phead">
        <span class="avatar big" style="--c:${avatarColor(p.name)}">${esc(initials(p.name))}</span>
        <div class="who"><h1 class="title">${esc(p.name || 'Fără nume')}</h1><p class="sub" style="margin:4px 0 0">${esc(facts || 'Date de identificare necompletate')}</p></div>
        <div class="acts">
          <button class="btn primary" type="button" id="recFor"><i class="dot"></i>Consultație nouă</button>
          <button class="btn" type="button" id="editP">Corectează datele</button>
          <button class="icon-btn danger-icon" type="button" id="delP" aria-label="Șterge pacientul" title="Șterge pacientul">${BIN}</button>
        </div>
      </div>
      <h2 class="h2">Istoric · ${p.visits.length} ${p.visits.length === 1 ? 'consultație' : 'consultații'}</h2>
      ${p.visits.length ? `<ol class="timeline stagger">${p.visits.map((v, i) => `
        <li class="tl" style="--i:${i}">
          <div class="date">${esc(dayLabel(v.created_at))}<span>${esc(timeLabel(v.created_at))}</span></div>
          <div class="card" data-cid="${esc(v.id)}" role="button" tabindex="0">
            ${['gata', 'eroare'].includes(v.status) ? `<button type="button" class="del" data-del="${esc(v.id)}" aria-label="Șterge consultația" title="Șterge consultația">${BIN}</button>` : ''}
            ${v.status === 'gata' ? `<button type="button" class="pick" data-pick="${esc(v.id)}" role="checkbox" aria-checked="false" aria-label="Selectează consultația" title="Selectează">${TICK}</button>` : ''}
            ${v.status !== 'gata' ? `<span class="tag ${STATUS[v.status]?.[1] || ''}">${esc(STATUS[v.status]?.[0] || v.status)}</span>` : ''}
            <div>${esc(v.summary || '')}</div>
            <div class="chips">${(v.documents || []).map(docObj).map(d => `<button type="button" class="chip" data-cid="${esc(v.id)}" data-key="${esc(d.key)}">${esc(d.label)}</button>`).join('')}</div>
          </div>
        </li>`).join('')}</ol>` : '<p class="empty">Nicio consultație încă.</p>'}
    </div>`);
  S.patientDetail = p;
}

/* ------------------------------------------------------------------ */
/* Layers: popover from its trigger, back to its trigger               */
/* ------------------------------------------------------------------ */
let layer = null;
function originFrom(trigger, box) {
  const t = trigger.getBoundingClientRect();
  return `${t.left + t.width / 2 - box.left}px ${t.top + t.height / 2 - box.top}px`;
}
async function openPop(trigger, html, {wide = false, onOpen} = {}) {
  if (layer) await closeLayer();
  const el = document.createElement('div');
  el.className = 'pop'; el.setAttribute('role', 'dialog'); el.innerHTML = html;
  if (wide) el.style.width = 'min(520px, calc(100vw - 24px))';
  $('#layer').append(el);
  const t = trigger.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;
  let left = Math.min(Math.max(12, t.right - w), innerWidth - w - 12);
  let top = t.bottom + 10;
  if (top + h > innerHeight - 12) top = Math.max(12, t.top - h - 10);
  el.style.left = left + 'px'; el.style.top = top + 'px';
  const box = {left, top};
  el.style.transformOrigin = originFrom(trigger, box);
  trigger.setAttribute('aria-expanded', 'true');
  layer = {el, trigger, kind: 'pop'};
  anim(el, [{opacity: 0, transform: 'scale(.95)'}, {opacity: 1, transform: 'scale(1)'}], {duration: 190, easing: E.out});
  onOpen && onOpen(el);
  (el.querySelector('input,button:not([data-skip])') || el).focus({preventScroll: true});
  return el;
}
async function closeLayer() {
  if (!layer) return;
  if (layer.beforeClose && !(await layer.beforeClose())) return;
  if (!layer) return;
  const {el, trigger, kind, back} = layer;
  layer = null;
  trigger?.setAttribute?.('aria-expanded', 'false');
  if (kind === 'viewer') {
    await back();
  } else {
    el.style.transformOrigin = originFrom(trigger, el.getBoundingClientRect());
    await anim(el, [{opacity: 1, transform: 'scale(1)'}, {opacity: 0, transform: 'scale(.95)'}], {duration: 150, easing: E.in}).finished;
  }
  el.remove();
  trigger?.focus?.({preventScroll: true});
}

/* Document viewer: grows out of its card (FLIP), returns into it.
   The doctor can correct the document in place, print it or save it as PDF. */
const EDIT_CSS = `
  body[contenteditable] { outline: none; caret-color: #1a5fd0; }
  body[contenteditable] .field, body[contenteditable] td, body[contenteditable] .inline-box { transition: background .15s; }
  body[contenteditable] .field:hover, body[contenteditable] td:hover { background: #f3f7ff; }
  body[contenteditable] .v:empty, body[contenteditable] .inline-box:empty { background: #fff6c7; }
  body[contenteditable] .box, body[contenteditable] .tiny-box { cursor: pointer; background: #f3f7ff; }
  @media print { body[contenteditable] * { background: none !important; } }`;

async function openDoc(trigger, cid, key) {
  if (layer) await closeLayer();
  const d = actMeta(key);
  const c = await api.get(`/api/consultations/${cid}`);
  const entry = () => (c.documents || []).map(docObj).find(x => x.key === key) || {};
  const el = document.createElement('div');
  el.className = 'viewer'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', d.label);
  const src = `/api/consultations/${encodeURIComponent(cid)}/docs/${encodeURIComponent(key)}`;
  let body;
  if (api.real) body = `<iframe title="${esc(d.label)}" src="${src}"></iframe>`;
  else {
    const p = await api.get(`/api/patients/${c.patient_id}`);
    body = `<div class="sheet">${c.edits?.[key] ?? demo.sheet(key, c, p)}</div>`;
  }
  el.innerHTML = `<header><h2>${esc(d.label)}</h2>
      <span class="vtools" data-mode="view">
        <button class="btn" type="button" id="editDoc">Editează</button>
        <button class="btn" type="button" id="pdfDoc">PDF</button>
        <button class="btn primary" type="button" id="printBtn">Tipărește</button>
        <button class="btn" type="button" id="closeV">Închide</button>
      </span>
      <span class="vtools" data-mode="edit" hidden>
        <button class="btn" type="button" id="cancelEdit">Renunță</button>
        <button class="btn primary" type="button" id="saveDoc">Salvează</button>
      </span></header>
    <div class="mbar" id="editedTag" hidden><span>Modificat de medic. Aceasta este varianta corectată.</span>
      <button class="link" type="button" id="revertDoc">Revino la varianta generată</button></div>
    <div class="ebar" hidden>Scrieți direct pe document. Câmpurile galbene nu au fost rostite în consultație. Un clic pe o căsuță o bifează.</div>
    <div class="vbody vfade">${body}</div>`;

  /* Editing: the page inside the frame becomes editable, nothing else changes. */
  const V = {editing: false, dirty: false, before: ''};
  const frame = () => $('iframe', el);
  const page = () => api.real ? frame()?.contentDocument : null;
  const surface = () => api.real ? page()?.body : $('.sheet', el);
  const markDirty = () => { V.dirty = true; };
  const tickBox = e => {
    const b = e.target.closest?.('.box,.tiny-box');
    if (!V.editing || !b) return;
    e.preventDefault();
    b.textContent = b.textContent.trim() ? '' : 'X';
    markDirty();
  };
  const refreshTag = () => {
    const edited = !!entry().edited;
    $('#editedTag', el).hidden = !edited || V.editing;
    if (trigger.classList.contains('doc')) trigger.classList.toggle('edited', edited);
  };
  const setMode = editing => {
    V.editing = editing;
    $$('.vtools', el).forEach(t => t.hidden = t.dataset.mode !== (editing ? 'edit' : 'view'));
    const bar = $('.ebar', el);
    if (editing) { bar.hidden = false; anim(bar, [{opacity: 0, transform: 'translateY(-6px)'}, {opacity: 1, transform: 'none'}], {duration: 200, easing: E.out}); }
    else bar.hidden = true;
    el.classList.toggle('editing', editing);
    refreshTag();
  };
  const serialize = () => {
    if (!api.real) return surface().innerHTML;
    const doc = page();
    const clone = doc.documentElement.cloneNode(true);
    clone.querySelector('#lexi-edit')?.remove();
    clone.querySelector('body')?.removeAttribute('contenteditable');
    clone.querySelector('body')?.removeAttribute('spellcheck');
    return '<!DOCTYPE html>\n' + clone.outerHTML;
  };
  V.startEdit = () => {
    const s = surface();
    if (!s) return toast('Documentul încă se încarcă. Încercați din nou.', 'err');
    V.before = s.innerHTML; V.dirty = false;
    if (api.real) {
      const doc = page();
      if (!doc.getElementById('lexi-edit')) {
        const st = doc.createElement('style'); st.id = 'lexi-edit'; st.textContent = EDIT_CSS; doc.head.append(st);
        doc.addEventListener('input', markDirty);
        doc.addEventListener('click', tickBox);
        doc.addEventListener('keydown', e => {
          if (!V.editing) return;
          if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); V.save(); }
          if (e.key === 'Escape') { e.preventDefault(); V.cancel(); }
        });
      }
    } else if (!s._wired) { s.addEventListener('input', markDirty); s.addEventListener('click', tickBox); s._wired = true; }
    s.setAttribute('contenteditable', 'true'); s.setAttribute('spellcheck', 'true');
    setMode(true);
    s.focus();
    // Put the caret in the first empty field, where the doctor most likely types.
    const first = s.querySelector('.v:empty, .inline-box:empty');
    if (first) { const r = s.ownerDocument.createRange(); r.selectNodeContents(first); r.collapse(true); const sel = s.ownerDocument.getSelection(); sel.removeAllRanges(); sel.addRange(r); first.scrollIntoView?.({block: 'center'}); }
  };
  V.stopEdit = () => { const s = surface(); s?.removeAttribute('contenteditable'); s?.removeAttribute('spellcheck'); setMode(false); };
  V.cancel = () => { const s = surface(); if (s && V.dirty) s.innerHTML = V.before; V.dirty = false; V.stopEdit(); };
  V.save = async ({quiet = false} = {}) => {
    if (!V.dirty) { V.stopEdit(); return true; }
    const btn = $('#saveDoc', el); btn.disabled = true;
    try {
      surface().removeAttribute('contenteditable');
      const meta = await api.put(src, {html: serialize()});
      c.documents = meta.documents || c.documents;
      V.dirty = false; V.stopEdit(); refreshTag();
      toast(quiet ? 'Modificările documentului au fost salvate.' : 'Documentul a fost salvat.', 'ok');
      return true;
    } catch (err) {
      surface().setAttribute('contenteditable', 'true');
      toast(`Nu s-a salvat: ${err.message}`, 'err');
      return false;
    } finally { btn.disabled = false; }
  };
  V.revert = async () => {
    try {
      const meta = await api.call('DELETE', `${src}/edits`);
      c.documents = meta.documents || c.documents;
      if (api.real) frame().contentWindow.location.reload();
      else { const p = await api.get(`/api/patients/${c.patient_id}`); surface().innerHTML = demo.sheet(key, c, p); }
      refreshTag();
      toast('S-a revenit la documentul generat.', 'ok', 'Anulează', async () => {
        // Undo the revert: the corrected text is still in memory.
        V.dirty = true; V.before = ''; await V.save({quiet: true});
      });
    } catch (err) { toast(err.message, 'err'); }
  };
  V.print = () => {
    if (!api.real) {
      // Preview: print the sheet alone, in a hidden frame.
      const f = document.createElement('iframe'); f.className = 'print-frame'; document.body.append(f);
      f.contentDocument.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(d.label)}</title><style>${[...document.styleSheets].flatMap(s => { try { return [...s.cssRules].map(r => r.cssText).filter(t => t.startsWith('.sheet')); } catch { return []; } }).join('\n')}</style></head><body><div class="sheet">${surface().innerHTML}</div></body></html>`);
      f.contentDocument.close();
      f.contentWindow.focus(); f.contentWindow.print();
      setTimeout(() => f.remove(), 1000);
      return;
    }
    if (window.pywebview?.api?.print_doc) {
      // Mac app: the macOS print panel, from the same PDF the PDF button saves.
      (async () => {
        if (V.dirty && !(await V.save({quiet: true}))) return;
        try { await window.pywebview.api.print_doc(src); }
        catch (err) { toast(`Tipărirea nu a pornit. (${err.message || err})`, 'err'); }
      })();
      return;
    }
    try { frame().contentWindow.focus(); frame().contentWindow.print(); }
    catch { toast('Tipărirea nu a pornit. Apăsați Cmd+P în document.', 'err'); }
  };
  V.pdf = async () => {
    if (!api.real) return toast('PDF-ul se salvează din aplicația de pe Mac.');
    if (V.dirty && !(await V.save({quiet: true}))) return;
    const btn = $('#pdfDoc', el); btn.disabled = true;
    if (window.pywebview?.api?.save_pdf) {
      // Mac app: the macOS Save dialog, opened in Downloads.
      try {
        const where = await window.pywebview.api.save_pdf(src);
        if (where) toast(`PDF salvat: ${where.split('/').pop()}`, 'ok');
      } catch (err) { toast(`PDF-ul nu s-a putut face. (${err.message || err})`, 'err'); }
      finally { btn.disabled = false; }
      return;
    }
    try {
      const r = await fetch(`${src}/pdf`, {cache: 'no-store'});
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Eroare ${r.status}`);
      const name = (r.headers.get('content-disposition') || '').match(/filename="?([^";]+)/)?.[1] || `${key}.pdf`;
      const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = decodeURIComponent(name);
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      toast('PDF salvat în Descărcări.', 'ok');
    } catch (err) {
      toast(`PDF-ul nu s-a putut face. Folosiți Tipărește, apoi „Salvează ca PDF”. (${err.message})`, 'err');
    } finally { btn.disabled = false; }
  };

  const scrim = $('#scrim');
  scrim.hidden = false;
  anim(scrim, [{opacity: 0}, {opacity: 1}], {duration: 220, easing: E.out});
  $('#layer').append(el);
  refreshTag();
  const to = el.getBoundingClientRect(), from = trigger.getBoundingClientRect();
  const fx = (r) => `translate(${r.left - to.left}px,${r.top - to.top}px) scale(${r.width / to.width},${r.height / to.height})`;
  anim(el, [{transform: fx(from), borderRadius: '40px', opacity: .6}, {transform: 'none', borderRadius: '18px', opacity: 1}], {duration: 380, easing: E.out});
  layer = {el, trigger, kind: 'viewer', doc: V,
    // Closing never loses what the doctor typed: unsaved corrections are saved first.
    beforeClose: async () => !(V.editing && V.dirty) || V.save({quiet: true}),
    back: async () => {
      const dest = trigger.isConnected ? trigger.getBoundingClientRect() : null;
      anim(scrim, [{opacity: 1}, {opacity: 0}], {duration: 220, easing: E.in}).finished.then(() => scrim.hidden = true);
      if (dest && dest.width) await anim(el, [{transform: 'none', opacity: 1}, {transform: fx(dest), borderRadius: '40px', opacity: .4}], {duration: 260, easing: E.inout}).finished;
      else await anim(el, [{opacity: 1}, {opacity: 0}], {duration: 160}).finished;
    }};
  $('#closeV', el).focus({preventScroll: true});
}

/* Dropdown: 180ms, options stagger 30ms, back to the button on close. */
function dropdown(host, {value, options, onChange}) {
  const cur = () => options.find(o => o.value === value) || options[0];
  host.innerHTML = `<button type="button" class="dd-btn" aria-haspopup="listbox" aria-expanded="false" data-skip><span>${esc(cur().label)}</span></button>`;
  const btn = host.firstElementChild;
  let list = null;
  const close = async () => {
    if (!list) return;
    const l = list; list = null; btn.setAttribute('aria-expanded', 'false');
    await anim(l, [{opacity: 1, transform: 'scale(1)'}, {opacity: 0, transform: 'scale(.95) translateY(-4px)'}], {duration: 150, easing: E.in}).finished;
    l.remove(); btn.focus({preventScroll: true});
  };
  const open = () => {
    list = document.createElement('ul');
    list.className = 'dd-list stagger'; list.setAttribute('role', 'listbox');
    list.innerHTML = options.map((o, i) => `<li style="--i:${i}"><button type="button" class="opt" role="option" aria-selected="${o.value === value}" data-v="${esc(o.value)}"><b>${esc(o.label)}</b><small>${esc(o.hint || '')}</small></button></li>`).join('');
    host.append(list); btn.setAttribute('aria-expanded', 'true');
    anim(list, [{opacity: 0, transform: 'scale(.95) translateY(-4px)'}, {opacity: 1, transform: 'scale(1)'}], {duration: 180, easing: E.out});
    (list.querySelector('[aria-selected=true]') || list.querySelector('.opt')).focus({preventScroll: true});
    list.addEventListener('click', e => {
      const o = e.target.closest('.opt'); if (!o) return;
      value = o.dataset.v; btn.firstElementChild.textContent = cur().label; onChange(value); close();
    });
    const l = list;
    l.addEventListener('keydown', e => {
      const opts = $$('.opt', l), i = opts.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); opts[Math.min(opts.length - 1, i + 1)].focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); opts[Math.max(0, i - 1)].focus(); }
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
    });
  };
  btn.addEventListener('click', () => list ? close() : open());
  btn.addEventListener('keydown', e => { if ((e.key === 'ArrowDown') && !list) { e.preventDefault(); open(); } });
}

/* ------------------------------------------------------------------ */
/* Settings, usage, patient edit                                       */
/* ------------------------------------------------------------------ */
const PROFILE_FIELDS = [
  ['nume_medic', 'Numele medicului'], ['cod_parafa', 'Cod parafă'], ['unitate', 'Cabinet / unitate'],
  ['adresa_unitate', 'Adresa cabinetului'], ['cui', 'CUI'], ['casa_asigurari', 'Casa de asigurări'], ['nr_contract', 'Nr. contract CAS'],
];
const ENGINES = [
  {value: 'auto', label: 'Codex, cu rezervă locală', hint: 'Recomandat. Dacă Codex nu răspunde, folosește Ollama.'},
  {value: 'codex', label: 'Doar Codex', hint: 'Contul Codex de pe acest laptop.'},
  {value: 'ollama', label: 'Doar local (Ollama)', hint: 'Fără internet. Mai lent și mai puțin exact.'},
];
async function openSettings(trigger) {
  const pr = S.profile;
  await openPop(trigger, `
    <h2>Setări</h2><p class="sub">Datele cabinetului apar pe toate actele. Se scriu o singură dată.</p>
    <form class="form" id="profForm">
      <label>Cine scrie actele<div class="dd" id="engineDD"></div></label>
      <div class="two">${PROFILE_FIELDS.slice(0, 2).map(([k, l]) => `<label>${l}<input name="${k}" value="${esc(pr[k])}" autocomplete="off"></label>`).join('')}</div>
      ${PROFILE_FIELDS.slice(2).map(([k, l]) => `<label>${l}<input name="${k}" value="${esc(pr[k])}" autocomplete="off"></label>`).join('')}
      <div class="row-end"><button class="btn primary" type="submit">Salvează</button></div>
    </form>`, {wide: true, onOpen: el => {
      dropdown($('#engineDD', el), {value: S.settings.backend || 'auto', options: ENGINES, onChange: v => { S.settings.backend = v; api.put('/api/settings', {backend: v}).catch(() => {}); }});
    }});
}
async function saveProfile(form) {
  const body = Object.fromEntries(new FormData(form));
  try {
    S.profile = await api.put('/api/profile', body);
    await closeLayer();
    toast('Datele cabinetului au fost salvate.', 'ok');
    pulse($('#settingsBtn'));
  } catch (e) { toast(e.message, 'err'); }
}

let usageCache = null;
async function loadUsage() {
  try { usageCache = await api.get('/api/usage'); } catch { usageCache = null; }
  const u = usageCache, ring = $('#usageRing'), txt = $('#usageText');
  const w = u?.limits?.[0];
  if (!u || !u.found) { txt.textContent = 'neconectat'; ring.style.strokeDashoffset = 88; return; }
  const pct = w ? w.percent : 0;
  txt.textContent = w ? `${pct}% folosit` : `${fmtTok(u.today)} azi`;
  ring.style.strokeDashoffset = String(88 - 88 * pct / 100);
  ring.style.stroke = pct >= 80 ? 'var(--red)' : '';
}
function resetIn(iso) {
  if (!iso) return '';
  const s = (new Date(iso) - Date.now()) / 1000;
  if (s <= 0) return 'resetat';
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h >= 24 ? `se resetează ${dayLabel(iso).toLowerCase()}` : `se resetează în ${h} h ${m} min`;
}
async function openUsage(trigger) {
  await loadUsage();
  const u = usageCache;
  await openPop(trigger, !u || !u.found
    ? `<h2>Utilizare Codex</h2><p class="sub">Nu am găsit Codex pe acest laptop. Rulați <b>codex login</b> o dată în Terminal.</p>`
    : `<h2>Utilizare Codex</h2><p class="sub">${u.plan ? `Plan ${esc(u.plan)} · ` : ''}din contul Codex de pe acest laptop</p>
      ${(u.limits || []).map(w => `<div class="meter"><div><b>${esc(w.label)}</b><span>${w.percent}% · ${esc(resetIn(w.resets_at))}</span></div><div class="bar"><i class="${w.percent >= 80 ? 'hi' : ''}" style="width:${Math.max(2, w.percent)}%"></i></div></div>`).join('')}
      <div class="nums"><div><b>${fmtTok(u.today)}</b><span>tokeni azi</span></div><div><b>${fmtTok(u.week)}</b><span>tokeni în 7 zile</span></div></div>
      <p class="sub" style="margin:12px 0 0">LexiMed: ${u.app_runs} consultații procesate, ${fmtTok(u.app_tokens)} tokeni.</p>`);
}

async function editPatient(trigger) {
  const p = S.patientDetail;
  const F = [['nume', 'Nume'], ['prenume', 'Prenume'], ['cnp', 'CNP'], ['data_nasterii', 'Data nașterii'], ['varsta', 'Vârsta'], ['sex', 'Sex (M/F)'], ['adresa', 'Domiciliu']];
  await openPop(trigger, `<h2>Date pacient</h2><p class="sub">Corecturile se aplică și pe actele deja generate.</p>
    <form class="form" id="patForm">
      <div class="two">${F.slice(0, 2).map(([k, l]) => `<label>${l}<input name="${k}" value="${esc(p[k])}" autocomplete="off"></label>`).join('')}</div>
      <label>CNP<input name="cnp" value="${esc(p.cnp)}" inputmode="numeric" autocomplete="off" placeholder="13 cifre, cu sau fără spații"></label>
      <div class="two">${F.slice(3, 5).map(([k, l]) => `<label>${l}<input name="${k}" value="${esc(p[k])}" autocomplete="off"></label>`).join('')}</div>
      ${F.slice(5).map(([k, l]) => `<label>${l}<input name="${k}" value="${esc(p[k])}" autocomplete="off"></label>`).join('')}
      <div class="row-end"><button class="btn primary" type="submit">Salvează</button></div>
    </form>`, {wide: true});
}

/* ------------------------------------------------------------------ */
/* Toasts                                                              */
/* ------------------------------------------------------------------ */
function toast(msg, kind = '', action, fn) {
  const t = document.createElement('div');
  t.className = 'toast ' + kind;
  t.innerHTML = `<span>${esc(msg)}</span>${action ? `<button class="btn" type="button">${esc(action)}</button>` : ''}`;
  if (action) t.querySelector('button').onclick = () => { fn(); dismiss(); };
  $('#toasts').append(t);
  anim(t, [{opacity: 0, transform: 'translateY(24px) scale(.95)'}, {opacity: 1, transform: 'none'}], {duration: 320, easing: E.spring});
  const dismiss = async () => { await anim(t, [{opacity: 1}, {opacity: 0, transform: 'translateY(12px)'}], {duration: 180, easing: E.in}).finished; t.remove(); };
  setTimeout(dismiss, action ? 9000 : 4200);
}

/* ------------------------------------------------------------------ */
/* Text size switch: knob stretches 12% in flight                      */
/* ------------------------------------------------------------------ */
function setSize(big, animate) {
  const sw = $('#sizeSwitch'), knob = sw.firstElementChild;
  sw.setAttribute('aria-checked', String(big));
  document.documentElement.classList.toggle('big', big);
  if (animate) {
    const [a, b] = big ? [0, 28] : [28, 0];
    anim(knob, [
      {transform: `translateX(${a}px) scaleX(1)`},
      {transform: `translateX(${(a + b) / 2}px) scaleX(1.12)`, offset: .45},
      {transform: `translateX(${b}px) scaleX(1)`},
    ], {duration: 240, easing: E.inout, fill: 'none'});
  }
  try { localStorage.setItem('lexi-big', big ? '1' : '0'); } catch {}
}

/* ------------------------------------------------------------------ */
/* Light / dark. White by default; dark opens as a circle from the     */
/* button (View Transitions), or the colours glide where unsupported.  */
/* ------------------------------------------------------------------ */
function setTheme(dark, from) {
  const root = document.documentElement, btn = $('#themeBtn');
  const apply = () => {
    if (dark) root.dataset.theme = 'dark'; else delete root.dataset.theme;
    btn.setAttribute('aria-pressed', String(dark));
    const label = dark ? 'Mod luminos' : 'Mod întunecat';
    btn.setAttribute('aria-label', label); btn.title = label;
  };
  try { localStorage.setItem('lexi-theme', dark ? 'dark' : 'light'); } catch {}
  if (!from || RM.matches) return apply();
  if (document.startViewTransition) {
    const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    document.startViewTransition(apply).ready.then(() => {
      document.documentElement.animate(
        {clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`]},
        {duration: 520, easing: E.inout, pseudoElement: '::view-transition-new(root)'});
    }).catch(() => {});
  } else {
    root.classList.add('theming'); apply();
    setTimeout(() => root.classList.remove('theming'), 400);
  }
  anim(from, [{transform: 'rotate(0) scale(1)'}, {transform: 'rotate(-20deg) scale(.9)', offset: .4}, {transform: 'rotate(0) scale(1)'}], {duration: 420, easing: E.spring, fill: 'none'});
}

/* ------------------------------------------------------------------ */
/* Events                                                              */
/* ------------------------------------------------------------------ */
document.addEventListener('pointerdown', e => {
  const orb = e.target.closest('#recBtn');
  if (orb) windUp(orb);
});
document.addEventListener('pointerleave', e => { if (e.target?.id === 'recBtn') e.target._wind?.cancel(); }, true);

document.addEventListener('click', async e => {
  const t = e.target.closest('button,[data-cid][role=button]');
  if (!t) return;
  if (t.id === 'recBtn') { await release(t); return startRecording(); }
  if (t.id === 'stopBtn') return finishRecording();
  if (t.id === 'pauseBtn') return togglePause();
  if (t.id === 'cancelBtn') return cancelRecording();
  if (t.id === 'newBtn' || t.id === 'nextBtn' || t.id === 'homeBtn') { if (S.view === 'rec') return; if (t.id === 'newBtn') S.forPatient = null; return goHome(); }
  if (t.id === 'clearFor') { S.forPatient = null; return goHome(); }
  if (t.id === 'recFor') { S.forPatient = {id: S.patientDetail.id, name: S.patientDetail.name}; return goHome(); }
  if (t.id === 'uploadBtn') return $('#fileIn').click();
  if (t.id === 'retryBtn') { const m = await api.post(`/api/consultations/${t.dataset.cid}/retry`); S.view = 'proc'; S.watching = m.id; await showProcessing(); S.pending.add(m.id); renderSteps(m); return poll(); }
  if (t.id === 'settingsBtn') return layer?.trigger === t ? closeLayer() : openSettings(t);
  if (t.id === 'usageBtn') return layer?.trigger === t ? closeLayer() : openUsage(t);
  if (t.id === 'editP') return editPatient(t);
  if (t.id === 'delP') return confirmDeletePatient(t);
  if (t.id === 'delPYes') return deletePatient();
  if (t.id === 'delPNo') return closeLayer();
  if (t.id === 'closeV') return closeLayer();
  if (layer?.kind === 'viewer') {
    const V = layer.doc;
    if (t.id === 'printBtn') return V.print();
    if (t.id === 'editDoc') return V.startEdit();
    if (t.id === 'saveDoc') return V.save();
    if (t.id === 'cancelEdit') return V.cancel();
    if (t.id === 'revertDoc') return V.revert();
    if (t.id === 'pdfDoc') return V.pdf();
  }
  if (t.id === 'themeBtn') {
    const dark = document.documentElement.dataset.theme !== 'dark';
    setTheme(dark, t);
    api.put('/api/settings', {theme: dark ? 'dark' : 'light'}).catch(() => {});
    return;
  }
  if (t.id === 'sizeSwitch') {
    const big = t.getAttribute('aria-checked') !== 'true';
    setSize(big, true);
    api.put('/api/settings', {text_size: big ? 'big' : 'normal'}).catch(() => {});
    return;
  }
  if (t.dataset.pick) { e.stopPropagation(); return Sel.toggle(t.dataset.pick); }
  if (t.closest('#selbar')) return Sel.click(t);
  if (t.dataset.del) { e.stopPropagation(); return deleteConsult(t.dataset.del, t); }
  if (Sel.size() && t.matches('.tl .card') && t.querySelector('.pick')) return Sel.toggle(t.dataset.cid);
  if (t.classList.contains('doc') || t.classList.contains('chip')) { e.stopPropagation(); return openDoc(t, t.dataset.cid, t.dataset.key); }
  if (t.dataset.cid && t.matches('.tl .card')) return openConsult(t.dataset.cid);
  if (t.dataset.pid) return openPatient(t.dataset.pid);
});

document.addEventListener('keydown', e => {
  if (layer?.kind === 'viewer' && (e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey) {
    const k = e.key.toLowerCase();
    if (k === 'p') { e.preventDefault(); return layer.doc.print(); }
    if (k === 's' && layer.doc.editing) { e.preventDefault(); return layer.doc.save(); }
  }
  if (e.key === 'Escape' && !layer && Sel.size()) { e.preventDefault(); return Sel.clear(); }
  if (e.key === 'Escape' && layer?.kind === 'viewer' && layer.doc.editing) { e.preventDefault(); return layer.doc.cancel(); }
  if (e.key === 'Escape' && layer) { e.preventDefault(); closeLayer(); }
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.tl .card')) { e.preventDefault(); openConsult(e.target.dataset.cid); }
});

$('#scrim').addEventListener('click', () => closeLayer());
document.addEventListener('pointerdown', e => {
  if (layer?.kind === 'pop' && !layer.el.contains(e.target) && !layer.trigger.contains(e.target)) closeLayer();
}, true);

document.addEventListener('submit', e => {
  e.preventDefault();
  if (e.target.id === 'profForm') saveProfile(e.target);
  if (e.target.id === 'patForm') (async () => {
    const pid = S.patientDetail.id;
    try {
      await api.patch(`/api/patients/${pid}`, Object.fromEntries(new FormData(e.target)));
      await closeLayer(); await loadPatients({animate: false}); await openPatient(pid);
      toast('Datele pacientului au fost salvate.', 'ok');
    } catch (err) { toast(err.message, 'err'); }
  })();
});

document.addEventListener('change', e => { if (e.target.id === 'fileIn') uploadFile(e.target.files[0]); });

let searchT = 0;
$('#search').addEventListener('input', e => {
  clearTimeout(searchT);
  searchT = setTimeout(() => { S.query = e.target.value.trim(); loadPatients(); }, 120);
});

/* ------------------------------------------------------------------ */
/* Start                                                               */
/* ------------------------------------------------------------------ */
// The icon breathes in on a fresh start (once per browser session), keeps breathing
// while data loads, then flies into the brand mark in the top-left corner.
const bootDone = (() => {
  const el = $('#splash'), root = document.documentElement;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let seen = false;
  try { seen = sessionStorage.getItem('lexi-splash') === '1'; sessionStorage.setItem('lexi-splash', '1'); } catch {}
  if (!el) { root.classList.remove('booting'); return () => {}; }
  if (seen) el.classList.add('quick');
  const breathed = new Promise(r => setTimeout(r, seen || reduce ? 0 : 1500));
  let once = false;
  return async () => {
    if (once) return; once = true;
    await breathed;
    const icon = el.querySelector('.splash-icon'), mark = $('.brand .mark');
    if (!seen && !reduce && mark?.getBoundingClientRect().width && icon.animate) {
      const a = icon.getBoundingClientRect(), b = mark.getBoundingClientRect();
      // Tile is 824/1024 of the big icon and 30/32 of the header mark
      const scale = (b.width * 30 / 32) / (a.width * 824 / 1024);
      const dx = b.left + b.width / 2 - (a.left + a.width / 2);
      const dy = b.top + b.height / 2 - (a.top + a.height / 2);
      const fly = `translate(${dx}px, ${dy}px) scale(${scale})`;
      el.classList.add('leave');
      icon.animate([
        {transform: 'scale(1)', opacity: 1},
        {transform: fly, opacity: 1, offset: .78},
        {transform: fly, opacity: 0},
      ], {duration: 820, easing: 'cubic-bezier(.65,0,.35,1)', fill: 'forwards'});
    } else {
      el.classList.add('leave');
      icon.animate?.([{opacity: getComputedStyle(icon).opacity}, {opacity: 0}], {duration: 250, fill: 'forwards'});
    }
    root.classList.remove('booting');
    setTimeout(() => el.remove(), 900);
  };
})();
setTimeout(bootDone, 8000); // never keep the doctor behind the splash

(async () => {
  try { setSize(localStorage.getItem('lexi-big') === '1', false); } catch {}
  try { setTheme(localStorage.getItem('lexi-theme') === 'dark'); } catch {}
  const h = await api.init();
  (h.acts || []).forEach(a => S.acts[a.key] = a);
  $('#demoNote').hidden = api.real;
  [S.profile, S.settings] = await Promise.all([api.get('/api/profile'), api.get('/api/settings')]);
  if (S.settings.text_size) setSize(S.settings.text_size === 'big', false);
  if (S.settings.theme) setTheme(S.settings.theme === 'dark');
  await loadPatients();
  await goHome();
  bootDone();
  document.activeElement?.blur?.();
  loadUsage();
  setInterval(loadUsage, 60000);
  if (api.real && h.dev && window.EventSource) {
    const es = new EventSource('/api/dev/reload');
    es.onmessage = () => location.reload();
  }
})().finally(bootDone);
}

/* ------------------------------------------------------------------ */
/* Window resizing: sizes follow the window fluidly (see app.css), and */
/* cards that move to another row or column glide there, no snapping.  */
/* ------------------------------------------------------------------ */
(() => {
  const SEL = '.docs > *, .said > *, .visit, .prow, .tl > *';
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let last = new Map(), raf = 0, prev = 0;
  const where = el => {
    const r = el.getBoundingClientRect(), p = el.parentElement.getBoundingClientRect();
    return [r.left - p.left, r.top - p.top];
  };
  const measure = () => { last = new Map(); document.querySelectorAll(SEL).forEach(el => last.set(el, where(el))); };
  addEventListener('resize', () => {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const now = performance.now(), fresh = now - prev < 400;
      prev = now;
      if (fresh && !calm.matches) {
        document.querySelectorAll(SEL).forEach(el => {
          const a = last.get(el); if (!a) return;
          const b = where(el), dx = a[0] - b[0], dy = a[1] - b[1];
          if (Math.abs(dx) + Math.abs(dy) < 24) return;
          el.animate([{transform: `translate(${dx}px,${dy}px)`}, {transform: 'none'}],
                     {duration: 280, easing: 'cubic-bezier(.22,.8,.24,1)'});
        });
      }
      measure();
    });
  });
})();
