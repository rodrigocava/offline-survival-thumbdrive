// "Print the paper kit" dialog: choose what goes in, then POST /api/printkit and open the PDF.
// Used by Tips, Home and Drive. Home location comes from this browser (Home page); contacts from the vault if unlocked.
import { esc, home } from '../app.js';

const PARTS = [
  ['numbers', { en: 'Emergency numbers', pt: 'Números de emergência', es: 'Números de emergencia' }],
  ['services', { en: 'Nearest hospitals, pharmacies and shelters to home', pt: 'Hospitais, farmácias e abrigos mais perto de casa', es: 'Hospitales, farmacias y refugios más cerca de casa' }],
  ['contacts', { en: 'Emergency contacts (vault contacts with a Relation; unlock the vault first)', pt: 'Contatos de emergência (contatos do cofre com Relação; desbloqueie o cofre antes)', es: 'Contactos de emergencia (contactos de la bóveda con Relación; desbloquee la bóveda antes)' }],
  ['plan', { en: 'Family emergency plan to fill in', pt: 'Plano de emergência da família para preencher', es: 'Plan de emergencia familiar para llenar' }],
  ['guides', { en: 'Quick guides (CPR, bleeding, burns, fire, flood…)', pt: 'Guias rápidos (RCP, sangramento, queimaduras, incêndio, enchente…)', es: 'Guías rápidas (RCP, sangrado, quemaduras, incendio, inundación…)' }],
  ['lists', { en: 'Checklists (water, food, go-bag, documents…)', pt: 'Listas (água, comida, mochila, documentos…)', es: 'Listas (agua, comida, mochila, documentos…)' }],
  ['tips', { en: 'Keeping the kit working', pt: 'Como manter o kit funcionando', es: 'Cómo mantener el kit funcionando' }],
];

export function openPrintKit(ctx) {
  const t = ctx.t, tr = (en, pt, es) => t({ en, pt, es });
  document.getElementById('printkit-dialog')?.remove();
  const h = home();
  const dlg = document.createElement('dialog'); dlg.id = 'printkit-dialog';
  dlg.innerHTML = `<form method="dialog" class="dlg">
    <h2>🖨 ${esc(tr('Print the paper kit', 'Imprimir o kit em papel', 'Imprimir el kit en papel'))}</h2>
    <p class="muted">${esc(tr('One PDF with what matters when there is no power. Print it now and after each update; keep a copy at home and one in the go-bag.',
      'Um PDF com o que importa quando falta energia. Imprima agora e após cada atualização; guarde uma cópia em casa e outra na mochila.',
      'Un PDF con lo importante cuando no hay electricidad. Imprímalo ahora y después de cada actualización; guarde una copia en casa y otra en la mochila.'))}</p>
    <fieldset><legend>${esc(tr('Include', 'Incluir', 'Incluir'))}</legend>
      ${PARTS.map(([id, label]) => `<label class="check"><input type="checkbox" name="part" value="${id}" checked> ${esc(t(label))}</label>`).join('')}
    </fieldset>
    ${h ? '' : `<p class="notice">${esc(tr('No home location yet: set it on the Home page to list the nearest places.', 'Ainda sem localização de casa: defina-a na página Início para listar os lugares mais próximos.', 'Aún sin ubicación de casa: defínala en la página Inicio para listar los lugares más cercanos.'))}</p>`}
    <label class="field">${esc(tr('Paper', 'Papel', 'Papel'))}<select name="paper"><option value="A4">A4</option><option value="letter">Letter</option></select></label>
    <p class="error" hidden></p>
    <div class="actions"><button type="submit" class="primary" value="go">${esc(tr('Make the PDF', 'Gerar o PDF', 'Generar el PDF'))}</button>
      <button type="button" data-close>${esc(tr('Cancel', 'Cancelar', 'Cancelar'))}</button></div></form>`;
  document.body.append(dlg);
  const form = dlg.querySelector('form'), err = dlg.querySelector('.error'), go = dlg.querySelector('[value=go]');
  dlg.querySelector('[data-close]').onclick = () => dlg.close();
  dlg.addEventListener('close', () => dlg.remove());
  form.onsubmit = async e => {
    e.preventDefault(); err.hidden = true; go.disabled = true;
    const label = go.textContent; go.textContent = tr('Making the PDF…', 'Gerando o PDF…', 'Generando el PDF…');
    try {
      const parts = [...form.querySelectorAll('[name=part]:checked')].map(i => i.value);
      const res = await fetch('/api/printkit', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lang: ctx.lang, paper: form.paper.value, parts, home: h }) });
      if (!res.ok) { let m = res.statusText; try { m = (await res.json()).error || m; } catch {} throw new Error(m); }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a'); a.href = url; a.download = 'survival-kit.pdf'; document.body.append(a); a.click(); a.remove();
      window.open(url, '_blank', 'noopener');
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      dlg.close();
    } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    finally { go.disabled = false; go.textContent = label; }
  };
  dlg.showModal();
}
