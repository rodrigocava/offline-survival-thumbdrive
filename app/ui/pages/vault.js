const words = {
  en: {
    title: 'Personal vault', create: 'Create vault', unlock: 'Unlock', lock: 'Lock', pass: 'Passphrase',
    repeat: 'Repeat passphrase', warning: 'If you forget this passphrase, your files and contacts are lost. There is no recovery.',
    minimum: 'Use at least 8 characters.', mismatch: 'The passphrases do not match.',
    auto: 'Locked automatically after 15 min without vault requests.', locked: 'Vault locked.',
    files: 'Files', contacts: 'Contacts', drop: 'Drop files here or choose files', choose: 'Choose files',
    document: 'Documents', photo: 'Photos', other: 'Other', cards: 'Cards', all: 'All kinds',
    kind: 'Upload as', filter: 'Filter by kind', empty: 'No files yet.', open: 'Open', download: 'Download',
    delete: 'Delete', confirm: 'Delete this file permanently?', upload: 'Uploading', cancel: 'Cancel',
    limit: 'Each file can be up to 200 MB.', importing: 'Importing contacts…', import: 'Import .vcf',
    exportHelp: 'Export contacts as a vCard (.vcf), then import the file here. iPhone: in Contacts, touch and hold a list, choose Export, select fields and save to Files. Android: in Contacts, use Fix & manage / Organize → Export to file. Google Contacts on a computer: select contacts → Export → vCard.',
    name: 'Name', phone: 'Phone', relation: 'Relation', note: 'Note', save: 'Save changes', saved: 'Saved.',
    noContacts: 'No contacts yet.', added: 'Contacts imported:', loading: 'Loading…', retry: 'Retry',
    noKit: 'Open a configured Survival Drive to use the vault.', error: 'The request failed.',
    wrong: 'Incorrect passphrase.', tooLarge: 'This file exceeds 200 MB.', noActivity: 'Locked automatically after 15 min.',
  },
  pt: {
    title: 'Cofre pessoal', create: 'Criar cofre', unlock: 'Desbloquear', lock: 'Bloquear', pass: 'Frase-senha',
    repeat: 'Repita a frase-senha', warning: 'Se você esquecer esta frase-senha, seus arquivos e contatos serão perdidos. Não há recuperação.',
    minimum: 'Use pelo menos 8 caracteres.', mismatch: 'As frases-senha não coincidem.',
    auto: 'Bloqueado automaticamente após 15 min sem solicitações ao cofre.', locked: 'Cofre bloqueado.',
    files: 'Arquivos', contacts: 'Contatos', drop: 'Arraste arquivos aqui ou escolha arquivos', choose: 'Escolher arquivos',
    document: 'Documentos', photo: 'Fotos', other: 'Outros', cards: 'Cartões', all: 'Todos os tipos',
    kind: 'Enviar como', filter: 'Filtrar por tipo', empty: 'Nenhum arquivo ainda.', open: 'Abrir', download: 'Baixar',
    delete: 'Excluir', confirm: 'Excluir este arquivo permanentemente?', upload: 'Enviando', cancel: 'Cancelar',
    limit: 'Cada arquivo pode ter até 200 MB.', importing: 'Importando contatos…', import: 'Importar .vcf',
    exportHelp: 'Exporte os contatos como vCard (.vcf) e importe o arquivo aqui. iPhone: em Contatos, mantenha uma lista pressionada, escolha Exportar, selecione os campos e salve em Arquivos. Android: em Contatos, use Corrigir e gerenciar / Organizar → Exportar para arquivo. Contatos do Google no computador: selecione os contatos → Exportar → vCard.',
    name: 'Nome', phone: 'Telefone', relation: 'Relação', note: 'Observação', save: 'Salvar alterações', saved: 'Salvo.',
    noContacts: 'Nenhum contato ainda.', added: 'Contatos importados:', loading: 'Carregando…', retry: 'Tentar novamente',
    noKit: 'Abra um Survival Drive configurado para usar o cofre.', error: 'A solicitação falhou.',
    wrong: 'Frase-senha incorreta.', tooLarge: 'Este arquivo excede 200 MB.', noActivity: 'Bloqueado automaticamente após 15 min.',
  },
  es: {
    title: 'Bóveda personal', create: 'Crear bóveda', unlock: 'Desbloquear', lock: 'Bloquear', pass: 'Frase de contraseña',
    repeat: 'Repita la frase de contraseña', warning: 'Si olvida esta frase de contraseña, perderá sus archivos y contactos. No hay recuperación.',
    minimum: 'Use al menos 8 caracteres.', mismatch: 'Las frases de contraseña no coinciden.',
    auto: 'Se bloquea automáticamente tras 15 min sin solicitudes a la bóveda.', locked: 'Bóveda bloqueada.',
    files: 'Archivos', contacts: 'Contactos', drop: 'Arrastre archivos aquí o elija archivos', choose: 'Elegir archivos',
    document: 'Documentos', photo: 'Fotos', other: 'Otros', cards: 'Tarjetas', all: 'Todos los tipos',
    kind: 'Subir como', filter: 'Filtrar por tipo', empty: 'Aún no hay archivos.', open: 'Abrir', download: 'Descargar',
    delete: 'Eliminar', confirm: '¿Eliminar este archivo permanentemente?', upload: 'Subiendo', cancel: 'Cancelar',
    limit: 'Cada archivo puede tener hasta 200 MB.', importing: 'Importando contactos…', import: 'Importar .vcf',
    exportHelp: 'Exporte los contactos como vCard (.vcf) e importe el archivo aquí. iPhone: en Contactos, mantenga pulsada una lista, elija Exportar, seleccione los campos y guarde en Archivos. Android: en Contactos, use Corregir y gestionar / Organizar → Exportar a archivo. Contactos de Google en el ordenador: seleccione los contactos → Exportar → vCard.',
    name: 'Nombre', phone: 'Teléfono', relation: 'Relación', note: 'Nota', save: 'Guardar cambios', saved: 'Guardado.',
    noContacts: 'Aún no hay contactos.', added: 'Contactos importados:', loading: 'Cargando…', retry: 'Reintentar',
    noKit: 'Abra un Survival Drive configurado para usar la bóveda.', error: 'La solicitud falló.',
    wrong: 'Frase de contraseña incorrecta.', tooLarge: 'Este archivo supera los 200 MB.', noActivity: 'Bloqueada automáticamente tras 15 min.',
  },
};

