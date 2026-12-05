// Personal vault: encrypted files in folders, a 2FA backup, and contacts. Everything goes through
// /api/vault (loopback only); the passphrase and 2FA secrets are never kept in this page.
const words = {
  en: {
    title: 'Vault', create: 'Create vault', unlock: 'Unlock', lock: 'Lock', pass: 'Passphrase',
    repeat: 'Repeat passphrase', warning: 'If you forget this passphrase, everything in the vault is lost. There is no recovery.',
    minimum: 'Use at least 8 characters.', mismatch: 'The passphrases do not match.',
    auto: 'Locks by itself after 15 min without use.', locked: 'Vault locked.',
    files: 'Files', contacts: 'Contacts', otp: '2FA codes', vault: 'Vault',
    document: 'Document', photo: 'Photo', other: 'File', cards: 'Cards',
    upload: 'Upload files', uploading: 'Uploading', newFolder: 'New folder', folderName: 'Folder name',
    name: 'Name', kind: 'Kind', size: 'Size', added: 'Added', items: n => n === 1 ? '1 item' : `${n} items`,
    empty: 'This folder is empty. Drop files here or use Upload files.', dropHere: 'Drop files to upload them here',
    open: 'Open', download: 'Download', rename: 'Rename', move: 'Move to…', delete: 'Delete', cancel: 'Cancel', save: 'Save',
    confirmFile: 'Delete this file permanently?', confirmFiles: n => `Delete ${n} files permanently?`,
    confirmFolder: 'Delete this folder? Its files and folders move up one level; nothing inside is deleted.',
    moveTitle: 'Move to folder', moveHere: 'Move here', selected: n => `${n} selected`, search: 'Search all files…',
    limit: 'Up to 200 MB per file.', tooLarge: 'This file exceeds 200 MB.', actions: 'Actions', select: 'Select',
    otpIntro: 'A backup of your two-factor sign-in codes. Keep using your phone\'s authenticator app; if you lose the phone, sign in with these codes and use “QR” to move each account to the new phone.',
    addAccount: 'Add account', import: 'Import', exportAll: 'Export all', issuer: 'Service', account: 'Account', secret: 'Secret key',
    secretHelp: 'The setup key the site shows next to its QR code ("can\'t scan?"). Letters A–Z and digits 2–7.',
    advanced: 'Advanced', digits: 'Digits', period: 'Seconds', algorithm: 'Algorithm', note: 'Note',
    importTitle: 'Import 2FA accounts', importHelp: 'Paste or choose an export: otpauth:// links (KeePassXC CSV, Aegis, 2FAS, Bitwarden, Proton) or Google Authenticator\'s "Transfer accounts" QR code as an image. You can also scan a QR code with the camera.',
    pasteHere: 'Paste otpauth:// links or export text', chooseFile: 'Choose a file (text, CSV, JSON or a QR image)', scan: 'Scan with camera', stopScan: 'Stop camera',
    imported: (a, d, b) => `Added ${a}` + (d ? `, ${d} already in the vault` : '') + (b ? `, ${b} not readable` : '') + '.',
    noQR: 'No QR code found in that image.', noOtp: 'No 2FA accounts yet.', copy: 'Copy', copied: 'Copied',
    showQR: 'QR', qrTitle: 'Move to a new phone', qrHelp: 'Scan this with the authenticator app on your new phone. Anyone who sees it can create your codes: close it when done.',
    nextCode: 'Show next code', next: 'next', exportWarn: 'This downloads every 2FA secret as plain text (otpauth:// links). Anyone with that file can create your codes. Import it into another app, then delete it.',
    kdbx: 'A KeePassXC database is encrypted, so the vault can\'t read it directly. In KeePassXC open it, then choose Database → Export → CSV File, and choose that .csv here. Its TOTP column holds the 2FA links; passwords in it are ignored. The CSV is not encrypted: delete it after importing.', badEntry: 'Check the secret key: letters A–Z and digits 2–7, at least 16 characters.', noLinks: 'No 2FA accounts found in that text. It needs otpauth:// links or a Google Authenticator transfer QR code.', exportGo: 'Download', edit: 'Edit', counter: 'Counter-based', filterOtp: 'Filter accounts…',
    importAbbu: 'Import Apple Contacts archive (.abbu)', noAbbu: 'No Apple Contacts database in that folder. Choose the .abbu archive itself.', abbuPick: 'A .abbu archive is a folder: use “Import Apple Contacts archive”, or drag it onto this page.', dropContacts: 'Or drag a .vcf file or a .abbu archive here.', filterContacts: 'Filter contacts…', remove: 'Remove', removed: 'Removed – save to apply', skipped: 'Only contacts with a phone number are imported; ones already here are skipped.',
    exportHelp: 'Export contacts as a vCard (.vcf), then import the file here. Mac: in Contacts, select contacts → File → Export → Export vCard…, or import a Contacts Archive (.abbu) directly. iPhone: in Contacts, touch and hold a list, choose Export, select fields and save to Files. Android: in Contacts, use Fix & manage / Organize → Export to file. Google Contacts on a computer: select contacts → Export → vCard.',
    phone: 'Phone', relation: 'Relation', saveChanges: 'Save changes', saved: 'Saved.', importVcf: 'Import .vcf',
    noContacts: 'No contacts yet.', contactsAdded: 'Contacts imported:', importing: 'Importing contacts…', loading: 'Loading…', retry: 'Retry',
    noKit: 'Open a configured Survival Drive to use the vault.', error: 'The request failed.',
    wrong: 'Incorrect passphrase.', noActivity: 'Locked automatically after 15 min.',
  },
  pt: {
    title: 'Cofre', create: 'Criar cofre', unlock: 'Desbloquear', lock: 'Bloquear', pass: 'Frase-senha',
    repeat: 'Repita a frase-senha', warning: 'Se você esquecer esta frase-senha, tudo no cofre será perdido. Não há recuperação.',
    minimum: 'Use pelo menos 8 caracteres.', mismatch: 'As frases-senha não coincidem.',
    auto: 'Bloqueia sozinho após 15 min sem uso.', locked: 'Cofre bloqueado.',
    files: 'Arquivos', contacts: 'Contatos', otp: 'Códigos 2FA', vault: 'Cofre',
    document: 'Documento', photo: 'Foto', other: 'Arquivo', cards: 'Cartões',
    upload: 'Enviar arquivos', uploading: 'Enviando', newFolder: 'Nova pasta', folderName: 'Nome da pasta',
    name: 'Nome', kind: 'Tipo', size: 'Tamanho', added: 'Adicionado', items: n => n === 1 ? '1 item' : `${n} itens`,
    empty: 'Esta pasta está vazia. Arraste arquivos para cá ou use Enviar arquivos.', dropHere: 'Solte os arquivos para enviá-los para cá',
    open: 'Abrir', download: 'Baixar', rename: 'Renomear', move: 'Mover para…', delete: 'Excluir', cancel: 'Cancelar', save: 'Salvar',
    confirmFile: 'Excluir este arquivo permanentemente?', confirmFiles: n => `Excluir ${n} arquivos permanentemente?`,
    confirmFolder: 'Excluir esta pasta? Os arquivos e pastas dentro dela sobem um nível; nada é excluído.',
    moveTitle: 'Mover para a pasta', moveHere: 'Mover para cá', selected: n => `${n} selecionado(s)`, search: 'Pesquisar em todos os arquivos…',
    limit: 'Até 200 MB por arquivo.', tooLarge: 'Este arquivo excede 200 MB.', actions: 'Ações', select: 'Selecionar',
    otpIntro: 'Um backup dos seus códigos de login em duas etapas. Continue usando o app autenticador do celular; se perder o celular, entre com estes códigos e use “QR” para passar cada conta para o celular novo.',
    addAccount: 'Adicionar conta', import: 'Importar', exportAll: 'Exportar tudo', issuer: 'Serviço', account: 'Conta', secret: 'Chave secreta',
    secretHelp: 'A chave de configuração que o site mostra ao lado do QR code ("não consegue escanear?"). Letras A–Z e dígitos 2–7.',
    advanced: 'Avançado', digits: 'Dígitos', period: 'Segundos', algorithm: 'Algoritmo', note: 'Observação',
    importTitle: 'Importar contas 2FA', importHelp: 'Cole ou escolha uma exportação: links otpauth:// (CSV do KeePassXC, Aegis, 2FAS, Bitwarden, Proton) ou o QR code de "Transferir contas" do Google Authenticator como imagem. Você também pode escanear um QR code com a câmera.',
    pasteHere: 'Cole links otpauth:// ou o texto exportado', chooseFile: 'Escolha um arquivo (texto, CSV, JSON ou imagem de QR)', scan: 'Escanear com a câmera', stopScan: 'Parar câmera',
    imported: (a, d, b) => `${a} adicionada(s)` + (d ? `, ${d} já estavam no cofre` : '') + (b ? `, ${b} ilegíveis` : '') + '.',
    noQR: 'Nenhum QR code encontrado nessa imagem.', noOtp: 'Nenhuma conta 2FA ainda.', copy: 'Copiar', copied: 'Copiado',
    showQR: 'QR', qrTitle: 'Passar para um celular novo', qrHelp: 'Escaneie com o app autenticador do celular novo. Quem vir este código pode gerar seus códigos: feche ao terminar.',
    nextCode: 'Mostrar próximo código', next: 'próximo', exportWarn: 'Isto baixa todos os segredos 2FA em texto puro (links otpauth://). Quem tiver o arquivo pode gerar seus códigos. Importe em outro app e depois apague o arquivo.',
    kdbx: 'Um banco do KeePassXC é criptografado, então o cofre não consegue lê-lo diretamente. Abra-o no KeePassXC, escolha Banco de dados → Exportar → Arquivo CSV e escolha esse .csv aqui. A coluna TOTP traz os links 2FA; as senhas nele são ignoradas. O CSV não é criptografado: apague-o depois de importar.', badEntry: 'Confira a chave secreta: letras A–Z e dígitos 2–7, pelo menos 16 caracteres.', noLinks: 'Nenhuma conta 2FA encontrada nesse texto. São necessários links otpauth:// ou um QR code de transferência do Google Authenticator.', exportGo: 'Baixar', edit: 'Editar', counter: 'Por contador', filterOtp: 'Filtrar contas…',
    importAbbu: 'Importar arquivo do Contatos da Apple (.abbu)', noAbbu: 'Nenhum banco do Contatos da Apple nessa pasta. Escolha o próprio arquivo .abbu.', abbuPick: 'Um arquivo .abbu é uma pasta: use “Importar arquivo do Contatos da Apple” ou arraste-o para esta página.', dropContacts: 'Ou arraste um arquivo .vcf ou um arquivo .abbu para cá.', filterContacts: 'Filtrar contatos…', remove: 'Remover', removed: 'Removido – salve para aplicar', skipped: 'Só contatos com telefone são importados; os que já estão aqui são ignorados.',
    exportHelp: 'Exporte os contatos como vCard (.vcf) e importe o arquivo aqui. Mac: no Contatos, selecione os contatos → Arquivo → Exportar → Exportar vCard…, ou importe um Arquivo do Contatos (.abbu) diretamente. iPhone: em Contatos, mantenha uma lista pressionada, escolha Exportar, selecione os campos e salve em Arquivos. Android: em Contatos, use Corrigir e gerenciar / Organizar → Exportar para arquivo. Contatos do Google no computador: selecione os contatos → Exportar → vCard.',
    phone: 'Telefone', relation: 'Relação', saveChanges: 'Salvar alterações', saved: 'Salvo.', importVcf: 'Importar .vcf',
    noContacts: 'Nenhum contato ainda.', contactsAdded: 'Contatos importados:', importing: 'Importando contatos…', loading: 'Carregando…', retry: 'Tentar novamente',
    noKit: 'Abra um Survival Drive configurado para usar o cofre.', error: 'A solicitação falhou.',
    wrong: 'Frase-senha incorreta.', noActivity: 'Bloqueado automaticamente após 15 min.',
  },
  es: {
    title: 'Bóveda', create: 'Crear bóveda', unlock: 'Desbloquear', lock: 'Bloquear', pass: 'Frase de contraseña',
    repeat: 'Repita la frase de contraseña', warning: 'Si olvida esta frase de contraseña, perderá todo lo que hay en la bóveda. No hay recuperación.',
    minimum: 'Use al menos 8 caracteres.', mismatch: 'Las frases de contraseña no coinciden.',
    auto: 'Se bloquea sola tras 15 min sin uso.', locked: 'Bóveda bloqueada.',
    files: 'Archivos', contacts: 'Contactos', otp: 'Códigos 2FA', vault: 'Bóveda',
    document: 'Documento', photo: 'Foto', other: 'Archivo', cards: 'Tarjetas',
    upload: 'Subir archivos', uploading: 'Subiendo', newFolder: 'Nueva carpeta', folderName: 'Nombre de la carpeta',
    name: 'Nombre', kind: 'Tipo', size: 'Tamaño', added: 'Añadido', items: n => n === 1 ? '1 elemento' : `${n} elementos`,
    empty: 'Esta carpeta está vacía. Arrastre archivos aquí o use Subir archivos.', dropHere: 'Suelte los archivos para subirlos aquí',
    open: 'Abrir', download: 'Descargar', rename: 'Renombrar', move: 'Mover a…', delete: 'Eliminar', cancel: 'Cancelar', save: 'Guardar',
    confirmFile: '¿Eliminar este archivo permanentemente?', confirmFiles: n => `¿Eliminar ${n} archivos permanentemente?`,
    confirmFolder: '¿Eliminar esta carpeta? Sus archivos y carpetas suben un nivel; no se elimina nada.',
    moveTitle: 'Mover a la carpeta', moveHere: 'Mover aquí', selected: n => `${n} seleccionado(s)`, search: 'Buscar en todos los archivos…',
    limit: 'Hasta 200 MB por archivo.', tooLarge: 'Este archivo supera los 200 MB.', actions: 'Acciones', select: 'Seleccionar',
    otpIntro: 'Una copia de sus códigos de inicio de sesión en dos pasos. Siga usando la app autenticadora del teléfono; si lo pierde, entre con estos códigos y use “QR” para pasar cada cuenta al teléfono nuevo.',
    addAccount: 'Añadir cuenta', import: 'Importar', exportAll: 'Exportar todo', issuer: 'Servicio', account: 'Cuenta', secret: 'Clave secreta',
    secretHelp: 'La clave de configuración que el sitio muestra junto al código QR ("¿no puede escanear?"). Letras A–Z y dígitos 2–7.',
    advanced: 'Avanzado', digits: 'Dígitos', period: 'Segundos', algorithm: 'Algoritmo', note: 'Nota',
    importTitle: 'Importar cuentas 2FA', importHelp: 'Pegue o elija una exportación: enlaces otpauth:// (CSV de KeePassXC, Aegis, 2FAS, Bitwarden, Proton) o el código QR de "Transferir cuentas" de Google Authenticator como imagen. También puede escanear un QR con la cámara.',
    pasteHere: 'Pegue enlaces otpauth:// o el texto exportado', chooseFile: 'Elija un archivo (texto, CSV, JSON o imagen QR)', scan: 'Escanear con la cámara', stopScan: 'Detener cámara',
    imported: (a, d, b) => `${a} añadida(s)` + (d ? `, ${d} ya estaban en la bóveda` : '') + (b ? `, ${b} ilegibles` : '') + '.',
    noQR: 'No se encontró ningún código QR en esa imagen.', noOtp: 'Aún no hay cuentas 2FA.', copy: 'Copiar', copied: 'Copiado',
    showQR: 'QR', qrTitle: 'Pasar a un teléfono nuevo', qrHelp: 'Escanéelo con la app autenticadora del teléfono nuevo. Quien lo vea puede generar sus códigos: ciérrelo al terminar.',
    nextCode: 'Mostrar el siguiente código', next: 'siguiente', exportWarn: 'Esto descarga todos los secretos 2FA en texto plano (enlaces otpauth://). Quien tenga el archivo puede generar sus códigos. Impórtelo en otra app y luego bórrelo.',
    kdbx: 'Una base de datos de KeePassXC está cifrada, así que la bóveda no puede leerla directamente. Ábrala en KeePassXC, elija Base de datos → Exportar → Archivo CSV y elija ese .csv aquí. La columna TOTP contiene los enlaces 2FA; las contraseñas se ignoran. El CSV no está cifrado: bórrelo después de importar.', badEntry: 'Revise la clave secreta: letras A–Z y dígitos 2–7, al menos 16 caracteres.', noLinks: 'No se encontraron cuentas 2FA en ese texto. Se necesitan enlaces otpauth:// o un código QR de transferencia de Google Authenticator.', exportGo: 'Descargar', edit: 'Editar', counter: 'Por contador', filterOtp: 'Filtrar cuentas…',
    importAbbu: 'Importar archivo de Contactos de Apple (.abbu)', noAbbu: 'No hay una base de Contactos de Apple en esa carpeta. Elija el propio archivo .abbu.', abbuPick: 'Un archivo .abbu es una carpeta: use “Importar archivo de Contactos de Apple” o arrástrelo a esta página.', dropContacts: 'O arrastre aquí un archivo .vcf o un archivo .abbu.', filterContacts: 'Filtrar contactos…', remove: 'Quitar', removed: 'Quitado – guarde para aplicar', skipped: 'Solo se importan contactos con teléfono; los que ya están se omiten.',
    exportHelp: 'Exporte los contactos como vCard (.vcf) e importe el archivo aquí. Mac: en Contactos, seleccione los contactos → Archivo → Exportar → Exportar vCard…, o importe un Archivo de Contactos (.abbu) directamente. iPhone: en Contactos, mantenga pulsada una lista, elija Exportar, seleccione los campos y guarde en Archivos. Android: en Contactos, use Corregir y gestionar / Organizar → Exportar a archivo. Contactos de Google en el ordenador: seleccione los contactos → Exportar → vCard.',
    phone: 'Teléfono', relation: 'Relación', saveChanges: 'Guardar cambios', saved: 'Guardado.', importVcf: 'Importar .vcf',
    noContacts: 'Aún no hay contactos.', contactsAdded: 'Contactos importados:', importing: 'Importando contactos…', loading: 'Cargando…', retry: 'Reintentar',
    noKit: 'Abra un Survival Drive configurado para usar la bóveda.', error: 'La solicitud falló.',
    wrong: 'Frase de contraseña incorrecta.', noActivity: 'Bloqueada automáticamente tras 15 min.',
  },
};

