import { categoryLabel, esc, norm, setHome, setLang, suggestions, placeName, language3, kiwixPath } from '../app.js';
import {catalog, titleSuggestions, parseSearch} from './library.js';
import { loadGuides } from './tips.js';
let cleanup = () => {};
let history = [], transcript = '';
export default {
  id: 'assistant', icon: '💬', title: {en:'Assistant',pt:'Assistente',es:'Asistente'},
  destroy() { cleanup(); },
  async render(el, ctx) {
const T = {
  pt: {
    welcome: "Como posso ajudar?",
    welcomeSub: "Funciona sem internet. Pesquisa na biblioteca, encontra serviços e traça rotas.",
    placeholder: "Pergunte qualquer coisa…  (Enter envia, Shift+Enter quebra linha)",
    send: "Enviar", stop: "Parar", newChat: "Nova conversa",
    update: "Atualizar", updateConfirm: "Atualizar tudo agora? Precisa de internet. Mapas, biblioteca, IA e o próprio app são baixados de novo onde houver versão mais nova; os serviços param durante a atualização.",
    note: "A IA pode errar. Confira doses e endereços.",
    model: "IA", library: "Biblioteca", routes: "Rotas",
    st: { ready: "pronta", loading: "carregando…", starting: "iniciando…", missing: "não instalada", error: "erro", up: "ok", down: "desligada" },
    settings: "Configurações", lang: "Idioma", home: "Minha localização habitual",
    homeHelp: "Bairro, rua ou coordenadas. Usado quando você pergunta “perto de mim”. Fica só neste computador.",
    modelLabel: "Modelo", modelHelp: "Pequeno = rápido. Médio = melhores respostas, precisa de ~16 GB de RAM.",
    small: "Pequeno", medium: "Médio",
    think: "Pensar mais (mais lento, respostas mais cuidadosas)",
    homeMissing: "[seu bairro]",
    toolNames: { find_places: "Serviços", route: "Rota", search_library: "Biblioteca", read_article: "Lendo", error: "Erro" },
    openRoute: "Abrir no planejador de rotas", openArticle: "Abrir",
    chips: [
      ["🏥 Hospital mais próximo", "Quais hospitais ficam mais perto de {home}?"],
      ["🚑 UPA / pronto-socorro", "UPA ou pronto-socorro mais próximo de {home}"],
      ["💊 Farmácia 24h", "Farmácia 24 horas perto de {home}"],
      ["🧭 Rota a pé", "Rota a pé de {home} até "],
      ["🩹 Primeiros socorros", "Primeiros socorros para "],
      ["💧 Água potável", "Como deixar a água segura para beber sem eletricidade?"],
      ["⚡ Falta de luz", "Fiquei dias sem energia elétrica. O que fazer primeiro?"],
      ["🌊 Enchente", "A rua está alagando. O que devo fazer?"],
      ["📖 Pesquisar na biblioteca", "Pesquise na biblioteca sobre "],
      ["💾 O que tem no pendrive?", "O que tem neste pendrive e como uso cada parte?"],
    ],
  },
  en: {
    welcome: "How can I help?",
    welcomeSub: "Works without internet. Searches the library, finds services and plans routes.",
    placeholder: "Ask anything…  (Enter sends, Shift+Enter for a new line)",
    send: "Send", stop: "Stop", newChat: "New chat",
    update: "Update", updateConfirm: "Update everything now? This needs internet. Maps, library, AI and the app itself are downloaded again where a newer version exists; the services stop while it runs.",
    note: "Offline AI can be wrong. Double-check doses and addresses.",
    model: "AI", library: "Library", routes: "Routes",
    st: { ready: "ready", loading: "loading…", starting: "starting…", missing: "not installed", error: "error", up: "ok", down: "off" },
    settings: "Settings", lang: "Language", home: "My usual location",
    homeHelp: "Neighborhood, street or coordinates. Used when you ask “near me”. Stays on this computer only.",
    modelLabel: "Model", modelHelp: "Small = fast. Medium = better answers, needs ~16 GB RAM.",
    small: "Small", medium: "Medium",
    think: "Think harder (slower, more careful answers)",
    homeMissing: "[your location]",
    toolNames: { find_places: "Services", route: "Route", search_library: "Library", read_article: "Reading", error: "Error" },
    openRoute: "Open in route planner", openArticle: "Open",
    chips: [
      ["🏥 Nearest hospital", "Which hospitals are closest to {home}?"],
      ["🚑 Urgent care", "Nearest urgent care to {home}"],
      ["💊 24h pharmacy", "24-hour pharmacy near {home}"],
      ["🧭 Walking route", "Walking route from {home} to "],
      ["🩹 First aid", "First aid for "],
      ["💧 Safe water", "How do I make water safe to drink without electricity?"],
      ["⚡ Power outage", "Power has been out for days. What should I do first?"],
      ["🌊 Flood", "My street is flooding. What should I do?"],
      ["📖 Search the library", "Search the library for "],
      ["💾 What's on this drive?", "What's on this drive and how do I use each part?"],
    ],
  },
};


// State belongs to this mounted page; destroy aborts all active requests.
const store = {
  get(k,d) { try { return JSON.parse(localStorage.getItem('survival.assistant.'+k)) ?? d; } catch { return d; } },
  set(k,v) { try { localStorage.setItem('survival.assistant.'+k,JSON.stringify(v)); } catch {} }
};
const S = {lang:ctx.lang,home:ctx.home()?.label || '',think:store.get('think',false),history,busy:false,abort:null,status:null,data:null};
const L = () => T[S.lang];
const tr=(en,pt,es)=>ctx.t({en,pt,es});
const $ = id => el.querySelector('#'+id);
let disposed = false, generation = 0;
const pending = new Set();
async function localFetch(path, options = {}) {
  const ctl = new AbortController(); pending.add(ctl);
  const signal = options.signal ? AbortSignal.any([options.signal, ctl.signal]) : ctl.signal;
  try { return await fetch(path, {...options, signal}); } finally { if (!path.startsWith('/llm/')) pending.delete(ctl); }
}
async function loadData() { return S.data ||= await ctx.data(); }
const km = ctx.km;
async function resolveLocation(q, allowHome = true, near = null) {
  if (!q || /^(me|mim|aqui|here|my location|minha localização|casa|home|perto de mim|near me|mi ubicación)$/i.test(q)) {
    if (!allowHome || !ctx.home()) throw new Error(L().homeMissing);
    return ctx.home();
  }
  return ctx.resolvePlace(q, near);
}
const CAT_SYN = [
  [/upa|ama\b|pronto|urgen|emerg|ps\b/, "urgent"], [/hospital/, "hospital"], [/ubs|posto|basica|clinic/, "ubs"],
  [/farm|pharm|drog|drug/, "pharmacy"], [/bombeir|bomber|fire/, "fire"], [/polic|delegac|police/, "police"],
  [/defesa|civil/, "civil"], [/abrig|shelter|acolhid|encontro|refug|alberg/, "shelter"], [/agua|water|bebedouro|fonte/, "water"],
];
function catOf(c) { if (S.data?.categories?.[c]) return c; const n = norm(c); for (const [re, k] of CAT_SYN) if (re.test(n)) return k; return null; }

const TOOLS = {
  async find_places(args) {
    const d = await loadData();
    const cat = catOf(args.category || "hospital");
    if (!cat) throw new Error("Unknown category. Use one of: " + Object.keys(d.categories).join(", "));
    const here = await resolveLocation(args.near);
    const limit = Math.min(Math.max(+args.limit || 5, 1), 10);
    let list = d.svc.filter((s) => s.cat === cat);
    if (args.open_24h === true || args.open_24h === "true") list = list.filter((s) => /24h/.test(s.flags));
    list = list.map((s) => ({ ...s, dist: km(here, s) })).sort((a, b) => a.dist - b.dist).slice(0, limit);
    const lines = list.map((s, i) => `${i + 1}. ${s.name}${s.flags ? " [" + s.flags + "]" : ""} – ${s.dist.toFixed(1)} km` +
      `${s.addr ? " – " + s.addr : ""}${s.bairro ? ", " + s.bairro : ""}${s.city ? " (" + s.city + ")" : ""}` +
      `${s.phone ? " – tel " + s.phone : ""}${s.a0 ? " – map A0 " + s.a0 + (s.a1 ? " / A1 " + s.a1 : "") : ""} – ${s.lat},${s.lon}`);
    const text = `${categoryLabel(cat,d)} nearest to ${here.label}${here.note ? " (" + here.note + ")" : ""} – straight-line distance, OpenStreetMap data from ${d.data_date}:\n` +
      (lines.join("\n") || "none found") + (cat === "pharmacy" && !args.open_24h ? "\n(24h = open 24/7 according to OpenStreetMap; others: hours unknown)" : "");
    return { text, summary: `${categoryLabel(cat,d)} · ${here.label}`, links: list.map(s=>[s.name,'#/map?'+new URLSearchParams({to:s.lat+','+s.lon,label:s.name})]) };
  },

  async route(args) {
    const a = await resolveLocation(args.from);
    const b = await resolveLocation(args.to, true, a);
    const m = norm(args.mode || "car");
    const mode = /foot|walk|pe|caminh|andando/.test(m) ? "foot" : /bike|bic|cycl/.test(m) ? "bike" : "car";
    const url = `/api/route?from=${a.lat},${a.lon}&to=${b.lat},${b.lon}&mode=${mode}&lang=${{pt:"pt-BR",en:"en-US",es:"es"}[S.lang]}`;
    const r = await localFetch(url);
    if (r.status === 503) throw new Error(tr("The route planner is still starting. Try again in a minute.","O planejador de rotas ainda está iniciando. Tente de novo em um minuto.","El planificador de rutas está iniciando. Vuelve a intentarlo en un minuto."));
    const p = await r.json();
    if (!r.ok || !p.steps) throw new Error(p.error || "No route found");
    const mins = Math.round(p.time_s / 60);
    const steps = p.steps.slice(0, 35).map((s, i) => `${i + 1}. ${s.text}${s.distance_m > 0 ? ` (${s.distance_m >= 1000 ? (s.distance_m / 1000).toFixed(1) + " km" : s.distance_m + " m"})` : ""}`);
    const text = `Route by ${mode} from ${a.label} to ${b.label}: ${(p.distance_m / 1000).toFixed(1)} km, about ${mins >= 60 ? Math.floor(mins / 60) + " h " + (mins % 60) + " min" : mins + " min"} (no live traffic).` +
      `${a.note ? "\nNote: " + a.note : ""}${b.note ? "\nNote: " + b.note : ""}\nTurn-by-turn:\n${steps.join("\n")}` +
      `${p.steps.length > 35 ? `\n… (${p.steps.length - 35} more steps)` : ""}`;
    return { text, summary: `${a.label} → ${b.label} (${mode}, ${(p.distance_m / 1000).toFixed(1)} km)`, links: [[L().openRoute, '#/map?'+new URLSearchParams({from:a.lat+','+a.lon,to:b.lat+','+b.lon,label:b.label})]] };
  },

  async search_library(args) {
    const q = (args.query || "").trim();
    if (!q) throw new Error("query is empty");
    const want=language3(args.lang);
    const langs=[...new Set(want?[want]:[language3(S.status?.config?.lang),language3(S.lang),'eng'].filter(Boolean))];
    const out=[];let errors=[];
    for(const lg of langs){
      try {
        const r=await localFetch('/kiwix/search?'+new URLSearchParams({pattern:q,'books.filter.lang':lg}));
        if(!r.ok) throw new Error(tr('Library unavailable','Biblioteca indisponível','Biblioteca no disponible')+' ('+r.status+')');
        for(const item of parseSearch(await r.text()))out.push({title:item.title,link:item.href,desc:item.snippet});
      } catch(e) { if(e.name==='AbortError')throw e;errors.push(e.message); }
    }
    if(out.length<5){
      try{
        const books=await catalog(localFetch);
        const suggestions=await titleSuggestions(q,books.filter(b=>!b.lang||langs.includes(b.lang)),localFetch,8);
        for(const x of suggestions)if(!out.some(y=>y.link===x.href))out.push({title:x.title,link:x.href,desc:x.book});
      }catch(e){if(e.name==='AbortError')throw e;errors.push(e.message);}
    }
    const top=out.slice(0,8);
    if(!top.length && errors.length===langs.length+1)throw new Error(errors[0]);
    const text=top.length?`Library results for "${q}":\n`+top.map((x,i)=>`[${i+1}] ${x.title}\n${x.desc}\nlink: ${x.link}`).join('\n')+'\nUse read_article before answering.':`No results for "${q}". Try fewer keywords or another language.`;
    return {text,summary:`"${q}" (${top.length})`,links:top.slice(0,4).map(x=>['📖 '+x.title,x.link])};
  },

  async read_article(args) {
    const path=kiwixPath(String(args.link || '').trim());
    if(!path)throw new Error('link must come from search_library results (starts with /content/)');
    const link=path.replace(/^\/kiwix/,'');
    const r=await localFetch(path);
    if(!r.ok)throw new Error(tr('Could not open article','Não foi possível abrir o artigo','No se pudo abrir el artículo'));
    const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    doc.querySelectorAll("script,style,noscript,nav,footer,header,.navbox,.reference,.references,.mw-editsection,sup,table.metadata,.hatnote,.ambox").forEach((n) => n.remove());
    const main = doc.querySelector("#mw-content-text") || doc.querySelector("main") || doc.querySelector("article") || doc.body;
    const blocks = [];
    main.querySelectorAll("h1,h2,h3,h4,p,li,dd,td,pre").forEach((n) => {
      const t = n.textContent.replace(/\s+/g, " ").trim();
      if (t.length > 2) blocks.push(/^H/.test(n.tagName) ? "\n## " + t : (n.tagName === "LI" ? "- " + t : t));
    });
    const title = doc.querySelector("title")?.textContent?.trim() || link;
    const body = (blocks.join("\n") || main.textContent.replace(/\s+/g, " ")).slice(0, 4500);
    return { text: `Article: ${title}\nlink: ${link}\n\n${body}${body.length >= 4500 ? "\n… (truncated)" : ""}`, summary: title, links: [[`📖 ${title}`, "/kiwix" + link]] };
  },
};


// Which language the user's latest message is in, by common words (models follow a named language far
// better than "the user's language", especially after reading a library article in another one).
// The drive's checked guides (app/data/guides.json, the Tips page). When a question matches one, its text goes into the
// prompt so the model keeps the exact amounts: a 9B model turned "8 drops of bleach per gallon" into "per liter".
const GUIDE_MATCH = [
  ['safe-water', /\b(bleach|cloro|clorar|lejia|lavandina|hipoclorito|boil\w*|ferv\w*|herv\w*|purif\w*|potab\w*|desinfet\w*|disinfect\w*|drinking water|agua (potavel|para beber|segura)|safe water|filtr\w*)\b|\b(water|agua)\b.*\b(drink\w*|safe|treat\w*|clean|beber|tomar|limpa|segura|potable)\b|\b(drink\w*|beber|tomar)\b.*\b(water|agua)\b/],
  ['cpr', /\b(cpr|rcp|reanima\w*|massagem cardiaca|parada cardi\w*|cardiac arrest|heart attack|not breathing|nao (esta )?respira\w*|no respira|desfibril\w*|defibril\w*|aed|dea)\b/],
  ['bleeding', /\b(bleed\w*|sangr\w*|hemorr\w*|tourniquet|torniquete|garrote|wound|ferid\w*|herid\w*)\b/],
  ['choking', /\b(chok\w*|engasg\w*|atragant\w*|asfixi\w*|heimlich)\b/],
  ['burns', /\b(burn\w*|queimad\w*|quemad\w*|escald\w*)\b/],
  ['unconscious-breathing', /\b(unconscious|unresponsive|desmai\w*|desmay\w*|inconscien\w*|fainted|recovery position|posicao lateral|posicion lateral)\b/],
  ['heat', /\b(heat ?stroke|heat exhaustion|insolac\w*|golpe de calor|calor extremo|onda de calor|heat wave|hipertermi\w*)\b/],
  ['power-outage', /\b(blackout|apagao|apagon|power (outage|cut)|sem (luz|energia)|sin (luz|electricidad)|falta de (luz|energia)|corte de (luz|energia)|generator|gerador|generador)\b/],
  ['flood', /\b(flood\w*|enchente\w*|inunda\w*|alag\w*|enxurrada)\b/],
  ['landslide', /\b(landslide|mudslide|deslizamento\w*|deslizamiento\w*|derrumbe|soterr\w*)\b/],
  ['fire', /\b(fire|incendi\w*|fogo|fuego|smoke|fumaca|humo)\b/],
  ['earthquake', /\b(earthquake|terremoto|sismo|tremor)\b/],
  ['gas-leak', /\b(gas leak|vazamento de gas|fuga de gas|cheiro de gas|olor a gas|smell\w* (of )?gas)\b/],
];
async function guidesFor(question) {
  const q = norm(question);
  const ids = GUIDE_MATCH.filter(([, re]) => re.test(q)).map(([id]) => id).slice(0, 2);
  if (!ids.length) return [];
  try { const d = await loadGuides(); return ids.map(id => d.sections.find(s => s.id === id)).filter(Boolean); }
  catch { return []; }
}
const guideText = s => `### ${s.title.en}\n${s.intro?.en || ''}\n` + s.items.map((i, n) => `${n + 1}. ${i.text.en}${i.note ? ' (' + i.note.en + ')' : ''}`).join('\n') + (s.warning?.en ? `\nWarning: ${s.warning.en}` : '');
const LANG_NAMES = { en: 'English', pt: 'Portuguese', es: 'Spanish' };
const LANG_WORDS = {
  en: 'the a an is are how what where when why do does i my you your to of in on for with if can should it this that and or not stops working water help',
  pt: 'o a os as um uma é são como que onde quando por porque eu meu minha você seu sua de do da dos das em no na para com se pode devo isso não e ou água ajuda está estou tem',
  es: 'el la los las un una es son cómo como qué que dónde cuándo por porque yo mi tú usted su de del en para con si puedo debo esto no y o agua ayuda está estoy tiene',
};
function guessLang(text, fallback = 'en') {
  const words = String(text || '').toLowerCase().match(/[a-zà-ÿ]+/g) || [];
  const score = Object.fromEntries(Object.entries(LANG_WORDS).map(([k, list]) => {
    const set = new Set(list.split(' '));
    return [k, words.filter(w => set.has(w)).length + (k === 'pt' && /ção|ões|ã|õ|ê/.test(text) ? 2 : 0) + (k === 'es' && /ñ|¿|¡|ción\b/.test(text) ? 2 : 0)];
  }));
  const best = Object.entries(score).sort((a, b) => b[1] - a[1]);
  return best[0][1] > 0 && best[0][1] > best[1][1] ? best[0][0] : (LANG_NAMES[fallback] ? fallback : 'en');
}
const replyLang = () => LANG_NAMES[guessLang([...S.history].reverse().find(m => m.role === 'user' && !m.tool)?.content, S.lang)];

function systemPrompt() {
  const c = S.status?.config || {};
  const numbers = emergency.map(n => `${n.label}: ${n.number}${n.note ? ' ('+n.note+')' : ''}`).join('; ');
  return `You are the offline assistant on an emergency USB drive for ${placeName(c)}; country: ${c.country || 'unspecified'}. There is NO internet. Now: ${new Date().toLocaleString(S.lang)}.
The user's usual location: ${ctx.home() ? JSON.stringify(ctx.home()) : 'unknown; ask for a neighborhood, street or coordinates'}.
The user is writing in ${replyLang()}: reply in ${replyLang()}, even when the kit, the library results or the tool results are in another language (translate what you use). Be brief and practical, with short steps.
SAFETY
- For life-threatening situations FIRST tell the user to call the appropriate local emergency service. Verified kit numbers: ${numbers || 'unavailable; ask the user to check local emergency numbers; never invent a number'}.
- For medical facts, first aid, medicine and doses, search the library first and read an article before answering. Name the source. If unsure, say so. You are not a doctor.
- Never invent addresses, phone numbers, distances or directions. Use the tools.${S.guides?.length ? `
CHECKED GUIDES FROM THIS DRIVE (also on the Tips page). Base your answer on them and copy every amount, dose, time and distance exactly (per liter means per liter); do not replace them with numbers from memory or from library articles. Translate them into the reply language. Mention that the Tips page has the full guide.
${S.guides.map(guideText).join('\n\n')}` : ''}
TOOLS: reply with ONLY <tool>{"name":"TOOL_NAME","args":{...}}</tool> on one line. You receive a tool_result, then answer or use another tool. At most 4 tools per question.
1. find_places: category (one of ${(Object.keys(S.data?.categories || {}).join(', ') || 'hospital, urgent, ubs, pharmacy, fire, police, civil, shelter, water')}), near (name or lat,lon; omit for home), open_24h (boolean), limit (1–10).
2. route: from, to (name or lat,lon; 'me' = home), mode (foot, bike, car).
3. search_library: query (short keywords), lang (pt, en, es; omit for kit language and UI language). Only books installed on this drive are available. Some manuals need title suggestions because they lack a full-text index.
4. read_article: link from search_library. Read it before giving advice. Cite article titles and links.
For places, include name, straight-line distance, address, phone and map square if present. For routes, include distance, time, steps and any ambiguity notes.
THE DRIVE: maps/ has offline maps and the services directory; routing/ provides offline walking, cycling and driving directions; library/ holds offline books; ai/ holds local models; vault/ holds encrypted personal files; runtime/ holds portable programs. Contents depend on setup choices. Use the app menu for these features, Tips for quick emergency guides, checklists and phone advice, Drive for diagnostics and updates, and /setup to manage choices. Updating requires internet and stops services. Do not claim a particular book, map or program is installed unless verified.`;
}
// ======================================================================= model call
async function callModel(messages, onText, signal) {
  const medium = S.status?.model?.current === "medium";
  const body = {
    model: "local", messages, stream: true, temperature: 0.3, top_p: 0.9, max_tokens: 1200, stop: ["</tool>"],
    chat_template_kwargs: { enable_thinking: !!(S.think && medium) },
  };
  const r = await localFetch("/llm/v1/chat/completions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  if (!r.ok) {
    const t = await r.text();
    throw new Error(r.status === 503 ? (tr("The AI is still loading. Check its status at the top.","A IA ainda está carregando. Veja o estado no topo.","La IA está cargando. Mira su estado arriba.")) : "AI error " + r.status + ": " + t.slice(0, 200));
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "", text = "", stoppedOnTool = false;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      if (!line.startsWith("data:")) continue;
      const data = line.slice(5).trim();
      if (data === "[DONE]") continue;
      try {
        const j = JSON.parse(data);
        const c = j.choices?.[0];
        if (c?.delta?.content) { text += c.delta.content; onText(text); }
        if (c?.finish_reason === "stop" && /<tool>/.test(text) && !/<\/tool>/.test(text)) stoppedOnTool = true;
      } catch { /* partial line */ }
    }
  }
  if (stoppedOnTool) text += "</tool>";
  return text;
}

const stripThink = (t) => t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").trimStart();
function parseTool(t) {
  const m = t.match(/<tool>\s*([\s\S]*?)\s*(<\/tool>|$)/);
  if (!m) return null;
  let raw = m[1].trim().replace(/^```(json)?/, "").replace(/```$/, "").trim();
  try { return JSON.parse(raw); } catch { /* try to repair */ }
  try { return JSON.parse(raw.replace(/'/g, '"').replace(/,\s*}/g, "}")); } catch { return { name: "error", raw }; }
}

function trimmedHistory() {
  // keep the last turns; shorten old tool results so the small model's memory isn't flooded
  const h = S.history.slice(-14);
  return h.map((m, i) => (m.tool && i < h.length - 4) ? { role: m.role, content: m.content.slice(0, 700) + "\n…" } : { role: m.role, content: m.content });
}

// ======================================================================= conversation
async function send(textIn) {
  const text = (textIn ?? $("input").value).trim();
  if (!text || S.busy) return;
  $("input").value = ""; autosize();
  setBusy(true);
  const turn=++generation;
  try { S.status=await ctx.status(); } catch {}
  if(disposed || turn!==generation)return;
  if (S.status?.model?.state !== "ready") {
    setBusy(false);
    addBubble("assistant", tr("The AI is not ready yet. Check its status at the top. You can use the other pages while it loads.","A IA ainda não está pronta. Veja o estado no topo. Use as outras páginas enquanto ela carrega.","La IA aún no está lista. Mira su estado arriba. Puedes usar las otras páginas mientras carga."));
    return;
  }
  hideWelcome();
  addBubble("user", text);
  S.history.push({ role: "user", content: text });
  S.guides = await guidesFor(text);
  const view = addBubble("assistant", "");
  setBusy(true);
  const ctl = new AbortController(); S.abort = ctl;
  try {
    for (let step = 0; step < 5; step++) {
      view.body.classList.add("typing");
      const raw = await callModel([{ role: "system", content: systemPrompt() }, ...trimmedHistory()], (partial) => {
        if(disposed || turn!==generation)return;
        const t = stripThink(partial), tt = t.trimStart();
        if (tt.startsWith("<tool>") || (tt.length > 0 && "<tool>".startsWith(tt))) { view.body.innerHTML = ""; return; }
        view.body.innerHTML = md(t.replace(/<tool>[\s\S]*/, ""));
        scrollDown();
      }, ctl.signal);
      if(disposed || turn!==generation)return;
      const clean = stripThink(raw);
      const call = parseTool(clean);
      if (!call || step === 4) {
        view.body.classList.remove("typing");
        const final = clean.replace(/<tool>[\s\S]*?(<\/tool>|$)/g, "").trim() || (tr("(no answer)","(sem resposta)","(sin respuesta)"));
        view.body.innerHTML = md(final);
        S.history.push({ role: "assistant", content: final });
        break;
      }
      // run the tool
      const name = Object.hasOwn(TOOLS,call.name) ? call.name : 'error';
      const chip = addToolChip(view, name, "…");
      let result;
      try {
        if (name === "error") throw new Error(`Invalid tool call. Use exactly: <tool>{"name": "...", "args": {...}}</tool> with one of: ${Object.keys(TOOLS).join(", ")}`);
        result = await TOOLS[name](call.args || {});
        chip.set(result.summary, result.text, result.links);
      } catch (e) {
        result = { text: "ERROR: " + e.message };
        chip.set(e.message, result.text, [], true);
      }
      if(disposed || turn!==generation)return;
      S.history.push({ role: "assistant", content: `<tool>${JSON.stringify({ name: call.name, args: call.args || {} })}</tool>` });
      S.history.push({ role: "user", tool: true, content: `<tool_result name="${call.name}">\n${result.text.slice(0, 5000)}\n</tool_result>\nAnswer the user's question now (or use another tool if really needed). Write the answer in ${replyLang()}, not in the language of this result.` });
    }
  } catch (e) {
    if(disposed || turn!==generation)return;
    view.body.classList.remove("typing");
    if (e.name === "AbortError") { view.body.innerHTML += `<p><em>(${tr("stopped","interrompido","detenido")})</em></p>`; }
    else view.body.innerHTML = md("⚠️ " + e.message);
  } finally {
    if(!disposed && turn===generation){setBusy(false); S.abort = null; scrollDown();}
  }
}

// ======================================================================= rendering
function inline(s) {
  return esc(s)
    .replace(/\[([^\]]+)\]\(((?:https?:\/\/|\/kiwix\/|#\/)[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/localhost:\d+[^\s)<]*)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}
function md(src) {
  const lines = src.replace(/\r/g, "").split("\n");
  let html = "", list = null;
  const close = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const ln of lines) {
    const b = ln.match(/^\s*[-*•]\s+(.*)/), n = ln.match(/^\s*(\d+)[.)]\s+(.*)/), h = ln.match(/^\s*#{1,4}\s+(.*)/);
    // A numbered list split by bullets or blank lines keeps its numbers ("3." stays 3, not 1).
    if (b || n) { const t = b ? "ul" : "ol"; if (list !== t) { close(); const start = n ? parseInt(n[1], 10) : 1; html += t === "ol" && start > 1 ? `<ol start="${start}">` : `<${t}>`; list = t; } html += `<li>${inline(b ? b[1] : n[2])}</li>`; }
    else if (h) { close(); html += `<p><b>${inline(h[1])}</b></p>`; }
    else if (ln.trim() === "") { close(); }
    else { close(); html += `<p>${inline(ln)}</p>`; }
  }
  close();
  return html;
}
function addBubble(role, text) {
  const row = document.createElement("div"); row.className = "msg " + role;
  const bub = document.createElement("div"); bub.className = "bubble";
  const tools = document.createElement("div"); tools.className = "tools";
  const body = document.createElement("div");
  if (role === "assistant") bub.appendChild(tools);
  bub.appendChild(body);
  body.innerHTML = role === "user" ? `<p>${esc(text).replace(/\n/g, "<br>")}</p>` : md(text);
  row.appendChild(bub); $("chat").appendChild(row); scrollDown();
  return { row, body, tools };
}
function addToolChip(view, name, summary) {
  const d = document.createElement("details"); d.className = "tool";
  const icon = { find_places: "📍", route: "🧭", search_library: "🔎", read_article: "📖", error: "⚠️" }[name] || "🔧";
  d.innerHTML = `<summary>${icon} ${esc(L().toolNames[name] || name)}: <span>${esc(summary)}</span></summary><pre></pre><div class="linkrow"></div>`;
  view.tools.appendChild(d); scrollDown();
  return {
    set(sum, text, links = [], isErr = false) {
      d.querySelector("summary span").textContent = sum;
      d.querySelector("pre").textContent = text;
      if (isErr) d.style.borderColor = "var(--red)";
      const lr = d.querySelector(".linkrow");
      for (const [label, href] of links) { const a = document.createElement('a'); a.href = href; if(!href.startsWith('#/')){a.target='_blank';a.rel='noopener';} a.textContent = label; lr.appendChild(a); }
    },
  };
}
function scrollDown() { const m = $("main"); m.scrollTop = m.scrollHeight; }
function setBusy(b) {
  S.busy = b;
  const btn = $("send"); btn.textContent = b ? L().stop : L().send; btn.classList.toggle("stop", b);
}
function hideWelcome() { const w = el.querySelector(".welcome"); if (w) w.remove(); }

function welcome() {
  const box = document.createElement("div"); box.className = "welcome";
  box.innerHTML = `<h2>${esc(L().welcome)}</h2><div>${esc(L().welcomeSub)}</div><div class="chips"></div>`;
  const chips = box.querySelector(".chips");
  L().chips.forEach(([label, tpl], i) => {
    const b = document.createElement("button"); b.className = "chip" + (i < 3 ? " red" : ""); b.textContent = label;
    b.onclick = () => useTemplate(tpl);
    chips.appendChild(b);
  });
  $("chat").appendChild(box);
}
function useTemplate(tpl) {
  const filled = tpl.replace("{home}", S.home || L().homeMissing);
  const needsMore = filled.endsWith(" ") || (!S.home && tpl.includes("{home}"));
  if (!needsMore) return send(filled);
  const inp = $("input"); inp.value = filled; inp.focus(); autosize();
  const ph = filled.indexOf(L().homeMissing);
  if (ph >= 0) inp.setSelectionRange(ph, ph + L().homeMissing.length); else inp.setSelectionRange(filled.length, filled.length);
}

function newChat() {
  generation++;
  if (S.abort) S.abort.abort();
  for(const ctl of pending)ctl.abort();pending.clear();
  S.abort=null;setBusy(false);
  S.history = []; transcript=""; $("chat").innerHTML = ""; welcome();
}


function applyLang() {
  const l=L();
  $('input').placeholder=l.placeholder; $('input').setAttribute('aria-label', l.placeholder);
  $('btn-new').textContent=l.newChat; $('btn-settings').textContent=l.settings;
  $('note').textContent=l.note;
  $('s-title').textContent=l.settings; $('s-lang').textContent=l.lang; $('s-home').textContent=l.home; $('s-home').setAttribute('for','home');
  $('s-home-help').textContent=l.homeHelp; $('s-model').textContent=l.modelLabel; $('s-model-help').textContent=l.modelHelp;
  $('s-think').textContent=l.think; setBusy(S.busy);
}
async function openSettings() {
  try { S.status=await ctx.status(); } catch {}
  if(disposed)return;
  const dlg=$('settings');
  $('settings-error').textContent='';
  dlg.querySelectorAll('input[name=lang]').forEach(r=>r.checked=r.value===S.lang);
  $('home').value=S.home; $('think').checked=S.think;
  $('models').replaceChildren();
  for (const [size,info] of Object.entries(S.status?.model?.available || {})) {
    const lab=document.createElement('label');
    lab.innerHTML=`<input type="radio" name="model" value="${esc(size)}">${esc(size==='medium'?L().medium:L().small)} · ${esc(info.gb)} GB`;
    lab.firstChild.checked=S.status.model.current===size; $('models').append(lab);
  }
  dlg.showModal();
}
async function saveSettings(e) {
  e.preventDefault();
  const dlg=$('settings'), button=$('s-ok'); button.disabled=true;
  try {
    const home=$('home').value.trim();
    if(home!==S.home) { const resolved=home ? await ctx.resolvePlace(home) : null; setHome(resolved); S.home=resolved?.label || ''; }
    S.think=$('think').checked; store.set('think',S.think);
    const model=dlg.querySelector('input[name=model]:checked')?.value;
    if(model && model!==S.status?.model?.current) { await ctx.api('/api/model',{size:model}); S.status.model.state='loading'; }
    const lang=dlg.querySelector('input[name=lang]:checked')?.value || S.lang;
    dlg.close(); if(lang!==ctx.lang) setLang(lang);
  } catch(e) { $('settings-error').textContent=e.message; }
  finally { button.disabled=false; }
}
function autosize() { const t=$('input'); t.style.height='auto'; t.style.height=Math.min(t.scrollHeight,180)+'px'; }
el.innerHTML=`<div class="page-heading"><h1>${esc(ctx.t({en:'Assistant',pt:'Assistente',es:'Asistente'}))}</h1><div class="actions"><button id="btn-new"></button><button id="btn-settings"></button></div></div>
<div id="main" class="chat-scroll"><div id="chat" class="wrap" role="log" aria-live="polite" aria-relevant="additions"></div></div>
<p class="note" id="note"></p><form class="composer"><textarea id="input" rows="1"></textarea><button class="primary send" type="submit" id="send"></button></form>
<dialog id="settings" aria-labelledby="s-title"><form class="dlg"><h2 id="s-title"></h2>
<fieldset><legend id="s-lang"></legend><div class="seg"><label><input type="radio" name="lang" value="en">English</label><label><input type="radio" name="lang" value="pt">Português</label><label><input type="radio" name="lang" value="es">Español</label></div></fieldset>
<div class="field"><label for="home" id="s-home"></label><input id="home" list="bairros" autocomplete="off"><datalist id="bairros"></datalist><small id="s-home-help"></small></div>
<fieldset><legend id="s-model"></legend><div class="seg" id="models"></div><small id="s-model-help"></small></fieldset>
<p><label><input type="checkbox" id="think"> <span id="s-think"></span></label></p><p id="settings-error" role="alert"></p><button id="s-ok" class="primary">OK</button></form></dialog>`;
el.classList.add('assistant-page');
let emergency=[];
cleanup=()=>{ disposed=true;generation++; S.abort?.abort(); for(const ctl of pending) ctl.abort(); pending.clear(); clearInterval(timer); history=S.history; transcript=$('chat').innerHTML.replace(/class="typing"/g,''); $('settings').close(); };
const timer=setInterval(async()=>{ try { const status=await ctx.status(); if(!disposed) S.status=status; } catch {} },3000);
T.es={
  welcome:'¿Cómo puedo ayudar?',welcomeSub:'Funciona sin internet. Busca en la biblioteca, encuentra servicios y calcula rutas.',
  placeholder:'Pregunta aquí… (Enter envía, Mayús+Enter añade una línea)',send:'Enviar',stop:'Detener',newChat:'Nueva conversación',
  note:'La IA puede equivocarse. Verifica las dosis y las direcciones.',settings:'Ajustes',lang:'Idioma',home:'Mi ubicación habitual',
  homeHelp:'Barrio, calle o coordenadas. Se guarda solo en este navegador.',modelLabel:'Modelo',openRoute:'Abrir planificador de rutas',openArticle:'Abrir',modelHelp:'Pequeño = rápido. Mediano = mejores respuestas; necesita unos 16 GB de RAM.',
  small:'Pequeño',medium:'Mediano',think:'Pensar más (más lento)',homeMissing:'[tu ubicación]',
  toolNames:{find_places:'Servicios',route:'Ruta',search_library:'Biblioteca',read_article:'Leyendo',error:'Error'},
  chips:[['🏥 Hospital más cercano','¿Qué hospitales están más cerca de {home}?'],['🚑 Urgencias','Urgencias cerca de {home}'],['💊 Farmacia 24h','Farmacia 24 horas cerca de {home}'],['🧭 Ruta a pie','Ruta a pie desde {home} hasta '],['🩹 Primeros auxilios','Primeros auxilios para '],['💧 Agua potable','¿Cómo potabilizo agua sin electricidad?'],['⚡ Corte de luz','Llevo días sin electricidad. ¿Qué hago primero?'],['🌊 Inundación','Mi calle se está inundando. ¿Qué hago?'],['📖 Biblioteca','Busca en la biblioteca sobre '],['💾 Este USB','¿Qué hay en este USB y cómo lo uso?']]
};
T.pt.note='A IA pode errar. Confira doses e endereços.'; T.en.note='Offline AI can be wrong. Double-check doses and addresses.';
applyLang();
if(transcript) $('chat').innerHTML=transcript;
$('send').onclick=e=>{e.preventDefault(); S.busy ? S.abort?.abort() : send();};
el.querySelector('.composer').onsubmit=e=>{e.preventDefault(); if(!S.busy) send();};
$('input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!S.busy)send();}};
$('input').oninput=autosize; $('btn-new').onclick=newChat; $('btn-settings').onclick=openSettings;
$('settings').querySelector('form').onsubmit=saveSettings;
$('home').oninput=()=>suggestions($('home'),$('bairros'),ctx);
const results=await Promise.allSettled([ctx.status(),ctx.api('/api/emergency?lang='+ctx.lang),ctx.data()]);
if(disposed) return;
S.status=results[0].status==='fulfilled'?results[0].value:null;
emergency=results[1].status==='fulfilled'?results[1].value.numbers || []:[];
S.data=results[2].status==='fulfilled'?results[2].value:null;
const c=S.status?.config || {};
T[S.lang].welcomeSub += ' '+placeName(c)+(c.country?' · '+c.country:'')+(c.lang?' · '+c.lang:'');
$('note').textContent=L().note+' '+emergency.map(n=>n.label+': '+n.number).join(' · ');
if(!S.history.length && !S.busy){$('chat').replaceChildren();welcome();}
  }
};
