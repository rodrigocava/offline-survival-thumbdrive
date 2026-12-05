import {kiwixPath,language3,serviceState,serviceOf} from '../app.js';
import {bookId,splitPath,parseDatabase,sanitizeArticle,outline,browseMenu} from './library-reader.js';
const segment = value => { try { return encodeURIComponent(decodeURIComponent(value)); } catch { return encodeURIComponent(value); } };
const plain = html => new DOMParser().parseFromString(String(html || ''),'text/html').body.textContent.trim();
export async function catalog(fetcher=fetch) {
 const response=await fetcher('/kiwix/catalog/v2/entries?count=-1');
 if(!response.ok)throw new Error(`Library: ${response.status} ${response.statusText}`);
 const doc=new DOMParser().parseFromString(await response.text(),'application/xml');
 if(doc.querySelector('parsererror'))throw new Error('Library catalog could not be read.');
 return [...doc.getElementsByTagNameNS('*','entry')].map(entry=>{
  const text=name=>entry.getElementsByTagNameNS('*',name)[0]?.textContent.trim() || '';
  const links=[...entry.getElementsByTagNameNS('*','link')];
  let href=links.map(l=>kiwixPath(l.getAttribute('href'))).find(Boolean);
  const name=text('name') || (href?decodeURIComponent(href.split('/')[3]):'');
  if(!href && name)href='/kiwix/content/'+encodeURIComponent(name)+'/';
  return {title:text('title') || name,name,lang:text('language'),summary:text('summary'),href};
 }).filter(book=>book.href);
}
export async function titleSuggestions(query,books,fetcher=fetch,limit=30) {
 const out=[];let index=0;
 async function worker(){
  while(index<books.length){const book=books[index++];
   try{
    const r=await fetcher('/kiwix/suggest?'+new URLSearchParams({content:book.name,term:query,count:'4'}));if(!r.ok)continue;
    const data=await r.json(); const items=Array.isArray(data?.[1])?data[1]:Array.isArray(data)?data:data.suggestions || [];
    for(const item of items){
     if(item.kind && item.kind!=='path')continue;
     const value=typeof item==='string'?item:item.path || item.value || item.title;
     if(!value)continue;
     const href=/^(?:\/kiwix)?\/content\//.test(value)?kiwixPath(value):kiwixPath('/kiwix/content/'+encodeURIComponent(book.name)+'/'+String(value).replace(/^\//,'').split('/').map(segment).join('/'));
     if(href)out.push({title:plain(typeof item==='string'?item:item.label || item.value || item.title || value),href,book:book.title});
    }
   }catch(e){if(e.name==='AbortError')throw e;}
  }
 }
 await Promise.all(Array.from({length:Math.min(4,books.length)},worker));return out.slice(0,limit);
}
export function parseSearch(html,base='/kiwix/search') {
 const doc=new DOMParser().parseFromString(html,'text/html'),seen=new Set(),out=[];
 for(const a of doc.querySelectorAll('a[href]')){
  const href=kiwixPath(a.getAttribute('href'),base);if(!href || seen.has(href))continue;
  const title=a.textContent.trim();if(!title)continue;seen.add(href);
  const row=a.closest('li,.search-result,.result,article') || a.parentElement?.parentElement;
  const snippet=row?.querySelector('.snippet,.description,.searchresult,.search-result-snippet,.result-description,p')?.textContent || row?.textContent || '';
  out.push({title,href,snippet:snippet.replace(/\s+/g,' ').trim().replace(title,'').slice(0,500)});
 }
 return out;
}
let cleanup=()=>{},update=null;
const dec=p=>{try{return decodeURIComponent(p);}catch{return p;}};
const enc=p=>String(p||'').split('/').map(seg=>encodeURIComponent(dec(seg))).join('/');
const direct=href=>'http://127.0.0.1:8090'+href.replace(/^\/kiwix(?=\/)/,'');
export default {
 id:'library',icon:'▤',title:{en:'Library',pt:'Biblioteca',es:'Biblioteca'},wide:true,
 destroy(){cleanup();update=null;},
 update(params){update?.(params);},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es});
  let disposed=false,books=[],kitLang='',timer,searchCtl,suggestCtl,readCtl,searchTicket=0;
  const controller=new AbortController(),menus=new Map();
  cleanup=()=>{disposed=true;controller.abort();searchCtl?.abort();suggestCtl?.abort();readCtl?.abort();clearTimeout(timer);};
  const localFetch=(path,options={})=>fetch(path,{...options,signal:options.signal || controller.signal});
  const S={book:null,path:'',mode:'empty'};
  el.innerHTML=`<div class="library-layout">
  <aside class="library-side" aria-label="${tr('Library menu','Menu da biblioteca','Menú de la biblioteca')}">
   <div id="tier-books">
    <h1>${tr('Library','Biblioteca','Biblioteca')}</h1>
    <form id="library-form" role="search"><label class="sr-only" for="library-query">${tr('Search the books on this drive','Pesquisar nos livros deste pendrive','Buscar en los libros de este USB')}</label><div class="input-row"><input type="search" id="library-query" required placeholder="${tr('Search all books…','Pesquisar em todos os livros…','Buscar en todos los libros…')}"><button class="primary">${tr('Search','Pesquisar','Buscar')}</button></div></form>
    <section id="title-section" hidden><h2>${tr('Titles','Títulos','Títulos')}</h2><div id="title-results" class="library-list" aria-live="polite"></div></section>
    <section id="search-section" hidden><div class="library-list-head"><h2>${tr('Search results','Resultados','Resultados')}</h2><button type="button" id="clear-search" class="link-button">${tr('Clear','Limpar','Borrar')}</button></div><div id="library-results" class="library-list" aria-live="polite"></div></section>
    <section><h2>${tr('Books on this drive','Livros neste pendrive','Libros en este USB')}</h2><div id="books" class="library-list">${tr('Loading…','Carregando…','Cargando…')}</div></section>
   </div>
   <div id="tier-book" hidden>
    <button type="button" id="all-books" class="tier-back">← ${tr('All books','Todos os livros','Todos los libros')}</button>
    <h1 id="book-title"></h1>
    <form id="book-form" role="search"><label class="sr-only" for="book-query">${tr('Search in this book','Pesquisar neste livro','Buscar en este libro')}</label><div class="input-row"><input type="search" id="book-query" placeholder="${tr('Search in this book…','Pesquisar neste livro…','Buscar en este libro…')}"></div></form>
    <section id="book-search" hidden><div class="library-list-head"><h2>${tr('Results','Resultados','Resultados')}</h2><button type="button" id="clear-book-search" class="link-button">${tr('Clear','Limpar','Borrar')}</button></div><div id="book-results" class="library-list" aria-live="polite"></div></section>
    <section id="toc-section" hidden><h2>${tr('On this page','Nesta página','En esta página')}</h2><nav id="toc" class="library-list toc"></nav></section>
    <section id="menu-section"><h2 id="menu-title"></h2><div id="book-menu" class="library-list"></div></section>
   </div>
  </aside>
  <section id="reader" class="library-reader" aria-labelledby="article-title">
   <div class="reader-bar"><button type="button" id="close-reader" class="reader-back">☰ ${tr('Menu','Menu','Menú')}</button><h2 id="article-title">${tr('Pick a book','Escolha um livro','Elige un libro')}</h2><a id="reader-tab" class="button" target="_blank" rel="noopener" hidden>${tr('Original','Original','Original')} ↗</a></div>
   <div id="reader-empty" class="reader-empty"><p>${tr('Choose a book on the left to start reading, or search across all of them. Everything here works offline.','Escolha um livro à esquerda para começar a ler, ou pesquise em todos. Tudo aqui funciona offline.','Elige un libro a la izquierda para empezar a leer, o busca en todos. Todo funciona sin conexión.')}</p></div>
   <article id="article" class="article" tabindex="-1" hidden></article>
   <iframe id="article-frame" hidden title="${tr('Offline document','Documento offline','Documento sin conexión')}" sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox"></iframe>
  </section>
  </div>`;
  const $=s=>el.querySelector(s),layout=$('.library-layout'),emptyText=$('#reader-empty p'),menuReady=new Map();
  const link=href=>`#/library?${new URLSearchParams({book:bookId(href)||'',a:dec(splitPath(href).path)})}`;
  function item(target,{href,title,sub,onclick}){const a=document.createElement('a');a.href=href;a.onclick=e=>{if(e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();onclick();};const b=document.createElement('strong');b.textContent=title;a.append(b);if(sub){const s=document.createElement('span');s.textContent=sub;a.append(s);}target.append(a);return a;}
  const kiwixLink=(target,{href,title,sub})=>item(target,{href:link(href),title,sub,onclick:()=>go(bookId(href),splitPath(href).path)});
  function mark(){const key=S.book?S.book.id+'/'+S.path:'';for(const a of el.querySelectorAll('.library-list a[data-key]'))a.toggleAttribute('aria-current',a.dataset.key===key);for(const a of el.querySelectorAll('#books a'))a.toggleAttribute('aria-current',a.dataset.book===S.book?.id);}
  // History: every page opened is a #/library?book=…&a=… entry, so Back/Forward and reload work.
  function go(id,path='',replace=false){
   const url='#/library?'+new URLSearchParams(path?{book:id,a:dec(path)}:{book:id});
   try{replace?history.replaceState(null,'',url):history.pushState(null,'',url);}catch{}
   show(id,path);
  }
  function showReader(mode){S.mode=mode;$('#reader-empty').replaceChildren(emptyText);$('#reader-empty').hidden=mode!=='empty';$('#article').hidden=mode!=='native';$('#article-frame').hidden=mode!=='frame';if(mode!=='frame')$('#article-frame').removeAttribute('src');}
  const SANDBOX='allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox';
  // The frame always shows kiwix-serve's own origin (127.0.0.1:8090), never this app's.
  function showFile(url,app=false){showReader('frame');const f=$('#article-frame');if(app)f.setAttribute('sandbox',SANDBOX);else f.removeAttribute('sandbox');f.src=url;}
  function tier(bookOpen){$('#tier-books').hidden=bookOpen;$('#tier-book').hidden=!bookOpen;}
  async function show(id,path){
   await setup;if(disposed)return;
   const book=books.find(b=>b.id===id);
   if(!book){S.book=null;tier(false);showReader('empty');layout.classList.remove('reading');$('#article-title').textContent=tr('Pick a book','Escolha um livro','Elige un libro');$('#reader-tab').hidden=true;mark();return;}
   path=enc(path);const changed=S.book!==book;S.book=book;S.path=path;tier(true);layout.classList.add('reading');
   if(changed){$('#book-title').textContent=book.title;$('#book-query').value='';$('#book-search').hidden=true;$('#toc-section').hidden=true;loadMenu(book);}
   readCtl?.abort();const ctl=new AbortController();readCtl=ctl;
   const href=book.href.replace(/\/?$/,'/')+path;
   $('#reader-tab').href=direct(href);$('#reader-tab').hidden=false;
   if(book.zimgit && !path){ // a collection: its documents are the menu, the reader shows the collection's own page
    $('#article-title').textContent=book.title;showFile(direct(href),true);$('#toc-section').hidden=true;mark();return;}
   if(/\.(pdf|mp4|webm|ogv|mp3|ogg|png|jpe?g|gif|svg|epub)$/i.test(decodeURIComponent(path))){ // files open in the browser's own viewer
    const doc=(await menuReady.get(book.id)?.catch(()=>null))?.docs?.find(d=>d.files.some(f=>enc('files/'+f)===path));if(readCtl!==ctl)return;
    $('#article-title').textContent=doc?.title || dec(path.split('/').pop());$('#toc-section').hidden=true;
    if(matchMedia('(max-width:700px)').matches){ // phones can't show a PDF inside a page: offer the browser's viewer
     showReader('empty');$('#reader-empty').replaceChildren(Object.assign(document.createElement('a'),{className:'button primary',href:direct(href),target:'_blank',rel:'noopener',textContent:tr('Open document','Abrir documento','Abrir documento')+' ↗'}));}
    else showFile(direct(href));
    mark();focusReader();return;}
   $('#article-title').textContent=tr('Loading…','Carregando…','Cargando…');
   try{
    const r=await localFetch(href,{signal:ctl.signal});if(!r.ok)throw new Error(tr('Not found in this book','Não encontrado neste livro','No encontrado en este libro')+` (${r.status})`);
    if(!/html/.test(r.headers.get('content-type')||'')){$('#article-title').textContent=dec(path.split('/').pop()||book.title);showFile(direct(href));mark();return;}
    const doc=new DOMParser().parseFromString(await r.text(),'text/html');if(ctl.signal.aborted||disposed)return;
    const final=new URL(r.url,location.origin);
    const art=sanitizeArticle(doc,final,book,(bid,p)=>link('/kiwix/content/'+bid+'/'+p));
    if(path&&final.pathname!==new URL(href,location.origin).pathname){ /* the main page keeps the book itself as its link */ S.path=splitPath(final.pathname).path;try{history.replaceState(null,'','#/library?'+new URLSearchParams({book:book.id,a:dec(S.path)}));}catch{}}
    const isMain=!path;$('#article-title').textContent=isMain?book.title:(art.title || book.title);
    const box=$('#article');box.replaceChildren(art.node);showReader('native');box.scrollTop=0;
    const toc=outline(box);$('#toc').replaceChildren();
    for(const h of toc){const a=document.createElement('a');a.href='#';a.className='lvl'+h.level;a.textContent=h.text;a.onclick=e=>{e.preventDefault();layout.classList.add('reading');box.querySelector('#'+CSS.escape(h.id))?.scrollIntoView({block:'start'});};$('#toc').append(a);}
    $('#toc-section').hidden=isMain||toc.length<2;
    mark();focusReader();
   }catch(e){if(e.name==='AbortError'||disposed)return;$('#article-title').textContent=book.title;const box=$('#article');box.replaceChildren();const p=document.createElement('p');p.className='error';p.textContent=e.message;box.append(p);showReader('native');}
  }
  function focusReader(){if(matchMedia('(max-width:1000px)').matches)$('#reader').scrollIntoView({block:'start'});}
  // Links inside a native article stay in the reader; #anchors scroll; other sites open in a new tab.
  $('#article').addEventListener('click',e=>{
   const a=e.target.closest('a');if(!a||e.metaKey||e.ctrlKey||e.shiftKey)return;
   if(a.dataset.anchor){e.preventDefault();$('#article').querySelector('#'+CSS.escape(a.dataset.anchor))?.scrollIntoView({block:'start'});return;}
   if(a.dataset.book){e.preventDefault();go(a.dataset.book,a.dataset.path||'');}
  });
  function loadMenu(book){const p=buildMenu(book);menuReady.set(book.id,p);return p;}
  async function buildMenu(book){
   const box=$('#book-menu');box.textContent=tr('Loading…','Carregando…','Cargando…');
   $('#menu-title').textContent=book.zimgit?tr('Documents','Documentos','Documentos'):tr('Browse','Explorar','Explorar');
   try{
    let menu=menus.get(book.id);
    if(!menu){
     if(book.zimgit){const r=await localFetch(book.href.replace(/\/?$/,'/')+'database.js');menu={docs:parseDatabase(await r.text())};}
     else{const r=await localFetch(book.href);const doc=new DOMParser().parseFromString(await r.text(),'text/html');menu={groups:browseMenu(doc,new URL(r.url,location.origin),book)};}
     menus.set(book.id,menu);
    }
    if(S.book!==book||disposed)return menu;box.replaceChildren();
    const home=item(box,{href:link(book.href),title:tr('Main page','Página principal','Página principal'),onclick:()=>go(book.id,'')});home.dataset.key=book.id+'/';home.classList.add('home');
    if(menu.docs){
     if(menu.docs.length>8){const f=document.createElement('input');f.type='search';f.className='menu-filter';f.placeholder=tr(`Filter ${menu.docs.length} documents…`,`Filtrar ${menu.docs.length} documentos…`,`Filtrar ${menu.docs.length} documentos…`);f.setAttribute('aria-label',f.placeholder);box.append(f);
      f.oninput=()=>{const q=f.value.toLowerCase();for(const a of box.querySelectorAll('a.doc'))a.hidden=q&&!a.textContent.toLowerCase().includes(q);};}
     for(const d of menu.docs)for(const [i,file] of d.files.entries()){const path=enc('files/'+file);
      const a=item(box,{href:link(book.href.replace(/\/?$/,'/')+path),title:d.title+(d.files.length>1?` (${i+1}/${d.files.length})`:''),sub:[d.author,d.desc].filter(Boolean).join(' · '),onclick:()=>go(book.id,path)});a.dataset.key=book.id+'/'+path;a.classList.add('doc');}
    }else{
     for(const g of menu.groups){
      const wrap=g.title?document.createElement('details'):box;if(g.title){const s=document.createElement('summary');s.textContent=g.title;wrap.append(s);box.append(wrap);}
      for(const l of g.links){const a=item(wrap,{href:link('/kiwix/content/'+book.id+'/'+l.path),title:l.text,onclick:()=>go(book.id,l.path)});a.dataset.key=book.id+'/'+enc(l.path);}
     }
    }
    mark();return menu;
   }catch(e){if(e.name!=='AbortError'&&!disposed)box.textContent=e.message;return null;}
  }
  function links(target,items){target.replaceChildren();for(const i of items){const a=kiwixLink(target,{href:i.href,title:i.title,sub:i.snippet || i.book || ''});a.dataset.key=bookId(i.href)+'/'+enc(splitPath(i.href).path);}mark();}
  $('#close-reader').onclick=()=>{layout.classList.remove('reading');};
  $('#all-books').onclick=()=>{try{history.pushState(null,'','#/library');}catch{}show('', '');};
  $('#clear-search').onclick=()=>{$('#library-query').value='';$('#search-section').hidden=true;$('#title-section').hidden=true;searchCtl?.abort();suggestCtl?.abort();};
  $('#clear-book-search').onclick=()=>{$('#book-query').value='';$('#book-search').hidden=true;};
  // While kiwix is still starting the catalog fails: say so and try again until it answers.
  const loadBooks=()=>Promise.allSettled([catalog(localFetch),ctx.status(true)]).then(results=>{
   if(disposed)return;
   if(results[1].status==='fulfilled')kitLang=language3(results[1].value.config?.lang);
   if(results[0].status==='rejected'){
    if(results[1].status==='fulfilled'&&serviceState(serviceOf(results[1].value,'library'))==='loading'){
     $('#books').textContent=tr('The library is still starting from the drive. The books appear here by themselves in a moment…','A biblioteca ainda está iniciando a partir do pendrive. Os livros aparecem aqui sozinhos em instantes…','La biblioteca todavía se está iniciando desde la unidad. Los libros aparecerán aquí solos en un momento…');
     return new Promise(r=>setTimeout(r,3000)).then(()=>disposed?null:loadBooks());
    }
    $('#books').textContent=results[0].reason.message;return;}
   books=results[0].value.map(b=>({...b,id:bookId(b.href),zimgit:/^zimgit-/.test(b.name)}));$('#books').replaceChildren();
   for(const book of books){const a=item($('#books'),{href:'#/library?'+new URLSearchParams({book:book.id}),title:book.title,sub:[book.lang,plain(book.summary)].filter(Boolean).join(' · '),onclick:()=>go(book.id,'')});a.dataset.book=book.id;}
   if(!books.length)$('#books').textContent=tr('No books installed. Open Drive to update your kit.','Nenhum livro instalado. Abra Pendrive para atualizar o kit.','No hay libros instalados. Abre USB para actualizar el kit.');
  });
  const setup=loadBooks();
  async function suggest(q){
   suggestCtl?.abort();const ctl=new AbortController();suggestCtl=ctl;
   await setup;if(disposed||ctl.signal.aborted)return;
   try{const items=await titleSuggestions(q,books,(path)=>localFetch(path,{signal:ctl.signal}));if(disposed||ctl.signal.aborted||$('#library-query').value.trim()!==q)return;
    $('#title-section').hidden=!items.length;links($('#title-results'),items);
   }catch(e){if(e.name!=='AbortError'&&!disposed)$('#title-results').textContent=e.message;}
  }
  $('#library-query').oninput=()=>{clearTimeout(timer);suggestCtl?.abort();const q=$('#library-query').value.trim();if(q.length<2){$('#title-section').hidden=true;return;}timer=setTimeout(()=>suggest(q),250);};
  async function search(q,params,target,section){
   const ticket=++searchTicket;searchCtl?.abort();const ctl=new AbortController();searchCtl=ctl;
   section.hidden=false;target.textContent=tr('Searching…','Pesquisando…','Buscando…');
   await setup;if(disposed||ctl.signal.aborted)return;
   try{const response=await localFetch('/kiwix/search?'+params,{signal:ctl.signal});if(!response.ok)throw new Error(tr('Library unavailable','Biblioteca indisponível','Biblioteca no disponible')+` (${response.status})`);
    const items=parseSearch(await response.text());if(disposed||ticket!==searchTicket)return;
    links(target,items);if(!items.length)target.textContent=tr('No results. Try fewer or different words.','Sem resultados. Tente menos palavras ou outras.','Sin resultados. Prueba con menos palabras u otras.');
   }catch(e){if(!disposed&&ticket===searchTicket&&e.name!=='AbortError')target.textContent=e.message;}
  }
  $('#library-form').onsubmit=e=>{e.preventDefault();const q=$('#library-query').value.trim();if(!q)return;const params=new URLSearchParams({pattern:q});if(kitLang)params.set('books.filter.lang',kitLang);suggest(q);search(q,params,$('#library-results'),$('#search-section'));};
  $('#book-form').onsubmit=e=>{e.preventDefault();const q=$('#book-query').value.trim();if(!q||!S.book)return;search(q,new URLSearchParams({pattern:q,content:S.book.id}),$('#book-results'),$('#book-search'));};
  update=params=>{const old=params.get('open');if(old){const h=kiwixPath(old);if(h)return show(bookId(h),splitPath(h).path);}show(params.get('book')||'',params.get('a')||'');};
  update(ctx.params);
  await setup;
 }
};
