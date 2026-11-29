// Medical information lives only in this page, unless explicitly saved to the vault.
const words = {
  en: {
    title: 'Emergency cards', intro: 'Create wallet cards for up to 10 people. Information stays in this page until you download it or save it to your encrypted vault.',
    person: 'Person', name: 'Name', birth_date: 'Birth date', blood_type: 'Blood type',
    allergies: 'Allergies', medications: 'Medications', conditions: 'Conditions', address: 'Address', notes: 'Notes',
    contacts: 'Emergency contacts', relation: 'Relation', phone: 'Phone', empty: 'Not provided',
    addPerson: 'Add person', removePerson: 'Remove person', addContact: 'Add contact', removeContact: 'Remove contact',
    pick: 'Pick from contacts', choose: 'Choose a contact', use: 'Use contact', cancel: 'Cancel',
    download: 'Download PDF', paper: 'Paper size', save: 'Save to vault', load: 'Load from vault',
    vault: 'Open vault', locked: 'Unlock or create your vault to save cards and pick contacts.',
    refresh: 'Check vault status', privacy: 'Medical information is sensitive. Leaving this page clears the form. Keep downloaded files and printed cards safe.',
    preview: 'Live preview', front: 'Front', back: 'Back', emergency: 'EMERGENCY', numbers: 'Emergency numbers',
    verify: 'VERIFY LOCAL NUMBERS — 112 may not connect', unavailable: 'Local numbers unavailable. Check your kit settings.',
    previewNote: '85.6 × 54 mm per side. Long text and extra contacts may be shortened; check the downloaded PDF before printing.',
    tips: 'Print double-sided, flip on long edge, at 100% scale (no fit to page). Cut along the crop marks. Each sheet repeats the people to fill the available space.',
    saved: 'Cards saved to the encrypted vault.', loaded: 'Newest saved cards loaded.', noSaved: 'No saved emergency cards found.',
    noContacts: 'No vault contacts found.', invalid: 'Invalid cards data. Use 1–10 named people, fields up to 200 characters and at most 6 contacts each.',
    failed: 'The request failed.', downloaded: 'PDF ready. Check both sides before printing.', working: 'Working…',
  },
  pt: {
    title: 'Cartões de emergência', intro: 'Crie cartões de bolso para até 10 pessoas. Os dados ficam nesta página até você baixar ou salvar no cofre criptografado.',
    person: 'Pessoa', name: 'Nome', birth_date: 'Nascimento', blood_type: 'Tipo sanguíneo',
    allergies: 'Alergias', medications: 'Medicamentos', conditions: 'Condições', address: 'Endereço', notes: 'Notas',
    contacts: 'Contatos de emergência', relation: 'Relação', phone: 'Telefone', empty: 'Não informado',
    addPerson: 'Adicionar pessoa', removePerson: 'Remover pessoa', addContact: 'Adicionar contato', removeContact: 'Remover contato',
    pick: 'Escolher dos contatos', choose: 'Escolha um contato', use: 'Usar contato', cancel: 'Cancelar',
    download: 'Baixar PDF', paper: 'Tamanho do papel', save: 'Salvar no cofre', load: 'Carregar do cofre',
    vault: 'Abrir cofre', locked: 'Desbloqueie ou crie seu cofre para salvar cartões e escolher contatos.',
    refresh: 'Verificar estado do cofre', privacy: 'Dados médicos são sensíveis. Ao sair desta página, o formulário é limpo. Proteja os arquivos baixados e os cartões impressos.',
    preview: 'Prévia ao vivo', front: 'Frente', back: 'Verso', emergency: 'EMERGÊNCIA', numbers: 'Números de emergência',
    verify: 'CONFIRME OS NÚMEROS LOCAIS — 112 pode não funcionar', unavailable: 'Números locais indisponíveis. Confira as configurações do kit.',
    previewNote: '85,6 × 54 mm por lado. Textos longos e contatos extras podem ser abreviados; confira o PDF baixado antes de imprimir.',
    tips: 'Imprima frente e verso, virando na borda longa, em escala de 100% (sem ajustar à página). Corte pelas marcas. Cada folha repete as pessoas para preencher os espaços.',
    saved: 'Cartões salvos no cofre criptografado.', loaded: 'Cartões salvos mais recentes carregados.', noSaved: 'Nenhum cartão de emergência salvo.',
    noContacts: 'Nenhum contato no cofre.', invalid: 'Dados inválidos. Use de 1 a 10 pessoas com nome, campos de até 200 caracteres e até 6 contatos por pessoa.',
    failed: 'A solicitação falhou.', downloaded: 'PDF pronto. Confira os dois lados antes de imprimir.', working: 'Processando…',
  },
  es: {
    title: 'Tarjetas de emergencia', intro: 'Crea tarjetas de bolsillo para hasta 10 personas. Los datos quedan en esta página hasta que los descargues o guardes en la bóveda cifrada.',
    person: 'Persona', name: 'Nombre', birth_date: 'Nacimiento', blood_type: 'Grupo sanguíneo',
    allergies: 'Alergias', medications: 'Medicamentos', conditions: 'Condiciones', address: 'Dirección', notes: 'Notas',
    contacts: 'Contactos de emergencia', relation: 'Relación', phone: 'Teléfono', empty: 'Sin información',
    addPerson: 'Añadir persona', removePerson: 'Quitar persona', addContact: 'Añadir contacto', removeContact: 'Quitar contacto',
    pick: 'Elegir de contactos', choose: 'Elige un contacto', use: 'Usar contacto', cancel: 'Cancelar',
    download: 'Descargar PDF', paper: 'Tamaño del papel', save: 'Guardar en la bóveda', load: 'Cargar de la bóveda',
    vault: 'Abrir bóveda', locked: 'Desbloquea o crea tu bóveda para guardar tarjetas y elegir contactos.',
    refresh: 'Comprobar estado de la bóveda', privacy: 'Los datos médicos son sensibles. Salir de esta página borra el formulario. Protege los archivos descargados y las tarjetas impresas.',
    preview: 'Vista previa en vivo', front: 'Anverso', back: 'Reverso', emergency: 'EMERGENCIA', numbers: 'Números de emergencia',
    verify: 'VERIFICA LOS NÚMEROS LOCALES — 112 puede no funcionar', unavailable: 'Números locales no disponibles. Revisa la configuración del kit.',
    previewNote: '85,6 × 54 mm por lado. Los textos largos y contactos adicionales pueden acortarse; revisa el PDF descargado antes de imprimir.',
    tips: 'Imprime a doble cara, voltea por el borde largo, a escala del 100% (sin ajustar a la página). Corta por las marcas. Cada hoja repite las personas para llenar los espacios.',
    saved: 'Tarjetas guardadas en la bóveda cifrada.', loaded: 'Se cargaron las tarjetas guardadas más recientes.', noSaved: 'No hay tarjetas de emergencia guardadas.',
    noContacts: 'No hay contactos en la bóveda.', invalid: 'Datos no válidos. Usa de 1 a 10 personas con nombre, campos de hasta 200 caracteres y hasta 6 contactos por persona.',
    failed: 'La solicitud falló.', downloaded: 'PDF listo. Revisa ambos lados antes de imprimir.', working: 'Procesando…',
  },
};

