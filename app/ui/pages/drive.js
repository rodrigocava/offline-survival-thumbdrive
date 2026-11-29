import {esc,placeName} from '../app.js';
export default {
 id:'drive',icon:'💾',title:{en:'Drive',pt:'Pendrive',es:'USB'},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es}),s=await ctx.status(),c=s.config || {};
  el.innerHTML=`<h1>${tr('Your Survival Drive','Seu Survival Drive','Tu Survival Drive')}</h1><section class="card"><dl class="metadata"><dt>${tr('Place','Local','Lugar')}</dt><dd>${esc(placeName(c))}</dd><dt>${tr('Kit language','Idioma do kit','Idioma del kit')}</dt><dd>${esc(c.lang || '—')}</dd><dt>${tr('Last updated','Última atualização','Última actualización')}</dt><dd>${esc(c.updated || '—')}</dd><dt>${tr('App version','Versão do app','Versión de la app')}</dt><dd>${esc(s.app_version || '—')}</dd><dt>${tr('Platform','Plataforma','Plataforma')}</dt><dd>${esc(s.platform || '—')}</dd><dt>RAM</dt><dd>${esc(s.ram_gb ?? '—')} GB</dd></dl></section>
  <section class="card"><h2>${tr('Keep the kit ready','Mantenha o kit pronto','Mantén el kit listo')}</h2><p>${tr('Updating needs internet and stops the AI, library and routes while it runs. It uses the choices saved for this kit.','Atualizar precisa de internet e para a IA, a biblioteca e as rotas durante o processo. Usa as escolhas salvas neste kit.','Actualizar necesita internet y detiene la IA, la biblioteca y las rutas durante el proceso. Usa las opciones guardadas en este kit.')}</p><div class="actions"><button class="primary" id="update-all">${tr('Update everything','Atualizar tudo','Actualizar todo')}</button><a class="button" href="/setup">${tr('Setup and progress','Configuração e progresso','Configuración y progreso')}</a></div><p id="update-result" role="status"></p></section>
  <section class="card"><h2>${tr('Get help','Obter ajuda','Obtener ayuda')}</h2><p>${tr('Copy the kit diagnostics to share with someone helping you. Includes setup state, service status and recent logs.','Copie o diagnóstico do kit para compartilhar com quem ajuda você. Inclui configuração, estado dos serviços e logs recentes.','Copia el diagnóstico del kit para compartirlo con quien te ayuda. Incluye configuración, estado de servicios y registros recientes.')}</p><button id="copy-diagnostics">${tr('Copy diagnostics','Copiar diagnóstico','Copiar diagnóstico')}</button><p id="diagnostics-result" role="status"></p><textarea id="diagnostics-text" readonly hidden aria-label="${tr('Diagnostics to copy','Diagnóstico para copiar','Diagnóstico para copiar')}"></textarea></section>`;
  const $=s=>el.querySelector(s);
  $('#update-all').onclick=async()=>{const button=$('#update-all');button.disabled=true;try{
   await ctx.api('/api/update',{});$('#update-result').innerHTML=`${tr('Update started.','Atualização iniciada.','Actualización iniciada.')} <a href="/setup">${tr('View progress','Ver progresso','Ver progreso')}</a>`;
  }catch(e){$('#update-result').textContent=e.message;button.disabled=false;}};
  $('#copy-diagnostics').onclick=async()=>{const button=$('#copy-diagnostics');button.disabled=true;try{
   const response=await fetch('/diagnostics',{cache:'no-store'});if(!response.ok)throw new Error(`${response.status} ${response.statusText}`);const text=await response.text();
   try{await navigator.clipboard.writeText(text);$('#diagnostics-result').textContent=tr('Diagnostics copied.','Diagnóstico copiado.','Diagnóstico copiado.');}
   catch{const area=$('#diagnostics-text');area.hidden=false;area.value=text;area.focus();area.select();$('#diagnostics-result').textContent=tr('Select and copy this text.','Selecione e copie este texto.','Selecciona y copia este texto.');}
  }catch(e){$('#diagnostics-result').textContent=e.message;}finally{button.disabled=false;}};
 }
};
