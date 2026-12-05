// Library reader helpers: book ids, zimgit document lists, and turning a kiwix page into safe,
// app-styled HTML. Pages are fetched through the same-origin /kiwix proxy and shown in the app
// itself (no frame), so every script, handler and remote resource is removed first.

// '/kiwix/content/wikipedia_pt_all_maxi_2026-05/Água' → 'wikipedia_pt_all_maxi_2026-05'
export function bookId(href) {
 const m = String(href || '').match(/^(?:https?:\/\/[^/]+)?(?:\/kiwix)?\/content\/([^/?#]+)/);
 return m ? m[1] : '';
}

// → {book, path}: path is what follows the book id, still URL-encoded, without query or hash.
export function splitPath(href) {
 const m = String(href || '').match(/^(?:https?:\/\/[^/]+)?(?:\/kiwix)?\/content\/([^/?#]+)\/?([^?#]*)/);
 return m ? {book: m[1], path: m[2]} : {book: '', path: ''};
}

// zimgit books ship `var DATABASE = [ {'_id': '00000', 'ti': '…', 'dsc': '…', 'aut': '…', 'fp': ['a.pdf']}, … ]`,
// written by Python's repr(): strings use '…', or "…" when they contain a single quote.
const STR = String.raw`'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"`;
const unescape = s => s.replace(/\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|.)/g, (_, c) =>
 c[0] === 'x' || c[0] === 'u' ? String.fromCharCode(parseInt(c.slice(1), 16)) : ({n: '\n', t: '\t'}[c] ?? c));
export function parseDatabase(text) {
 const out = [];
 for (const obj of String(text || '').match(/\{[^{}]*\}/g) || []) {
  const field = key => { const m = obj.match(new RegExp(`'${key}'\\s*:\\s*(?:${STR})`)); return m ? unescape(m[1] ?? m[2] ?? '') : ''; };
  const list = obj.match(/'fp'\s*:\s*\[([^\]]*)\]/);
  const files = list ? [...list[1].matchAll(new RegExp(STR, 'g'))].map(m => unescape(m[1] ?? m[2] ?? '')) : [];
  const title = field('ti');
  if (title && files.length) out.push({title, desc: field('dsc').trim(), author: field('aut').trim(), files});
 }
 return out;
}

const DROP = 'script,style,link,meta,base,iframe,frame,frameset,object,embed,applet,form,input,button,select,textarea,noscript,template,portal,foreignObject,animate,set,audio[autoplay],video[autoplay],.mw-editsection,#contentSub,.mw-jump-link,.noprint,#siteNotice';
const URL_ATTRS = ['href', 'src', 'poster', 'data', 'action', 'formaction', 'xlink:href', 'background', 'cite'];

// Returns {title, node}: a detached <div> holding the page's main content, safe to insert.
// hrefFor(bookId, path) builds the app link for a page inside a book.
export function sanitizeArticle(doc, base, book, hrefFor) {
 const title = (doc.querySelector('h1')?.textContent || doc.title || '').trim();
 const root = doc.querySelector('#mw-content-text') || doc.querySelector('main') || doc.body || doc.documentElement;
 for (const el of root.querySelectorAll(DROP)) el.remove();
 for (const el of [root, ...root.querySelectorAll('*')]) {
  for (const attr of [...el.attributes]) {
   const name = attr.name.toLowerCase(), value = attr.value.trim();
   if (name.startsWith('on') || name === 'srcdoc' || name === 'style' && /url\s*\(|expression/i.test(value)) { el.removeAttribute(attr.name); continue; }
   if (URL_ATTRS.includes(name) && /^(?:javascript|vbscript|data:text\/html)/i.test(value.replace(/\s+/g, ''))) el.removeAttribute(attr.name);
  }
  if (el.hasAttribute('srcset')) el.setAttribute('srcset', el.getAttribute('srcset').split(',').map(part => {
   const [u, ...rest] = part.trim().split(/\s+/); return [local(u, base), ...rest].join(' ');
  }).filter(v => !v.startsWith('about:')).join(', '));
  for (const name of ['src', 'poster']) if (el.hasAttribute(name)) el.setAttribute(name, local(el.getAttribute(name), base));
 }
 for (const a of root.querySelectorAll('a[href]')) {
  const raw = a.getAttribute('href');
  if (raw.startsWith('#')) { a.dataset.anchor = decodeURIComponent(raw.slice(1)); continue; }
  let url; try { url = new URL(raw, base); } catch { a.removeAttribute('href'); continue; }
  const p = splitPath(url.origin === location.origin ? url.pathname : '');
  if (url.origin === location.origin && p.book) {
   a.dataset.book = p.book; a.dataset.path = p.path; a.href = hrefFor(p.book, p.path);
   if (url.hash) a.dataset.hash = url.hash.slice(1);
  } else if (/^https?:$/.test(url.protocol)) { a.target = '_blank'; a.rel = 'noopener noreferrer'; a.classList.add('external'); }
  else a.removeAttribute('href');
 }
 const node = document.createElement('div');
 node.className = 'article-body';
 node.append(document.importNode(root, true));
 return {title, node};
}

// Images and media: only from this drive (via /kiwix). Anything remote is dropped – it can't load offline.
function local(value, base) {
 try {
  const url = new URL(value, base);
  return url.origin === location.origin && url.pathname.startsWith('/kiwix/') ? url.pathname + url.search : 'about:blank';
 } catch { return 'about:blank'; }
}

// Headings of the article shown in the reader → [{id, text, level}]
export function outline(box) {
 const out = [];
 let n = 0;
 for (const h of box.querySelectorAll('h2, h3')) {
  const text = h.textContent.replace(/\s+/g, ' ').trim();
  if (!text) continue;
  if (!h.id) h.id = 'section-' + (++n);
  out.push({id: h.id, text, level: h.tagName === 'H2' ? 2 : 3});
 }
 return out;
}

// A book's own menu, from its main page: one group per heading with that section's links
// (Wikipedia: Arte, Geografia, História…), or one flat list when the page has no headings.
export function browseMenu(doc, base, book, max = 400) {
 const root = doc.querySelector('#mw-content-text') || doc.querySelector('main') || doc.body;
 if (!root) return [];
 const seen = new Set(), groups = [];
 const linksIn = (nodes) => {
  const out = [];
  for (const node of nodes) for (const a of node.matches?.('a[href]') ? [node] : node.querySelectorAll?.('a[href]') || []) {
   let url; try { url = new URL(a.getAttribute('href'), base); } catch { continue; }
   const p = splitPath(url.origin === location.origin ? url.pathname : '');
   const text = a.textContent.replace(/\s+/g, ' ').trim();
   if (p.book !== book.id || !p.path || !text || text.length > 120 || seen.has(p.path)) continue;
   seen.add(p.path); out.push({path: p.path, text});
  }
  return out;
 };
 const headings = [...root.querySelectorAll('h2')];
 for (const [i, h] of headings.entries()) {
  // The section is everything from this heading (or its wrapper) up to the next h2.
  const start = h.closest('.mw-heading') || h, nodes = [];
  let el = start.nextElementSibling;
  while (el && !(el.matches('h2') || el.querySelector?.('h2'))) { nodes.push(el); el = el.nextElementSibling; }
  if (!nodes.length && h.closest('section')) nodes.push(...[...h.closest('section').children].filter(c => c !== start));
  const links = linksIn(nodes);
  if (links.length) groups.push({title: h.textContent.replace(/\s+/g, ' ').trim(), links: links.slice(0, 80)});
 }
 const rest = linksIn([root]);
 if (!groups.length) return rest.length ? [{title: '', links: rest.slice(0, max)}] : [];
 return groups;
}