const fields = ['name', 'birth_date', 'blood_type', 'allergies', 'medications', 'conditions', 'address', 'notes'];
const bloodTypes = ['', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'];
const contactFields = ['name', 'relation', 'phone'];
const blankContact = () => ({name: '', relation: '', phone: ''});
const blankPerson = () => ({...Object.fromEntries(fields.map(key => [key, ''])), contacts: [blankContact()]});
const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
let dispose;

// Validate vault files too: never inject arbitrary objects or silently discard fields.
function readProfiles(data) {
  if (!data || !Array.isArray(data.profiles) || data.profiles.length < 1 || data.profiles.length > 10 ||
      !['A4', 'letter'].includes(data.paper ?? 'A4')) throw new Error('invalid');
  return data.profiles.map(person => {
    if (!person || typeof person !== 'object' || Array.isArray(person) ||
        Object.keys(person).some(key => !fields.includes(key) && key !== 'contacts')) throw new Error('invalid');
    const result = blankPerson();
    for (const key of fields) {
      const value = person[key] ?? '';
      if (typeof value !== 'string' || [...value].length > 200) throw new Error('invalid');
      result[key] = value;
    }
    if (!result.name.trim() || !bloodTypes.includes(result.blood_type)) throw new Error('invalid');
    const contacts = person.contacts ?? [];
    if (!Array.isArray(contacts) || contacts.length > 6) throw new Error('invalid');
    result.contacts = contacts.map(contact => {
      if (!contact || typeof contact !== 'object' || Array.isArray(contact) ||
          Object.keys(contact).some(key => !contactFields.includes(key))) throw new Error('invalid');
      const clean = blankContact();
      for (const key of contactFields) {
        const value = contact[key] ?? '';
        if (typeof value !== 'string' || [...value].length > 200) throw new Error('invalid');
        clean[key] = value;
      }
      return clean;
    });
    return result;
  });
}

export default {
  id: 'cards', icon: '🪪', title: {en: 'Emergency cards', pt: 'Cartões de emergência', es: 'Tarjetas de emergencia'},
  async render(el, ctx) {
    dispose?.();
    const lang = Object.hasOwn(words, ctx.lang) ? ctx.lang : 'en';
    const t = words[lang];
    const controller = new AbortController();
    const {signal} = controller;
    let profiles = [blankPerson()], paper = 'A4', unlocked = false, busy = false;
    let directory = null, selectedContact = null;
    let pickerContacts = [];
    el.innerHTML = `<section class="cards-page">
      <style>
        .cards-page { max-width:1100px; margin:auto; }
        .cards-page button,.cards-page input,.cards-page select,.cards-page textarea { font:inherit; }
        .cards-page button { cursor:pointer; padding:.45rem .7rem; }
        .cards-page button:disabled { cursor:default; opacity:.55; }
        .cards-page .ec-actions { display:flex; gap:.6rem; flex-wrap:wrap; align-items:center; margin:1rem 0; }
        .cards-page fieldset { min-width:0; border:1px solid #8888; border-radius:.5rem; padding:1rem; margin:1rem 0; }
        .cards-page legend { font-weight:bold; padding:0 .4rem; }
        .cards-page .ec-fields { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr)); gap:.8rem; }
        .cards-page label { display:flex; flex-direction:column; gap:.3rem; }
        .cards-page input,.cards-page select,.cards-page textarea { min-width:0; box-sizing:border-box; width:100%; padding:.45rem; }
        .cards-page textarea { resize:vertical; min-height:4rem; }
        .cards-page .ec-contact { border-top:1px solid #8885; margin-top:.8rem; padding-top:.8rem; }
        .cards-page .ec-preview-pair { display:flex; flex-wrap:wrap; gap:1rem; overflow-x:auto; padding-bottom:.5rem; }
        .cards-page figure { margin:0; }
        .cards-page figcaption { margin:.4rem 0; }
        .cards-page .ec-card { width:85.6mm; height:54mm; flex-shrink:0; box-sizing:border-box; overflow:hidden; background:white; color:#171717; border:1px solid #888; font:8pt Helvetica,Arial,sans-serif; }
        .cards-page .ec-band { background:#8c2028; color:white; height:7mm; box-sizing:border-box; padding:1.5mm 3mm; font-size:10pt; font-weight:bold; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
        .cards-page .ec-card-body { padding:3mm; }
        .cards-page .ec-card-name { font-size:15pt; font-weight:bold; margin-bottom:2mm; }
        .cards-page .ec-line { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.3; }
        .cards-page .ec-back { height:47mm; box-sizing:border-box; display:flex; flex-direction:column; }
        .cards-page .ec-card-contacts { flex:1; min-height:5mm; overflow:hidden; }
        .cards-page .ec-numbers { max-height:30mm; flex-shrink:0; overflow:hidden; border-top:1px solid #ccc; padding-top:1mm; font-size:7pt; }
        .cards-page .ec-muted { opacity:.8; }
        .cards-page [role=status] { min-height:1.5em; }
        .cards-page dialog { max-width:min(90vw,480px); color:CanvasText; background:Canvas; border:1px solid #888; border-radius:.5rem; }
      </style>
      <h1>${t.title}</h1><p>${t.intro}</p><p class="ec-muted">${t.privacy}</p>
      <div class="ec-actions"><button type="button" data-action="save" data-vault disabled>${t.save}</button>
        <button type="button" data-action="load" data-vault disabled>${t.load}</button>
        <button type="button" data-action="refresh">${t.refresh}</button></div>
      <p data-vault-note>${t.locked} <a href="#/vault">${t.vault}</a></p>
      <form autocomplete="off"><div data-people></div>
        <div class="ec-actions"><button type="button" data-action="add-person">${t.addPerson}</button>
          <label>${t.paper}<select data-paper><option value="A4">A4</option><option value="letter">Letter</option></select></label>
          <button type="submit" data-download>${t.download}</button></div>
      </form>
      <p role="status" aria-live="polite" data-message></p>
      <h2>${t.preview}</h2><p>${t.previewNote}</p><div data-previews></div><p>${t.tips}</p>
      <dialog aria-label="${t.choose}"><label>${t.choose}<select data-contact-choice></select></label>
        <div class="ec-actions"><button type="button" data-action="use-contact">${t.use}</button>
        <button type="button" data-action="cancel-contact">${t.cancel}</button></div></dialog>
    </section>`;
    const root = el.querySelector('.cards-page');
    const form = root.querySelector('form');
    const dialog = root.querySelector('dialog');
    const message = text => { if (!signal.aborted) root.querySelector('[data-message]').textContent = text; };

    function updateControls() {
      root.querySelectorAll('[data-vault]').forEach(button => { button.disabled = !unlocked || busy; });
      root.querySelector('[data-vault-note]').hidden = unlocked;
      root.querySelector('[data-download]').disabled = busy;
      root.querySelector('[data-action="refresh"]').disabled = busy;
      root.querySelector('[data-action="add-person"]').disabled = profiles.length >= 10 || busy;
    }
    async function request(path, options = {}) {
      const response = await fetch(path, {...options, cache: 'no-store', signal});
      if (response.status === 423) { unlocked = false; updateControls(); }
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(response.status === 423 ? t.locked : data.error || t.failed);
      }
      return response;
    }
    async function refreshVault() {
      try {
        const status = await (await request('/api/vault/status')).json();
        if (!signal.aborted) unlocked = Boolean(status.exists && status.unlocked);
      } catch { unlocked = false; }
      if (!signal.aborted) updateControls();
      return unlocked;
    }
    function input(key, value, attrs = '') {
      const label = `<span>${t[key]}${key === 'name' && !attrs.includes('data-contact') ? ' *' : ''}</span>`;
      if (key === 'blood_type') return `<label>${label}<select data-field="${key}">${bloodTypes.map(type => `<option value="${type}" ${value === type ? 'selected' : ''}>${type || t.empty}</option>`).join('')}</select></label>`;
      if (['allergies', 'medications', 'conditions', 'address', 'notes'].includes(key))
        return `<label>${label}<textarea maxlength="200" data-field="${key}" ${attrs}>${escape(value)}</textarea></label>`;
      return `<label>${label}<input type="${key === 'birth_date' ? 'date' : key === 'phone' ? 'tel' : 'text'}" maxlength="200" data-field="${key}" value="${escape(value)}" ${attrs}></label>`;
    }
    function renderPeople() {
      root.querySelector('[data-people]').innerHTML = profiles.map((person, index) => `<fieldset data-person="${index}">
        <legend>${t.person} ${index + 1}</legend><div class="ec-fields">${fields.map(key => input(key, person[key], key === 'name' ? 'required' : '')).join('')}</div>
        <h3>${t.contacts}</h3>${person.contacts.map((contact, row) => `<div class="ec-contact" data-contact="${row}"><div class="ec-fields">${contactFields.map(key => input(key, contact[key], `data-contact-field="${row}"`)).join('')}</div>
          <div class="ec-actions"><button type="button" data-action="pick" data-row="${row}" data-vault>${t.pick}</button>
          <button type="button" data-action="remove-contact" data-row="${row}">${t.removeContact} ${row + 1}</button></div></div>`).join('')}
        <div class="ec-actions"><button type="button" data-action="add-contact" ${person.contacts.length >= 6 ? 'disabled' : ''}>${t.addContact}</button>
        <button type="button" data-action="remove-person" ${profiles.length === 1 ? 'disabled' : ''}>${t.removePerson} ${index + 1}</button></div></fieldset>`).join('');
      root.querySelector('[data-paper]').value = paper;
      updateControls();
      renderPreviews();
    }
    const line = (text, bold = false) => `<div class="ec-line">${bold ? '<strong>' : ''}${escape(text)}${bold ? '</strong>' : ''}</div>`;
    function renderPreviews() {
      const local = directory ? `${line(`${t.numbers} · ${directory.raw?.name || directory.country}`, true)}
        ${directory.raw?.verify ? line(t.verify, true) : ''}${(directory.numbers || []).map(item => line(`${item.number}  ${item.label}`, true) + (item.note ? line(item.note) : '')).join('')}` : line(t.unavailable);
      root.querySelector('[data-previews]').innerHTML = profiles.map((person, index) => `<section aria-label="${t.person} ${index + 1}"><h3>${escape(person.name || `${t.person} ${index + 1}`)}</h3>
        <div class="ec-preview-pair"><figure><figcaption>${t.front}</figcaption><div class="ec-card"><div class="ec-band">${t.emergency}</div>
          <div class="ec-card-body"><div class="ec-card-name ec-line">${escape(person.name || t.empty)}</div>
          ${fields.filter(key => key !== 'name').map(key => line(`${t[key]}: ${person[key] || t.empty}`, key === 'allergies')).join('')}</div></div></figure>
        <figure><figcaption>${t.back}</figcaption><div class="ec-card"><div class="ec-band">${t.contacts}</div><div class="ec-card-body ec-back">
          <div class="ec-card-contacts">${person.contacts.length ? person.contacts.map(contact => line([contact.name, contact.relation].filter(Boolean).join(' - ') || t.empty, true) + line(contact.phone || t.empty)).join('') : line(t.empty)}</div>
          <div class="ec-numbers">${local}</div></div></div></figure></div></section>`).join('');
    }
    function payload() {
      const data = {profiles, lang, paper};
      try { readProfiles(data); } catch { throw new Error(t.invalid); }
      return data;
    }
    async function work(action) {
      if (busy) return;
      busy = true; updateControls(); message(t.working);
      try { await action(); }
      catch (error) { if (!signal.aborted) message(error.message === 'invalid' ? t.invalid : error.message || t.failed); }
      finally { busy = false; if (!signal.aborted) updateControls(); }
    }
    form.addEventListener('input', event => {
      const target = event.target;
      if (target.matches('[data-paper]')) { paper = target.value; return; }
      if (!target.matches('[data-field]')) return;
      const person = profiles[Number(target.closest('[data-person]').dataset.person)];
      const contact = target.closest('[data-contact]');
      (contact ? person.contacts[Number(contact.dataset.contact)] : person)[target.dataset.field] = target.value;
      renderPreviews();
    }, {signal});
    form.addEventListener('submit', event => {
      event.preventDefault();
      void work(async () => {
        const data = payload();
        const response = await request('/api/cards', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
        const blob = await response.blob();
        if (signal.aborted) return;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url; link.download = 'emergency-cards.pdf'; root.append(link); link.click(); link.remove();
        // Let the browser start reading the blob before revoking its URL.
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        message(t.downloaded);
      });
    }, {signal});
    root.addEventListener('click', event => {
      const button = event.target.closest('button[data-action]');
      if (!button || button.disabled || busy) return;
      const action = button.dataset.action;
      const index = Number(button.closest('[data-person]')?.dataset.person);
      const row = Number(button.dataset.row);
      if (action === 'add-person' && profiles.length < 10) { profiles.push(blankPerson()); renderPeople(); }
      if (action === 'remove-person' && profiles.length > 1) { profiles.splice(index, 1); renderPeople(); }
      if (action === 'add-contact' && profiles[index].contacts.length < 6) { profiles[index].contacts.push(blankContact()); renderPeople(); }
      if (action === 'remove-contact') { profiles[index].contacts.splice(row, 1); renderPeople(); }
      if (action === 'refresh') void work(async () => { await refreshVault(); message(unlocked ? '' : t.locked); });
      if (action === 'cancel-contact') dialog.close();
      if (action === 'use-contact' && selectedContact) {
        const contact = pickerContacts[Number(root.querySelector('[data-contact-choice]').value)];
        if (!contact) return;
        profiles[selectedContact.index].contacts[selectedContact.row] = Object.fromEntries(contactFields.map(key => [key, [...String(contact[key] ?? '')].slice(0, 200).join('')]));
        dialog.close(); renderPeople();
      }
      if (['save', 'load', 'pick'].includes(action)) void work(async () => {
        if (action === 'save' && !form.reportValidity()) { message(t.invalid); return; }
        const data = action === 'save' ? payload() : null;
        if (!await refreshVault()) throw new Error(t.locked);
        if (action === 'save') {
          await request('/api/vault/upload?name=emergency-cards.json&kind=cards&mime=application%2Fjson', {
            method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: JSON.stringify(data),
          });
          message(t.saved);
        } else if (action === 'load') {
          const listing = await (await request('/api/vault/items')).json();
          const latest = (listing.items || []).filter(item => item.kind === 'cards' && item.name === 'emergency-cards.json')
            .sort((a, b) => (Date.parse(b.added) || Number(b.added) || 0) - (Date.parse(a.added) || Number(a.added) || 0))[0];
          if (!latest) throw new Error(t.noSaved);
          const response = await request(`/api/vault/file/${encodeURIComponent(latest.id)}`);
          const text = await response.text();
          if (text.length > 1024 * 1024) throw new Error(t.invalid);
          let saved;
          try { saved = JSON.parse(text); profiles = readProfiles(saved); } catch { throw new Error(t.invalid); }
          if (signal.aborted) return;
          paper = saved.paper || 'A4'; renderPeople(); message(t.loaded);
        } else {
          const data = await (await request('/api/vault/contacts')).json();
          if (signal.aborted) return;
          pickerContacts = data.contacts || [];
          if (!pickerContacts.length) throw new Error(t.noContacts);
          selectedContact = {index, row};
          root.querySelector('[data-contact-choice]').innerHTML = pickerContacts.map((contact, i) => `<option value="${i}">${escape([contact.name, contact.relation, contact.phone].filter(Boolean).join(' · '))}</option>`).join('');
          dialog.showModal(); message('');
        }
      });
    }, {signal});
    dialog.addEventListener('close', () => {
      pickerContacts = []; selectedContact = null;
      root.querySelector('[data-contact-choice]').replaceChildren();
    }, {signal});
    window.addEventListener('focus', () => { if (!busy) void refreshVault(); }, {signal});
    document.addEventListener('visibilitychange', () => { if (!document.hidden && !busy) void refreshVault(); }, {signal});
    dispose = () => {
      controller.abort();
      if (dialog.open) dialog.close();
      profiles = []; pickerContacts = []; selectedContact = null;
      root.remove();
    };
    renderPeople();
    await Promise.allSettled([
      refreshVault(),
      (async () => {
        try {
          const data = await (await request(`/api/emergency?lang=${lang}`)).json();
          if (!signal.aborted) { directory = data; renderPreviews(); }
        } catch { /* The form works even without configured local numbers. */ }
      })(),
    ]);
  },
  destroy() { dispose?.(); dispose = null; },
};
