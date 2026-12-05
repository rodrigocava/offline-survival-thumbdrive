// Tips: quick emergency guides, preparation checklists and upkeep advice, from /data/guides.json
// (app/data/guides.json – the same content the printed paper kit uses). Checklist ticks stay in this browser.
import { esc, storage } from '../app.js';
import { openPrintKit } from './printkit.js';

const GROUPS = [
  ['now', { en: 'In an emergency', pt: 'Em uma emergência', es: 'En una emergencia' }],
  ['prepare', { en: 'Prepare', pt: 'Prepare-se', es: 'Prepárese' }],
  ['keep', { en: 'Keep it working', pt: 'Mantenha funcionando', es: 'Manténgalo funcionando' }],
];
let guides;
export async function loadGuides() {
  if (!guides) guides = fetch('/data/guides.json', { cache: 'no-store' }).then(r => { if (!r.ok) throw new Error(`guides: ${r.status}`); return r.json(); })
    .catch(e => { guides = null; throw e; });
  return guides;
}

export default {
  id: 'tips', icon: '💡', title: { en: 'Tips', pt: 'Dicas', es: 'Consejos' }, wide: true,
  async render(el, ctx) {
    const t = ctx.t, L = v => (v && (v[ctx.lang] || v.en)) || '';
    const tr = (en, pt, es) => t({ en, pt, es });
    let data;
    try { data = await loadGuides(); }
    catch (e) { el.innerHTML = `<h1>${esc(tr('Tips', 'Dicas', 'Consejos'))}</h1><p class="error">${esc(e.message)}</p>`; return; }
    const ticks = storage.get('prep', {});
    const params = ctx.params || new URLSearchParams();
    let group = params.get('g') || (params.get('s') && data.sections.find(s => s.id === params.get('s'))?.group) || 'now';
    el.innerHTML = `<div class="page-heading"><h1>${esc(tr('Tips', 'Dicas', 'Consejos'))}</h1>
      <button type="button" class="primary" id="print-kit">🖨 ${esc(tr('Print the paper kit', 'Imprimir o kit em papel', 'Imprimir el kit en papel'))}</button></div>
      <p class="muted tips-intro">${esc(tr('Short guides for an emergency, checklists to get ready, and how to keep this kit working. Everything here is also in the printed paper kit, which works without power.',
        'Guias curtos para uma emergência, listas para se preparar e como manter este kit funcionando. Tudo aqui também está no kit em papel, que funciona sem energia.',
        'Guías cortas para una emergencia, listas para prepararse y cómo mantener este kit funcionando. Todo esto también está en el kit en papel, que funciona sin electricidad.'))}</p>
      <div class="tips-bar"><div class="vault-tabs" role="tablist"></div><input type="search" class="vault-search" id="tips-filter"></div>
      <nav class="tips-index" aria-label="${esc(tr('Sections', 'Seções', 'Secciones'))}"></nav><div class="tips-grid"></div>`;
    const tabs = el.querySelector('.vault-tabs'), grid = el.querySelector('.tips-grid'), index = el.querySelector('.tips-index');
    const filter = el.querySelector('#tips-filter');
    filter.placeholder = tr('Search the tips…', 'Pesquisar nas dicas…', 'Buscar en los consejos…'); filter.setAttribute('aria-label', filter.placeholder);
    el.querySelector('#print-kit').onclick = () => openPrintKit(ctx);
    for (const [id, label] of GROUPS) {
      const b = document.createElement('button'); b.type = 'button'; b.role = 'tab'; b.textContent = t(label); b.dataset.group = id;
      b.onclick = () => { group = id; filter.value = ''; draw(); };
      tabs.append(b);
    }
    function sectionHTML(s) {
      const items = s.items.map(i => {
        const note = i.note ? `<small class="muted">${esc(L(i.note))}</small>` : '';
        if (s.kind === 'list') {
          const key = s.id + '/' + i.id;
          return `<li><label class="check-item"><input type="checkbox" data-key="${esc(key)}"${ticks[key] ? ' checked' : ''}><span>${esc(L(i.text))}${note ? '<br>' + note : ''}</span></label></li>`;
        }
        return `<li>${esc(L(i.text))}${note ? '<br>' + note : ''}</li>`;
      }).join('');
      const done = s.kind === 'list' ? s.items.filter(i => ticks[s.id + '/' + i.id]).length : 0;
      const count = s.kind === 'list' ? `<span class="pill ${done === s.items.length ? 'up' : ''}" data-count="${s.id}">${done}/${s.items.length}</span>` : '';
      const tag = s.kind === 'guide' ? 'ol' : 'ul';
      return `<article class="card tip-card tip-${s.kind}" id="tip-${esc(s.id)}" tabindex="-1">
        <div class="tip-head"><h2><span aria-hidden="true">${esc(s.icon)}</span> ${esc(L(s.title))}</h2>${count}</div>
        <p class="muted">${esc(L(s.intro))}</p>
        <${tag} class="${s.kind === 'list' ? 'checklist' : 'tip-steps'}">${items}</${tag}>
        ${s.warning ? `<p class="tip-warning">⚠️ ${esc(L(s.warning))}</p>` : ''}</article>`;
    }
    function draw(focus) {
      const q = filter.value.trim().toLowerCase();
      for (const b of tabs.children) b.setAttribute('aria-selected', String(!q && b.dataset.group === group));
      const shown = data.sections.filter(s => q ? JSON.stringify([L(s.title), L(s.intro), s.items.map(i => L(i.text))]).toLowerCase().includes(q) : s.group === group);
      index.innerHTML = shown.map(s => `<a href="#/tips?s=${esc(s.id)}" data-id="${esc(s.id)}">${esc(s.icon)} ${esc(L(s.title))}</a>`).join('');
      grid.innerHTML = shown.length ? shown.map(sectionHTML).join('') : `<p class="vault-empty">—</p>`;
      if (focus) { const target = el.querySelector('#tip-' + CSS.escape(focus)); if (target) { target.classList.add('flash'); target.scrollIntoView({ block: 'start' }); target.focus({ preventScroll: true }); } }
    }
    index.onclick = e => {
      const a = e.target.closest('a[data-id]'); if (!a) return;
      e.preventDefault(); const target = el.querySelector('#tip-' + CSS.escape(a.dataset.id));
      target?.scrollIntoView({ block: 'start', behavior: 'smooth' }); target?.focus({ preventScroll: true });
    };
    grid.onchange = e => {
      const box = e.target.closest('input[data-key]'); if (!box) return;
      if (box.checked) ticks[box.dataset.key] = 1; else delete ticks[box.dataset.key];
      storage.set('prep', ticks);
      const id = box.dataset.key.split('/')[0], s = data.sections.find(x => x.id === id);
      const pill = el.querySelector(`[data-count="${CSS.escape(id)}"]`);
      if (pill && s) { const done = s.items.filter(i => ticks[s.id + '/' + i.id]).length; pill.textContent = `${done}/${s.items.length}`; pill.classList.toggle('up', done === s.items.length); }
    };
    let timer; filter.oninput = () => { clearTimeout(timer); timer = setTimeout(() => draw(), 150); };
    draw(params.get('s'));
  },
};