let dispose = () => {};
export default {
  id: 'vault', icon: '🔒', title: { en: 'Vault', pt: 'Cofre', es: 'Bóveda' },
  async render(el, ctx) {
    dispose();
    const t = words[ctx.lang] || words.en;
    let alive = true, unlocked = false, exists = false, tab = 'files', filter = '';
    let timer, generation = 0, xhr, uploading = false;
    const controllers = new Set(), urls = new Map();
    const cleanupURLs = () => { for (const url of urls.values()) URL.revokeObjectURL(url); urls.clear(); };
    const abortRequests = () => { for (const controller of controllers) controller.abort(); controllers.clear(); if (xhr) xhr.abort(); };
    dispose = () => {
      alive = false; generation++; clearTimeout(timer); abortRequests(); cleanupURLs(); el.replaceChildren();
    };
    const node = (tag, text, attrs = {}) => {
      const n = document.createElement(tag);
      if (text !== undefined) n.textContent = text;
      for (const [key, value] of Object.entries(attrs)) n.setAttribute(key, value);
      return n;
    };
    const button = (text, fn) => {
      const b = node('button', text, { type: 'button' }); b.onclick = () => run(fn); return b;
    };
    el.innerHTML = `<style>
      .vault-page{max-width:960px;margin:auto;padding:1rem}.vault-page h2{margin-top:0}
      .vault-row{display:flex;align-items:center;gap:.65rem;flex-wrap:wrap;margin:.8rem 0}
      .vault-page input,.vault-page textarea,.vault-page select,.vault-page button,.vault-page a{font:inherit}
      .vault-page button,.vault-page select,.vault-page input,.vault-page textarea{padding:.55rem;border:1px solid currentColor;border-radius:.4rem;background:transparent;color:inherit}
      .vault-page button,.vault-page a{cursor:pointer}.vault-page input,.vault-page textarea{box-sizing:border-box;max-width:100%}
      .vault-page form label{display:block;margin:.8rem 0}.vault-page form input{display:block;width:100%;max-width:32rem;margin-top:.3rem}
      .vault-warning{padding:1rem;border:2px solid #c87620;border-radius:.5rem}.vault-muted{opacity:.8}
      .vault-drop{padding:1.5rem;border:2px dashed currentColor;border-radius:.5rem;text-align:center}
      .vault-drop.drag{outline:3px solid #4285e8}.vault-item,.vault-contact{padding:1rem 0;border-bottom:1px solid #8886}
      .vault-item{display:flex;gap:1rem;align-items:center;flex-wrap:wrap}.vault-item img{width:96px;height:80px;object-fit:contain}
      .vault-details{flex:1;min-width:12rem;overflow-wrap:anywhere}.vault-error{color:#c43535;white-space:pre-wrap}
      .vault-contact label{display:block;margin:.5rem 0}.vault-contact input,.vault-contact textarea{display:block;width:100%}
      .vault-page progress{width:min(100%,28rem)}.vault-page [aria-selected=true]{font-weight:bold;text-decoration:underline}
    </style><section class="vault-page"><h2></h2><p class="vault-error" role="alert"></p><p class="vault-notice" role="status"></p><div class="vault-content"></div></section>`;
    el.querySelector('h2').textContent = t.title;
    const content = el.querySelector('.vault-content'), error = el.querySelector('.vault-error'), notice = el.querySelector('.vault-notice');
    const fail = e => { if (alive && e.name !== 'AbortError') error.textContent = e.message || t.error; };
    async function run(fn) { error.textContent = ''; try { await fn(); } catch (e) { fail(e); } }
    function activity() {
      clearTimeout(timer);
      if (unlocked && alive) timer = setTimeout(() => run(checkStatus), 15 * 60 * 1000 + 500);
    }
    function locked(automatic = false) {
      unlocked = false; generation++; clearTimeout(timer); abortRequests(); cleanupURLs();
      notice.textContent = automatic ? t.noActivity : t.locked;
      drawGate();
    }
    function responseError(status, data) {
      if (status === 423) { locked(true); return new Error(t.locked); }
      if (status === 403) return new Error(t.wrong);
      if (data.error === 'no kit') return new Error(t.noKit);
      return new Error(data.error || t.error);
    }
    async function request(path, body, raw = false, blob = false) {
      const controller = new AbortController(); controllers.add(controller);
      try {
        const options = { signal: controller.signal, cache: 'no-store' };
        if (body !== undefined) {
          options.method = 'POST'; options.body = raw ? body : JSON.stringify(body);
          options.headers = { 'Content-Type': raw ? 'application/octet-stream' : 'application/json' };
        }
        const res = await fetch('/api/vault/' + path, options);
        if (!res.ok) { let data = {}; try { data = await res.json(); } catch {} throw responseError(res.status, data); }
        const result = blob ? await res.blob() : await res.json();
        activity(); return result;
      } finally { controllers.delete(controller); }
    }
    async function checkStatus() {
      let status;
      try { status = await request('status'); }
      catch (e) {
        if (alive && !unlocked) content.replaceChildren(button(t.retry, checkStatus));
        throw e;
      }
      if (!alive) return;
      exists = status.exists;
      if (!status.unlocked) { locked(unlocked); return; }
      unlocked = true; activity(); await drawUnlocked();
    }
    function drawGate() {
      if (!alive) return;
      content.replaceChildren();
      const form = node('form');
      if (!exists) form.append(node('p', t.warning, { class: 'vault-warning' }));
      const pass = node('input', undefined, { type: 'password', required: '', minlength: '8', autocomplete: exists ? 'current-password' : 'new-password' });
      const label = node('label', t.pass); label.append(pass); form.append(label);
      let repeat;
      if (!exists) {
        form.append(node('p', t.minimum));
        repeat = node('input', undefined, { type: 'password', required: '', minlength: '8', autocomplete: 'new-password' });
        const label2 = node('label', t.repeat); label2.append(repeat); form.append(label2);
      }
      const submit = node('button', exists ? t.unlock : t.create, { type: 'submit' }); form.append(submit);
      form.onsubmit = e => {
        e.preventDefault();
        run(async () => {
          if (repeat && pass.value !== repeat.value) throw new Error(t.mismatch);
          submit.disabled = true;
          try {
            await request(exists ? 'unlock' : 'create', { passphrase: pass.value });
            if (!alive) return;
            exists = unlocked = true; notice.textContent = ''; activity(); await drawUnlocked();
          } finally { pass.value = ''; if (repeat) repeat.value = ''; submit.disabled = false; }
        });
      };
      content.append(form, node('p', t.auto, { class: 'vault-muted' }));
    }
    async function drawUnlocked() {
      if (!alive || !unlocked) return;
      const gen = ++generation;
      content.replaceChildren();
      const top = node('div', undefined, { class: 'vault-row' });
      top.append(node('span', t.auto), button(t.lock, async () => { await request('lock', {}); if (alive) locked(); }));
      const tabs = node('div', undefined, { class: 'vault-row' });
      for (const id of ['files', 'contacts']) {
        const b = button(t[id], async () => { if (uploading) return; tab = id; await drawUnlocked(); });
        b.setAttribute('aria-pressed', String(tab === id)); tabs.append(b);
      }
      const panel = node('div'); content.append(top, tabs, panel);
      panel.append(node('p', t.loading));
      if (tab === 'files') {
        const data = await request('items');
        if (alive && gen === generation) drawFiles(panel, data.items, gen);
      } else {
        const data = await request('contacts');
        if (alive && gen === generation) drawContacts(panel, data.contacts);
      }
    }
    function drawFiles(panel, items, gen) {
      panel.replaceChildren();
      const kind = node('select', undefined, { 'aria-label': t.kind });
      for (const k of ['document', 'photo', 'other', 'cards']) kind.append(node('option', t[k], { value: k }));
      const kindLabel = node('label', t.kind + ' '); kindLabel.append(kind);
      const picker = node('input', undefined, { type: 'file', multiple: '', 'aria-label': t.choose });
      const drop = node('div', t.drop, { class: 'vault-drop' }); drop.append(node('br'), picker);
      const progress = node('progress', undefined, { max: '100', value: '0' }); progress.hidden = true;
      const progressText = node('span', '', { role: 'status' });
      const cancel = button(t.cancel, () => { if (xhr) xhr.abort(); }); cancel.hidden = true;
      const uploadRow = node('div', undefined, { class: 'vault-row' }); uploadRow.append(progress, progressText, cancel);
      panel.append(kindLabel, drop, node('p', t.limit), uploadRow);
      async function uploads(files) {
        if (uploading || !alive) return;
        uploading = true; picker.disabled = kind.disabled = true; progress.hidden = cancel.hidden = false;
        const uploadKind = kind.value;
        try {
          for (const file of files) {
            if (!alive || !unlocked) return;
            if (file.size > 200 * 1024 * 1024) throw new Error(t.tooLarge);
            progress.value = 0; progressText.textContent = `${t.upload}: ${file.name} — 0%`;
            await new Promise((resolve, reject) => {
              const req = xhr = new XMLHttpRequest();
              req.open('POST', '/api/vault/upload?' + new URLSearchParams({ name: file.name, kind: uploadKind, mime: file.type || 'application/octet-stream' }));
              req.setRequestHeader('Content-Type', 'application/octet-stream');
              req.upload.onprogress = event => {
                if (event.lengthComputable && alive) {
                  const p = Math.round(event.loaded * 100 / event.total); progress.value = p;
                  progressText.textContent = `${t.upload}: ${file.name} — ${p}%`;
                }
              };
              req.onload = () => {
                xhr = undefined;
                if (req.status >= 200 && req.status < 300) { activity(); resolve(); }
                else { let data = {}; try { data = JSON.parse(req.responseText); } catch {} reject(responseError(req.status, data)); }
              };
              req.onerror = () => { xhr = undefined; reject(new Error(t.error)); };
              req.onabort = () => { xhr = undefined; reject(new DOMException('Aborted', 'AbortError')); };
              req.send(file);
            });
          }
        } finally {
          uploading = false; picker.disabled = kind.disabled = false; progress.hidden = cancel.hidden = true;
          if (alive && unlocked) await drawUnlocked();
        }
      }
      picker.onchange = () => run(() => uploads([...picker.files]));
      drop.ondragover = event => { event.preventDefault(); drop.classList.add('drag'); };
      drop.ondragleave = () => drop.classList.remove('drag');
      drop.ondrop = event => { event.preventDefault(); drop.classList.remove('drag'); run(() => uploads([...event.dataTransfer.files])); };
      const select = node('select', undefined, { 'aria-label': t.filter }); select.append(node('option', t.all, { value: '' }));
      for (const k of ['document', 'photo', 'other', 'cards']) select.append(node('option', t[k], { value: k }));
      select.value = filter;
      const filterLabel = node('label', t.filter + ' '); filterLabel.append(select); panel.append(filterLabel);
      const list = node('div'); panel.append(list);
      const drawList = () => {
        list.replaceChildren();
        const visible = items.filter(item => !filter || item.kind === filter);
        if (!visible.length) list.append(node('p', t.empty));
        const photos = [];
        for (const item of visible) {
          const row = node('div', undefined, { class: 'vault-item' });
          if (item.kind === 'photo' && item.mime.startsWith('image/')) {
            const img = node('img', undefined, { alt: item.name }); row.append(img); photos.push({ item, img });
          }
          const details = node('div', undefined, { class: 'vault-details' });
          details.append(node('strong', item.name), node('div', `${t[item.kind] || item.kind} · ${(item.size / 1024 / 1024).toLocaleString(ctx.lang, { maximumFractionDigits: 2 })} MB`));
          const actions = node('div', undefined, { class: 'vault-row' });
          const open = node('a', t.open, { href: '/api/vault/file/' + item.id, target: '_blank', rel: 'noopener noreferrer' });
          open.onclick = () => activity();
          actions.append(open, button(t.download, async () => {
            const url = await fileURL(item);
            if (!alive || !unlocked) return;
            const link = node('a', '', { href: url, download: item.name }); el.append(link); link.click(); link.remove();
          }), button(t.delete, async () => {
            if (!window.confirm(t.confirm + '\n' + item.name)) return;
            await request('delete', { id: item.id });
            if (urls.has(item.id)) { URL.revokeObjectURL(urls.get(item.id)); urls.delete(item.id); }
            await drawUnlocked();
          }));
          details.append(actions); row.append(details); list.append(row);
        }
        // Bound concurrent thumbnail reads, including on a slow USB drive.
        let next = 0;
        const worker = async () => {
          while (next < photos.length && alive && gen === generation) {
            const { item, img } = photos[next++];
            try { const url = await fileURL(item); if (alive && gen === generation && img.isConnected) img.src = url; }
            catch (e) { fail(e); }
          }
        };
        for (let i = 0; i < Math.min(3, photos.length); i++) void worker();
      };
      select.onchange = () => { filter = select.value; drawList(); }; drawList();
    }
    async function fileURL(item) {
      if (urls.has(item.id)) return urls.get(item.id);
      const blob = await request('file/' + item.id, undefined, false, true);
      if (!alive || !unlocked) throw new DOMException('Aborted', 'AbortError');
      if (!urls.has(item.id)) urls.set(item.id, URL.createObjectURL(blob));
      return urls.get(item.id);
    }
    function drawContacts(panel, contacts) {
      panel.replaceChildren();
      panel.append(node('p', t.exportHelp));
      const importer = node('input', undefined, { type: 'file', accept: '.vcf,text/vcard,text/x-vcard', 'aria-label': t.import });
      const label = node('label', t.import + ' '); label.append(importer); panel.append(label);
      importer.onchange = () => run(async () => {
        const file = importer.files[0]; if (!file) return;
        importer.disabled = true; notice.textContent = t.importing;
        try {
          const result = await request('import-vcf', file, true);
          if (alive) { notice.textContent = t.added + ' ' + result.added; await drawUnlocked(); }
        } finally { importer.disabled = false; importer.value = ''; }
      });
      if (!contacts.length) { panel.append(node('p', t.noContacts)); return; }
      const form = node('form');
      const edits = [];
      for (const contact of contacts) {
        const row = node('div', undefined, { class: 'vault-contact' });
        row.append(node('strong', contact.name || t.name), node('p', contact.phone));
        const relation = node('input', undefined, { type: 'text', maxlength: '10000' }); relation.value = contact.relation;
        const note = node('textarea', undefined, { rows: '3', maxlength: '10000' }); note.value = contact.note;
        const rl = node('label', t.relation); rl.append(relation);
        const nl = node('label', t.note); nl.append(note); row.append(rl, nl); form.append(row);
        edits.push({ contact, relation, note });
      }
      const save = node('button', t.save, { type: 'submit' }); form.append(save);
      form.onsubmit = event => {
        event.preventDefault(); run(async () => {
          save.disabled = true;
          try {
            await request('contacts', { contacts: edits.map(({ contact, relation, note }) => ({ ...contact, relation: relation.value, note: note.value })) });
            if (alive) notice.textContent = t.saved;
          } finally { save.disabled = false; }
        });
      };
      panel.append(form);
    }
    content.append(node('p', t.loading));
    await run(checkStatus);
    if (alive && !content.children.length) content.append(button(t.retry, checkStatus));
  },
  destroy() { dispose(); dispose = () => {}; },
};