const ICON = { folder: '📁', photo: '🖼️', document: '📄', cards: '🪪', other: '📎' };
const kindOf = mime => /^image\//.test(mime) ? 'photo' : /pdf|word|text|document|sheet|presentation|rtf/.test(mime) ? 'document' : 'other';
let script;
function loadScript(src) {   // vendored, offline: /vendor/qrcode.js (global qrcode), /vendor/jsQR.js (global jsQR)
  if (document.querySelector(`script[src="${src}"]`)) return script?.[src] || Promise.resolve();
  script = script || {};
  return script[src] = new Promise((resolve, reject) => {
    const s = document.createElement('script'); s.src = src; s.onload = resolve; s.onerror = () => reject(new Error(src + ' missing'));
    document.head.append(s);
  });
}

let dispose = () => {};
export default {
  id: 'vault', icon: '🔒', title: { en: 'Vault', pt: 'Cofre', es: 'Bóveda' },
  async render(el, ctx) {
    dispose();
    const t = words[ctx.lang] || words.en;
    let alive = true, unlocked = false, exists = false, tab = 'files';
    let folder = null, query = '', selected = new Set(), otpQuery = '';
    let timer, otpTimer, tick, generation = 0, xhr, uploading = false, camera;
    const controllers = new Set(), urls = new Map();
    const cleanupURLs = () => { for (const url of urls.values()) URL.revokeObjectURL(url); urls.clear(); };
    const stopCamera = () => { camera?.getTracks().forEach(track => track.stop()); camera = null; };
    const abortRequests = () => { for (const controller of controllers) controller.abort(); controllers.clear(); if (xhr) xhr.abort(); };
    dispose = () => {
      alive = false; generation++; clearTimeout(timer); clearTimeout(otpTimer); clearInterval(tick); stopCamera();
      abortRequests(); cleanupURLs(); el.replaceChildren();
    };
    const node = (tag, text, attrs = {}) => {
      const n = document.createElement(tag);
      if (text !== undefined && text !== null) n.textContent = text;
      for (const [key, value] of Object.entries(attrs)) if (value !== undefined) n.setAttribute(key, value);
      return n;
    };
    const button = (text, fn, attrs = {}) => { const b = node('button', text, { type: 'button', ...attrs }); b.onclick = e => { e.stopPropagation(); run(fn); }; return b; };
    el.innerHTML = `<div class="vault-page"><div class="page-heading"><h1></h1><div class="vault-lockbar"></div></div>
      <p class="error vault-error" role="alert" hidden></p><p class="vault-notice muted" role="status"></p><div class="vault-content"></div></div>`;
    el.querySelector('h1').textContent = t.title;
    const content = el.querySelector('.vault-content'), error = el.querySelector('.vault-error'), notice = el.querySelector('.vault-notice');
    const lockbar = el.querySelector('.vault-lockbar');
    const fail = e => { if (alive && e?.name !== 'AbortError') { error.textContent = e?.message || t.error; error.hidden = false; } };
    async function run(fn) { error.hidden = true; try { await fn(); } catch (e) { fail(e); } }
    function activity() {
      clearTimeout(timer);
      if (unlocked && alive) timer = setTimeout(() => run(checkStatus), 15 * 60 * 1000 + 500);
    }
    function locked(automatic = false) {
      unlocked = false; generation++; clearTimeout(timer); clearTimeout(otpTimer); clearInterval(tick); stopCamera();
      abortRequests(); cleanupURLs();
      notice.textContent = automatic ? t.noActivity : t.locked;
      drawGate();
    }
    function responseError(status, data) {
      if (status === 423) { locked(true); return new Error(t.locked); }
      if (status === 403) return new Error(t.wrong);
      if (data.error === 'no kit') return new Error(t.noKit);
      const err = new Error(data.error || t.error); err.status = status; return err;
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
      lockbar.replaceChildren(); content.replaceChildren();
      const form = node('form', undefined, { class: 'card vault-gate' });
      if (!exists) form.append(node('p', t.warning, { class: 'notice' }));
      const pass = node('input', undefined, { type: 'password', required: '', minlength: '8', autocomplete: exists ? 'current-password' : 'new-password' });
      const label = node('label', t.pass, { class: 'field' }); label.append(pass); form.append(label);
      let repeat;
      if (!exists) {
        form.append(node('small', t.minimum));
        repeat = node('input', undefined, { type: 'password', required: '', minlength: '8', autocomplete: 'new-password' });
        const label2 = node('label', t.repeat, { class: 'field' }); label2.append(repeat); form.append(label2);
      }
      const submit = node('button', exists ? t.unlock : t.create, { type: 'submit', class: 'primary' }); form.append(submit);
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
      content.append(form, node('p', t.auto, { class: 'muted' }));
      pass.focus();
    }
    async function drawUnlocked() {
      if (!alive || !unlocked) return;
      const gen = ++generation;
      clearTimeout(otpTimer); clearInterval(tick); stopCamera();
      lockbar.replaceChildren(node('small', t.auto, { class: 'muted' }), button('🔒 ' + t.lock, async () => { await request('lock', {}); if (alive) locked(); }));
      content.replaceChildren();
      const tabs = node('div', undefined, { class: 'vault-tabs', role: 'tablist' });
      for (const id of ['files', 'otp', 'contacts']) {
        const b = button(t[id], async () => { if (uploading) return; tab = id; await drawUnlocked(); }, { role: 'tab', 'aria-selected': String(tab === id) });
        tabs.append(b);
      }
      const panel = node('div', undefined, { class: 'vault-panel' }); content.append(tabs, panel);
      panel.append(node('p', t.loading, { class: 'muted' }));
      if (tab === 'files') {
        const data = await request('items');
        if (alive && gen === generation) drawFiles(panel, data.items, data.folders || [], gen);
      } else if (tab === 'otp') {
        const data = await request('otp');
        if (alive && gen === generation) drawOtp(panel, data.accounts, gen);
      } else {
        const data = await request('contacts');
        if (alive && gen === generation) drawContacts(panel, data.contacts);
      }
    }

    // ---------- Files ----------
    function drawFiles(panel, items, folders, gen) {
      panel.replaceChildren();
      const byId = new Map(folders.map(f => [f.id, f]));
      if (folder && !byId.has(folder)) folder = null;
      const pathOf = id => { const out = []; let f = byId.get(id); while (f && out.length < 50) { out.unshift(f); f = byId.get(f.parent); } return out; };
      const count = id => folders.filter(f => f.parent === id).length + items.filter(i => (i.folder || null) === id).length;
      selected = new Set([...selected].filter(id => items.some(i => i.id === id)));

      // Toolbar: breadcrumb, search, new folder, upload
      const bar = node('div', undefined, { class: 'vault-toolbar' });
      const crumbs = node('nav', undefined, { class: 'vault-crumbs', 'aria-label': t.files });
      const crumb = (label, id) => {
        const b = button(label, async () => { folder = id; query = ''; selected.clear(); await drawUnlocked(); });
        dropTarget(b, id); return b;
      };
      crumbs.append(crumb('🔒 ' + t.vault, null));
      for (const f of pathOf(folder)) crumbs.append(node('span', '›', { 'aria-hidden': 'true' }), crumb(f.name, f.id));
      const search = node('input', undefined, { type: 'search', placeholder: t.search, 'aria-label': t.search, class: 'vault-search' }); search.value = query;
      const picker = node('input', undefined, { type: 'file', multiple: '', hidden: '' });
      const uploadBtn = button('⬆ ' + t.upload, () => picker.click(), { class: 'primary' });
      bar.append(crumbs, search, button('＋ ' + t.newFolder, async () => {
        const name = await ask(t.newFolder, t.folderName, '');
        if (name) { await request('folder-create', { name, parent: folder }); await drawUnlocked(); }
      }), uploadBtn, picker);
      const progress = node('div', undefined, { class: 'vault-progress', hidden: '' });
      const bulk = node('div', undefined, { class: 'vault-bulk', hidden: '' });
      const listBox = node('div', undefined, { class: 'vault-list-box' });
      panel.append(bar, progress, bulk, listBox, node('small', t.limit, { class: 'muted' }));

      async function uploads(files) {
        if (uploading || !alive || !files.length) return;
        uploading = true; uploadBtn.disabled = true; progress.hidden = false;
        const bar2 = node('progress', undefined, { max: '100', value: '0' }), label = node('span', '');
        const cancel = button(t.cancel, () => { if (xhr) xhr.abort(); });
        progress.replaceChildren(bar2, label, cancel);
        try {
          for (const file of files) {
            if (!alive || !unlocked) return;
            if (file.size > 200 * 1024 * 1024) throw new Error(`${file.name}: ${t.tooLarge}`);
            bar2.value = 0; label.textContent = `${t.uploading}: ${file.name} — 0%`;
            await new Promise((resolve, reject) => {
              const req = xhr = new XMLHttpRequest();
              const mime = file.type || 'application/octet-stream';
              req.open('POST', '/api/vault/upload?' + new URLSearchParams({ name: file.name, kind: kindOf(mime), mime, folder: folder || '' }));
              req.setRequestHeader('Content-Type', 'application/octet-stream');
              req.upload.onprogress = event => {
                if (event.lengthComputable && alive) { const p = Math.round(event.loaded * 100 / event.total); bar2.value = p; label.textContent = `${t.uploading}: ${file.name} — ${p}%`; }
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
          uploading = false;
          if (alive && unlocked) await drawUnlocked();
        }
      }
      picker.onchange = () => run(() => uploads([...picker.files]));
      // Drop files from the computer anywhere on the list.
      listBox.ondragover = e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); listBox.classList.add('drag'); } };
      listBox.ondragleave = e => { if (!listBox.contains(e.relatedTarget)) listBox.classList.remove('drag'); };
      listBox.ondrop = e => { if (!e.dataTransfer.files.length) return; e.preventDefault(); listBox.classList.remove('drag'); run(() => uploads([...e.dataTransfer.files])); };
      // Drag rows onto a folder row or a breadcrumb to move them.
      function dropTarget(target, id) {
        target.addEventListener('dragover', e => { if ([...e.dataTransfer.types].includes('text/x-vault')) { e.preventDefault(); target.classList.add('drop-ok'); } });
        target.addEventListener('dragleave', () => target.classList.remove('drop-ok'));
        target.addEventListener('drop', e => {
          const raw = e.dataTransfer.getData('text/x-vault'); if (!raw) return;
          e.preventDefault(); e.stopPropagation(); target.classList.remove('drop-ok');
          const data = JSON.parse(raw);
          run(async () => {
            if (data.folder) { if (data.folder !== id) await request('folder-move', { id: data.folder, parent: id }); }
            else await request('move', { ids: data.ids, folder: id });
            selected.clear(); await drawUnlocked();
          });
        });
      }

      const drawList = () => {
        listBox.replaceChildren();
        const q = query.trim().toLowerCase();
        const shownFolders = q ? folders.filter(f => f.name.toLowerCase().includes(q)) : folders.filter(f => (f.parent || null) === folder);
        const shownItems = q ? items.filter(i => i.name.toLowerCase().includes(q)) : items.filter(i => (i.folder || null) === folder);
        shownFolders.sort((a, b) => a.name.localeCompare(b.name, ctx.lang));
        shownItems.sort((a, b) => a.name.localeCompare(b.name, ctx.lang));
        if (!shownFolders.length && !shownItems.length) { listBox.append(node('p', q ? '—' : t.empty, { class: 'vault-empty' })); drawBulk(); return; }
        const table = node('table', undefined, { class: 'vault-table' });
        const head = node('tr');
        const all = node('input', undefined, { type: 'checkbox', 'aria-label': t.select });
        all.checked = shownItems.length > 0 && shownItems.every(i => selected.has(i.id));
        all.onchange = () => { for (const i of shownItems) all.checked ? selected.add(i.id) : selected.delete(i.id); drawList(); };
        const th0 = node('th'); th0.append(all);
        head.append(th0, node('th', t.name), node('th', t.kind, { class: 'col-kind' }), node('th', t.size, { class: 'col-size' }), node('th', t.added, { class: 'col-date' }), node('th', '', { 'aria-label': t.actions }));
        const thead = node('thead'); thead.append(head);
        const tbody = node('tbody'); table.append(thead, tbody);
        for (const f of shownFolders) {
          const tr = node('tr', undefined, { class: 'vault-folder', draggable: 'true' });
          const nameCell = node('td'), name = node('div', undefined, { class: 'col-name' }); nameCell.append(name);
          const open = button(`${ICON.folder} ${f.name}`, async () => { folder = f.id; query = ''; selected.clear(); await drawUnlocked(); }, { class: 'vault-name' });
          name.append(open); if (q) name.append(node('small', pathOf(f.parent).map(p => p.name).join(' › ') || t.vault, { class: 'muted vault-where' }));
          tr.append(node('td'), nameCell, node('td', '', { class: 'col-kind' }), node('td', t.items(count(f.id)), { class: 'col-size muted' }), node('td', '', { class: 'col-date' }),
            menuCell([
              [t.rename, async () => { const n = await ask(t.rename, t.folderName, f.name); if (n && n !== f.name) { await request('folder-rename', { id: f.id, name: n }); await drawUnlocked(); } }],
              [t.move, async () => { const to = await pickFolder(folders, f.id); if (to !== undefined) { await request('folder-move', { id: f.id, parent: to }); await drawUnlocked(); } }],
              [t.delete, async () => { if (confirm(t.confirmFolder + '\n' + f.name)) { await request('folder-delete', { id: f.id }); await drawUnlocked(); } }, 'danger'],
            ]));
          tr.ondragstart = e => { e.dataTransfer.setData('text/x-vault', JSON.stringify({ folder: f.id })); e.dataTransfer.effectAllowed = 'move'; };
          dropTarget(tr, f.id);
          tbody.append(tr);
        }
        const photos = [];
        for (const item of shownItems) {
          const tr = node('tr', undefined, { draggable: 'true' });
          if (selected.has(item.id)) tr.classList.add('selected');
          const box = node('input', undefined, { type: 'checkbox', 'aria-label': t.select + ' ' + item.name }); box.checked = selected.has(item.id);
          box.onchange = () => { box.checked ? selected.add(item.id) : selected.delete(item.id); tr.classList.toggle('selected', box.checked); drawBulk(); };
          const c0 = node('td'); c0.append(box);
          const nameCell = node('td'), name = node('div', undefined, { class: 'col-name' }); nameCell.append(name);
          const icon = node('span', ICON[item.kind] || ICON.other, { class: 'vault-icon', 'aria-hidden': 'true' });
          if (item.mime.startsWith('image/')) { const img = node('img', undefined, { alt: '', class: 'vault-thumb' }); icon.replaceChildren(img); photos.push({ item, img }); }
          const link = node('a', item.name, { href: '/api/vault/file/' + item.id, target: '_blank', rel: 'noopener noreferrer', class: 'vault-name' });
          link.onclick = () => activity();
          name.append(icon, link);
          if (q) name.append(node('small', pathOf(item.folder || null).map(p => p.name).join(' › ') || t.vault, { class: 'muted vault-where' }));
          const date = item.added ? new Date(item.added).toLocaleDateString(ctx.lang) : '';
          tr.append(c0, nameCell, node('td', t[item.kind] || item.kind, { class: 'col-kind muted' }), node('td', size(item.size), { class: 'col-size muted' }), node('td', date, { class: 'col-date muted' }),
            menuCell([
              [t.open, () => { window.open('/api/vault/file/' + item.id, '_blank', 'noopener'); activity(); }],
              [t.download, async () => { const url = await fileURL(item); if (!alive || !unlocked) return; const a = node('a', '', { href: url, download: item.name }); el.append(a); a.click(); a.remove(); }],
              [t.rename, async () => { const n = await ask(t.rename, t.name, item.name); if (n && n !== item.name) { await request('rename', { id: item.id, name: n }); await drawUnlocked(); } }],
              [t.move, async () => { const to = await pickFolder(folders); if (to !== undefined) { await request('move', { ids: [item.id], folder: to }); await drawUnlocked(); } }],
              [t.delete, async () => { if (!confirm(t.confirmFile + '\n' + item.name)) return; await request('delete', { id: item.id }); forget(item.id); await drawUnlocked(); }, 'danger'],
            ]));
          tr.ondragstart = e => {
            const ids = selected.has(item.id) ? [...selected] : [item.id];
            e.dataTransfer.setData('text/x-vault', JSON.stringify({ ids })); e.dataTransfer.effectAllowed = 'move';
          };
          tbody.append(tr);
        }
        listBox.append(table);
        drawBulk();
        // Thumbnails: a few at a time, they are decrypted from a slow USB drive.
        let next = 0;
        const worker = async () => {
          while (next < photos.length && alive && gen === generation) {
            const { item, img } = photos[next++];
            try { const url = await fileURL(item); if (alive && gen === generation && img.isConnected) img.src = url; } catch (e) { fail(e); }
          }
        };
        for (let i = 0; i < Math.min(3, photos.length); i++) void worker();
      };
      function drawBulk() {
        bulk.hidden = !selected.size; if (!selected.size) return;
        bulk.replaceChildren(node('strong', t.selected(selected.size)),
          button(t.move, async () => { const to = await pickFolder(folders); if (to !== undefined) { await request('move', { ids: [...selected], folder: to }); selected.clear(); await drawUnlocked(); } }),
          button(t.delete, async () => { if (!confirm(t.confirmFiles(selected.size))) return; for (const id of [...selected]) { await request('delete', { id }); forget(id); } selected.clear(); await drawUnlocked(); }, { class: 'danger' }),
          button(t.cancel, () => { selected.clear(); drawList(); }));
      }
      let searchTimer;
      search.oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { query = search.value; drawList(); }, 150); };
      drawList();
    }
    const size = bytes => bytes < 1024 ? `${bytes} B` : bytes < 1048576 ? `${(bytes / 1024).toLocaleString(ctx.lang, { maximumFractionDigits: 0 })} KB`
      : `${(bytes / 1048576).toLocaleString(ctx.lang, { maximumFractionDigits: 1 })} MB`;
    const forget = id => { if (urls.has(id)) { URL.revokeObjectURL(urls.get(id)); urls.delete(id); } };
    function menuCell(entries) {
      const td = node('td', undefined, { class: 'col-menu' });
      const details = node('details', undefined, { class: 'vault-menu' });
      const summary = node('summary', '⋯', { 'aria-label': t.actions, title: t.actions });
      const list = node('div', undefined, { class: 'vault-menu-list' });
      for (const [label, fn, cls] of entries) list.append(button(label, async () => { details.open = false; await fn(); }, cls ? { class: cls } : {}));
      details.append(summary, list); td.append(details);
      details.addEventListener('toggle', () => { if (details.open) for (const other of el.querySelectorAll('.vault-menu[open]')) if (other !== details) other.open = false; });
      return td;
    }
    function dialog(title, build) {
      return new Promise(resolve => {
        const dlg = node('dialog', undefined, { class: 'vault-dialog' });
        const form = node('form', undefined, { method: 'dialog', class: 'dlg' });
        form.append(node('h2', title)); dlg.append(form); el.append(dlg);
        const done = value => { dlg.close(); dlg.remove(); resolve(value); };
        build(form, done);
        dlg.addEventListener('cancel', () => done(undefined));
        dlg.showModal();
      });
    }
    function ask(title, label, value) {
      return dialog(title, (form, done) => {
        const input = node('input', undefined, { type: 'text', maxlength: '200', required: '' }); input.value = value;
        const l = node('label', label, { class: 'field' }); l.append(input);
        const row = node('div', undefined, { class: 'actions' });
        row.append(node('button', t.save, { type: 'submit', class: 'primary' }), button(t.cancel, () => done(undefined)));
        form.append(l, row);
        form.onsubmit = e => { e.preventDefault(); done(input.value.trim() || undefined); };
        setTimeout(() => { input.focus(); input.select(); });
      });
    }
    // → folder id, null for the top level, or undefined if cancelled. `except` hides a folder and its children.
    function pickFolder(folders, except) {
      const hidden = new Set(except ? [except] : []);
      let grew = true; while (grew) { grew = false; for (const f of folders) if (hidden.has(f.parent) && !hidden.has(f.id)) { hidden.add(f.id); grew = true; } }
      return dialog(t.moveTitle, (form, done) => {
        const list = node('div', undefined, { class: 'vault-tree' });
        const add = (id, label, depth) => {
          const b = button(label, () => done(id), { class: 'vault-tree-item' }); b.style.paddingLeft = (12 + depth * 18) + 'px'; list.append(b);
          for (const f of folders.filter(x => (x.parent || null) === id && !hidden.has(x.id)).sort((a, b2) => a.name.localeCompare(b2.name, ctx.lang)))
            add(f.id, `${ICON.folder} ${f.name}`, depth + 1);
        };
        add(null, '🔒 ' + t.vault, 0);
        const row = node('div', undefined, { class: 'actions' }); row.append(button(t.cancel, () => done(undefined)));
        form.append(list, row);
      });
    }
    async function fileURL(item) {
      if (urls.has(item.id)) return urls.get(item.id);
      const blob = await request('file/' + item.id, undefined, false, true);
      if (!alive || !unlocked) throw new DOMException('Aborted', 'AbortError');
      if (!urls.has(item.id)) urls.set(item.id, URL.createObjectURL(blob));
      return urls.get(item.id);
    }

    // ---------- 2FA ----------
    function drawOtp(panel, accounts, gen) {
      panel.replaceChildren();
      const bar = node('div', undefined, { class: 'vault-toolbar' });
      const filter = node('input', undefined, { type: 'search', placeholder: t.filterOtp, 'aria-label': t.filterOtp, class: 'vault-search' }); filter.value = otpQuery;
      bar.append(filter, button('＋ ' + t.addAccount, addAccount, { class: 'primary' }), button('⬇ ' + t.import, importDialog),
        button(t.exportAll, exportAll, accounts.length ? {} : { disabled: '' }));
      panel.append(node('p', t.otpIntro, { class: 'muted vault-intro' }), bar);
      const grid = node('div', undefined, { class: 'otp-grid' }); panel.append(grid);
      const rows = [];
      const draw = () => {
        grid.replaceChildren(); rows.length = 0;
        const q = otpQuery.trim().toLowerCase();
        const shown = accounts.filter(a => !q || (a.issuer + ' ' + a.account).toLowerCase().includes(q))
          .sort((a, b) => (a.issuer || a.account).localeCompare(b.issuer || b.account, ctx.lang));
        if (!accounts.length) { grid.append(node('p', t.noOtp, { class: 'vault-empty' })); return; }
        for (const a of shown) {
          const card = node('article', undefined, { class: 'card otp-card' });
          const head = node('div', undefined, { class: 'otp-head' });
          const names = node('div'); names.append(node('strong', a.issuer || a.account), node('small', a.issuer ? a.account : '', { class: 'muted' }));
          head.append(names, menuCell([
            [t.showQR, () => showQR(a.id)],
            [t.edit, () => editAccount(a)],
            [t.delete, async () => { if (!confirm(`${t.delete}: ${a.issuer} ${a.account}?`)) return; await request('otp-delete', { id: a.id }); await drawUnlocked(); }, 'danger'],
          ]).firstChild);
          card.append(head);
          if (a.type === 'totp') {
            const code = node('button', '', { type: 'button', class: 'otp-code', title: t.copy });
            const meta = node('div', undefined, { class: 'otp-meta' });
            const ring = node('span', undefined, { class: 'otp-timer' }), next = node('small', '', { class: 'muted' });
            meta.append(ring, next);
            code.onclick = () => copy(code.dataset.code, code);
            card.append(code, meta);
            rows.push({ a, code, ring, next });
          } else {
            const code = node('button', '••• •••', { type: 'button', class: 'otp-code', title: t.copy });
            code.onclick = () => code.dataset.code && copy(code.dataset.code, code);
            card.append(code, node('small', t.counter, { class: 'muted' }), button(t.nextCode, async () => {
              const r = await request('otp-next', { id: a.id }); code.dataset.code = r.code; code.textContent = group(r.code);
            }));
          }
          if (a.note) card.append(node('p', a.note, { class: 'muted otp-note' }));
          grid.append(card);
        }
        paint();
      };
      const fetchedAt = Date.now();
      function paint() {
        const elapsed = (Date.now() - fetchedAt) / 1000;
        for (const r of rows) {
          const left = r.a.remaining - elapsed, current = left > 0 ? r.a.code : r.a.next;
          const secs = left > 0 ? Math.ceil(left) : Math.ceil(left + r.a.period);
          r.code.dataset.code = current; r.code.textContent = group(current);
          r.ring.style.setProperty('--p', String(secs / r.a.period)); r.ring.textContent = secs;
          r.ring.classList.toggle('low', secs <= 5);
          r.next.textContent = left > 0 && secs <= 5 ? `${t.next}: ${group(r.a.next)}` : '';
        }
      }
      clearInterval(tick); tick = setInterval(() => { if (alive && gen === generation) paint(); }, 1000);
      // Fetch fresh codes just after the soonest one rolls over (its "next" covers the moment in between).
      const soonest = Math.min(...accounts.filter(a => a.type === 'totp').map(a => a.remaining), 3600);
      clearTimeout(otpTimer);
      if (accounts.some(a => a.type === 'totp')) otpTimer = setTimeout(() => run(async () => {
        if (!alive || gen !== generation || tab !== 'otp') return;
        const data = await request('otp'); if (alive && gen === generation) { accounts = data.accounts; drawOtp(panel, accounts, gen); }
      }), soonest * 1000 + 300);
      filter.oninput = () => { otpQuery = filter.value; draw(); };
      draw();
    }
    const group = code => code.length === 6 ? code.slice(0, 3) + ' ' + code.slice(3) : code.length === 8 ? code.slice(0, 4) + ' ' + code.slice(4) : code;
    async function copy(text, target) {
      try { await navigator.clipboard.writeText(text); const old = target.title; target.classList.add('copied'); target.title = t.copied; ctx.toast(t.copied);
        setTimeout(() => { target.classList.remove('copied'); target.title = old; }, 1200); }
      catch { fail(new Error(t.error)); }
    }
    function addAccount() {
      return dialog(t.addAccount, (form, done) => {
        const field = (label, attrs, help) => { const i = node('input', undefined, attrs); const l = node('label', label, { class: 'field' }); l.append(i); if (help) l.append(node('small', help, { class: 'muted' })); form.append(l); return i; };
        const issuer = field(t.issuer, { type: 'text', maxlength: '300' });
        const account = field(t.account, { type: 'text', maxlength: '300' });
        const secret = field(t.secret, { type: 'text', required: '', autocomplete: 'off', spellcheck: 'false', class: 'mono' }, t.secretHelp);
        const adv = node('details'); adv.append(node('summary', t.advanced));
        const sel = (label, options, value) => { const s = node('select'); for (const o of options) s.append(node('option', String(o), { value: String(o) })); s.value = String(value); const l = node('label', label, { class: 'field' }); l.append(s); adv.append(l); return s; };
        const digits = sel(t.digits, [6, 7, 8], 6), period = sel(t.period, [30, 60, 15], 30), algorithm = sel(t.algorithm, ['SHA1', 'SHA256', 'SHA512'], 'SHA1');
        form.append(adv);
        const msg = node('p', '', { class: 'error', hidden: '' }); form.append(msg);
        const row = node('div', undefined, { class: 'actions' }); row.append(node('button', t.save, { type: 'submit', class: 'primary' }), button(t.cancel, () => done()));
        form.append(row);
        form.onsubmit = e => {
          e.preventDefault(); msg.hidden = true;
          request('otp-add', { entry: { issuer: issuer.value, account: account.value, secret: secret.value, digits: +digits.value, period: +period.value, algorithm: algorithm.value } })
            .then(r => { notice.textContent = t.imported(r.added, r.duplicates, 0); done(); return drawUnlocked(); })
            .catch(err => { msg.textContent = err.status === 400 ? t.badEntry : err.message; msg.hidden = false; });
        };
        setTimeout(() => issuer.focus());
      });
    }
    function editAccount(a) {
      return dialog(t.edit, (form, done) => {
        const field = (label, value, tag = 'input') => { const i = node(tag, undefined, tag === 'input' ? { type: 'text', maxlength: '300' } : { rows: '3', maxlength: '10000' }); i.value = value; const l = node('label', label, { class: 'field' }); l.append(i); form.append(l); return i; };
        const issuer = field(t.issuer, a.issuer), account = field(t.account, a.account), note = field(t.note, a.note, 'textarea');
        const row = node('div', undefined, { class: 'actions' }); row.append(node('button', t.save, { type: 'submit', class: 'primary' }), button(t.cancel, () => done()));
        form.append(row);
        form.onsubmit = e => { e.preventDefault(); run(async () => { await request('otp-update', { id: a.id, issuer: issuer.value, account: account.value, note: note.value }); done(); await drawUnlocked(); }); };
      });
    }
    function importDialog() {
      return dialog(t.importTitle, (form, done) => {
        form.append(node('p', t.importHelp, { class: 'muted' }));
        const text = node('textarea', undefined, { rows: '5', placeholder: t.pasteHere, 'aria-label': t.pasteHere, spellcheck: 'false', class: 'mono' });
        const file = node('input', undefined, { type: 'file', accept: '.txt,.csv,.json,.2fas,.aegis,.kdbx,text/*,application/json,image/*', 'aria-label': t.chooseFile });
        const fileLabel = node('label', t.chooseFile, { class: 'field' }); fileLabel.append(file);
        const video = node('video', undefined, { class: 'otp-video', playsinline: '', muted: '', hidden: '' });
        const scanBtn = button('📷 ' + t.scan, () => camera ? stop() : scan());
        const msg = node('p', '', { class: 'error', hidden: '' });
        const row = node('div', undefined, { class: 'actions' });
        const go = node('button', t.import, { type: 'submit', class: 'primary' });
        row.append(go, scanBtn, button(t.cancel, () => { stop(); done(); }));
        form.append(text, fileLabel, video, msg, row);
        const say = m => { msg.textContent = m; msg.hidden = !m; };
        const decodeImage = async blob => {
          await loadScript('/vendor/jsQR.js');
          const bmp = await createImageBitmap(blob), c = document.createElement('canvas');
          const scale = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
          c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
          const g = c.getContext('2d'); g.drawImage(bmp, 0, 0, c.width, c.height);
          const found = window.jsQR(g.getImageData(0, 0, c.width, c.height).data, c.width, c.height);
          return found?.data || '';
        };
        file.onchange = () => run(async () => {
          const f = file.files[0]; if (!f) return; say('');
          if (/\.kdbx$/i.test(f.name)) { file.value = ''; return say(t.kdbx); }
          if (f.type.startsWith('image/')) { const data = await decodeImage(f); if (!data) return say(t.noQR); text.value = (text.value ? text.value + '\n' : '') + data; }
          else text.value = (text.value ? text.value + '\n' : '') + await f.text();
          file.value = '';
        });
        function stop() { stopCamera(); video.hidden = true; video.srcObject = null; scanBtn.textContent = '📷 ' + t.scan; }
        async function scan() {
          say('');
          try {
            await loadScript('/vendor/jsQR.js');
            camera = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
          } catch (err) { return say(err.message || t.error); }
          video.srcObject = camera; video.hidden = false; await video.play(); scanBtn.textContent = t.stopScan;
          const c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true });
          const loop = () => {
            if (!camera || !alive) return;
            if (video.videoWidth) {
              c.width = video.videoWidth; c.height = video.videoHeight; g.drawImage(video, 0, 0);
              const found = window.jsQR(g.getImageData(0, 0, c.width, c.height).data, c.width, c.height);
              if (found?.data && /^otpauth/i.test(found.data)) { text.value = (text.value ? text.value + '\n' : '') + found.data; stop(); return; }
            }
            requestAnimationFrame(loop);
          };
          loop();
        }
        form.onsubmit = e => {
          e.preventDefault(); say('');
          request('otp-add', { text: text.value })
            .then(r => { text.value = ''; stop(); notice.textContent = t.imported(r.added, r.duplicates, r.unreadable); done(); return drawUnlocked(); })
            .catch(err => say(err.status === 400 ? t.noLinks : err.message));
        };
        form.closest('dialog').addEventListener('close', stop);
      });
    }
    async function showQR(id) {
      await loadScript('/vendor/qrcode.js');
      const [a] = (await request('otp-secret', { id })).accounts;
      return dialog(t.qrTitle, (form, done) => {
        const qr = window.qrcode(0, 'M'); qr.addData(a.uri); qr.make();
        const box = node('div', undefined, { class: 'otp-qr' }); box.innerHTML = qr.createSvgTag({ cellSize: 6, margin: 4, scalable: true });
        form.append(node('p', `${a.issuer} ${a.account}`.trim(), { class: 'otp-qr-name' }), box, node('p', t.qrHelp, { class: 'muted' }));
        const secret = node('code', a.secret.replace(/(.{4})/g, '$1 ').trim(), { class: 'otp-secret' });
        const row = node('div', undefined, { class: 'actions' });
        row.append(button(t.copy + ' ' + t.secret.toLowerCase(), () => copy(a.secret, secret)), node('button', 'OK', { type: 'submit', class: 'primary' }));
        form.append(secret, row);
        form.onsubmit = e => { e.preventDefault(); done(); };
      });
    }
    function exportAll() {
      return dialog(t.exportAll, (form, done) => {
        form.append(node('p', t.exportWarn, { class: 'notice' }));
        const row = node('div', undefined, { class: 'actions' });
        row.append(node('button', t.exportGo, { type: 'submit', class: 'primary' }), button(t.cancel, () => done()));
        form.append(row);
        form.onsubmit = e => {
          e.preventDefault();
          run(async () => {
            const { accounts } = await request('otp-secret', {});
            const blob = new Blob([accounts.map(a => a.uri).join('\n') + '\n'], { type: 'text/plain' });
            const url = URL.createObjectURL(blob), link = node('a', '', { href: url, download: 'survival-drive-2fa.txt' });
            el.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
            done();
          });
        };
      });
    }

    // ---------- Contacts ----------
    function drawContacts(panel, contacts) {
      panel.replaceChildren();
      panel.append(node('p', t.exportHelp, { class: 'muted vault-intro' }));
      const vcf = node('input', undefined, { type: 'file', accept: '.vcf,text/vcard,text/x-vcard', multiple: '', hidden: '' });
      const folder = node('input', undefined, { type: 'file', webkitdirectory: '', hidden: '' });
      const bar = node('div', undefined, { class: 'vault-toolbar' });
      const busy = on => { for (const b of bar.querySelectorAll('button')) b.disabled = on; };
      bar.append(button('⬇ ' + t.importVcf, () => vcf.click(), { class: 'primary' }), button('⬇ ' + t.importAbbu, () => folder.click()), vcf, folder);
      panel.append(bar, node('small', t.dropContacts + ' ' + t.skipped, { class: 'muted' }));
      // [{path, file}] from a picked or dropped folder/files → import every vCard and Apple Contacts database found.
      async function importFiles(list) {
        if (list.some(f => /\.abbu$/i.test(f.path) && !f.file.size)) throw new Error(t.abbuPick);
        const cards = list.filter(f => /\.vcf$/i.test(f.path));
        const dbs = list.filter(f => /(^|\/)AddressBook-v22\.abcddb$/.test(f.path));
        if (!cards.length && !dbs.length) throw new Error(list.some(f => /\.abbu(\/|$)/i.test(f.path)) ? t.noAbbu : t.abbuPick);
        busy(true); notice.textContent = t.importing;
        let added = 0;
        try {
          for (const c of cards) added += (await request('import-vcf', c.file, true)).added;
          for (const d of dbs) {
            const wal = list.find(f => f.path === d.path + '-wal');
            added += (await request('import-abbu?db=' + d.file.size, new Blob(wal ? [d.file, wal.file] : [d.file]), true)).added;
          }
        } finally { busy(false); }
        if (alive) { notice.textContent = t.contactsAdded + ' ' + added; await drawUnlocked(); }
      }
      vcf.onchange = () => run(async () => { const list = [...vcf.files].map(file => ({ path: file.name, file })); vcf.value = ''; await importFiles(list); });
      folder.onchange = () => run(async () => { const list = [...folder.files].map(file => ({ path: file.webkitRelativePath || file.name, file })); folder.value = ''; await importFiles(list); });
      const walk = async (entry, prefix = '') => {
        if (entry.isFile) return [{ path: prefix + entry.name, file: await new Promise((ok, no) => entry.file(ok, no)) }];
        const reader = entry.createReader(), out = []; let batch;
        do {
          batch = await new Promise((ok, no) => reader.readEntries(ok, no));
          for (const e of batch) if (e.isFile || !/_EXTERNAL_DATA|Images|Metadata/.test(e.name)) out.push(...await walk(e, prefix + entry.name + '/'));
        } while (batch.length);
        return out;
      };
      panel.ondragover = e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); panel.classList.add('drag'); } };
      panel.ondragleave = e => { if (!panel.contains(e.relatedTarget)) panel.classList.remove('drag'); };
      panel.ondrop = e => {
        e.preventDefault(); panel.classList.remove('drag');
        const entries = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean);
        run(async () => { const list = []; for (const entry of entries) list.push(...await walk(entry)); await importFiles(list); });
      };
      if (!contacts.length) { panel.append(node('p', t.noContacts, { class: 'vault-empty' })); return; }
      const form = node('form');
      const edits = [];
      const table = node('table', undefined, { class: 'vault-table vault-contacts' });
      const head = node('tr'); head.append(node('th', t.name), node('th', t.phone), node('th', t.relation), node('th', t.note), node('th', '', { 'aria-label': t.remove }));
      const thead = node('thead'); thead.append(head); const tbody = node('tbody'); table.append(thead, tbody);
      const filter = node('input', undefined, { type: 'search', placeholder: t.filterContacts, 'aria-label': t.filterContacts, class: 'vault-search' });
      filter.oninput = () => { const q = filter.value.trim().toLowerCase(); for (const r of edits) r.tr.hidden = !!q && !(r.contact.name + ' ' + r.contact.phone).toLowerCase().includes(q); };
      panel.append(filter);
      for (const contact of contacts) {
        const tr = node('tr');
        const relation = node('input', undefined, { type: 'text', maxlength: '10000', 'aria-label': t.relation }); relation.value = contact.relation;
        const note = node('input', undefined, { type: 'text', maxlength: '10000', 'aria-label': t.note }); note.value = contact.note;
        const c3 = node('td'); c3.append(relation); const c4 = node('td'); c4.append(note);
        const entry = { contact, relation, note, tr, removed: false };
        const c5 = node('td', undefined, { class: 'col-menu' });
        const rm = button('✕', () => { entry.removed = !entry.removed; tr.classList.toggle('removed', entry.removed); rm.title = entry.removed ? t.removed : t.remove; }, { title: t.remove, 'aria-label': t.remove + ' ' + (contact.name || contact.phone), class: 'vault-remove' });
        c5.append(rm);
        tr.append(node('td', contact.name || '—'), node('td', contact.phone, { class: 'muted' }), c3, c4, c5); tbody.append(tr);
        edits.push(entry);
      }
      const save = node('button', t.saveChanges, { type: 'submit', class: 'primary' });
      form.append(table, save);
      form.onsubmit = event => {
        event.preventDefault(); run(async () => {
          save.disabled = true;
          try {
            await request('contacts', { contacts: edits.filter(e => !e.removed).map(({ contact, relation, note }) => ({ ...contact, relation: relation.value, note: note.value })) });
            if (alive) { notice.textContent = t.saved; if (edits.some(e => e.removed)) await drawUnlocked(); }
          } finally { save.disabled = false; }
        });
      };
      panel.append(form);
    }
    content.append(node('p', t.loading, { class: 'muted' }));
    await run(checkStatus);
    if (alive && !content.children.length) content.append(button(t.retry, checkStatus));
  },
  destroy() { dispose(); dispose = () => {}; },
};
