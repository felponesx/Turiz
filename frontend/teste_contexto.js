// Teste do remendo patch_contexto.py: monta uma página com as mesmas formas das telas do Turiz visual (V.home, V.parties, V.place,
// realEvent/V.event, âncora do shell), aplica o remendo e confere, no Chromium, o que aparece com e sem o pacote da API.
// Uso: node frontend/teste_contexto.js
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ctx-'));
const ymd = d => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(d);
const hoje = ymd(new Date()), dia = n => ymd(new Date(Date.now() + n * 864e5));
const pacote = {
  versao: 1, gerado: new Date().toISOString(), hoje, fontes: { clima: 'open_meteo' },
  dias: {
    [hoje]: { clima: { descricao: 'pancadas de chuva', min: 19, max: 28, chuva_prob: 70, sugestao: 'Chance alta de chuva: prefira lugares fechados ou com cobertura.' },
              sol: { nascer: '05:16', por: '18:58', hora_dourada: '17:58' }, agora: { temperatura: 24.4, descricao: 'nublado' } },
    [dia(1)]: { clima: { descricao: 'céu limpo', min: 18, max: 30, chuva_prob: 5, sugestao: 'Tempo firme: bom para áreas externas e rooftops.' },
                sol: { nascer: '05:16', por: '18:59', hora_dourada: '17:59' }, feriado: { nome: 'Feriado <b>de teste</b>', tipo: 'nacional' } },
  },
  feriados: [{ data: dia(1), nome: 'Feriado <b>de teste</b>', tipo: 'nacional' }, { data: dia(40), nome: 'Natal', tipo: 'nacional' }],
  wikipedia: { 'api-7': { titulo: 'Bar X', resumo: 'Bar histórico <script>alert(1)</script> de São Paulo.', url: 'https://pt.wikipedia.org/wiki/Bar_X', credito: 'Wikipedia (pt)', licenca: 'CC BY-SA 4.0' },
               'api-8': { resumo: 'Link ruim', url: 'javascript:alert(1)' } },
  links_suspeitos: [],
};
const pagina = pac => `<!doctype html><html><head><style>body{font:14px sans-serif}</style></head><body><div id="root"></div>
<!--API-CONTEXTO--><script type="application/json" id="api-contexto">${JSON.stringify(pac).replace(/</g, '\\u003c')}</script><!--/API-CONTEXTO-->
<script>
const PROTO=true;const V={},S={route:{n:"home",id:null},tab:{parties:"hoje",place:"sobre"},pf:{q:""}};
const esc=t=>String(t??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const srcNoteP=p=>"Fonte: OpenStreetMap";
const PM={"api-7":{id:"api-7",name:"Bar X"},"api-8":{id:"api-8",name:"Y"},"api-9":{id:"api-9",name:"Z"}};
const EM={"e1":{id:"e1",real:true,ini:new Date(Date.now()+864e5).toISOString()},"e2":{id:"e2",real:true,ini:new Date(Date.now()+40*864e5).toISOString()},"e3":{id:"e3",real:false}};
V.home=()=>\`<h1 class="m-h1">Descoberta real pela cidade</h1><form class="search" id="homeq"></form>
<p class="kpi-line" style="margin-top:12px">10 lugares</p>\`;
V.parties=()=>\`<div class="m-phead"></div><p class="m-count" style="margin:16px 0 8px"><span>3 eventos</span></p>\`;
V.place=()=>{const p=PM[S.route.id];let body="";if(S.tab.place==="sobre")body=\`<div class="list card"></div><p class="note" style="margin-top:12px">\${srcNoteP(p)}</p>\`;
 return\`<div class="sheet-card"><div style="margin-top:16px">\${body}</div></div>\n<div class="cta-bar"></div>\`};
function realEvent(e){return\`<div class="sheet-card"><h2 style="font-size:1.05rem;margin:16px 0 8px">Fonte dos dados</h2><p class="sub">Fonte</p></div>\`}
const _vEventoDemo=()=>"<p>evento demo</p>";
V.event=()=>{const e=EM[S.route.id];if(!e)return"<p>não encontrado</p>";return e.real?realEvent(e):_vEventoDemo()};
/* ---------- shell + render ---------- */
function render(){document.getElementById("root").innerHTML=V[S.route.n]()}
window.ver=(n,id,tab)=>{S.route={n,id};if(tab)Object.assign(S.tab,tab);render();return document.getElementById("root").innerHTML};
</script></body></html>`;

let falhas = 0;
const ok = (c, m) => { console.log((c ? 'ok   ' : 'FALHA') + ' ' + m); if (!c) falhas++; };
const remendar = (nome, pac) => {
  const a = path.join(tmp, nome + '.html'), b = path.join(tmp, nome + '-r.html');
  fs.writeFileSync(a, pagina(pac));
  execFileSync('python3', [path.join(__dirname, 'patch_contexto.py'), a, b]);
  let st = 0; try { execFileSync('python3', [path.join(__dirname, 'patch_contexto.py'), b, b]); } catch (e) { st = e.status; }
  ok(st === 3, nome + ': rodar de novo não remenda duas vezes');
  return b;
};

(async () => {
  const comPacote = remendar('com', pacote), semPacote = remendar('sem', {});
  const b = await chromium.launch();
  const p = await b.newPage({ timezoneId: 'America/Sao_Paulo' });
  const erros = []; p.on('pageerror', e => erros.push(e.message)); p.on('dialog', d => { erros.push('dialog'); d.dismiss(); });
  await p.goto('file://' + comPacote);
  const home = await p.evaluate(() => ver('home'));
  ok(await p.evaluate(() => !!document.getElementById('ctx-css') && typeof window.CTX === 'undefined' && typeof window.ctxHoje === 'undefined'), 'CSS aplicado e nenhum nome global novo');
  ok(home.includes('Hoje em São Paulo') && home.includes('24°') && home.includes('<b>19°</b> a <b>28°</b>') && home.includes('chuva <b>70%</b>'), 'início: clima de hoje');
  ok(home.includes('Pôr do sol <b>18:58</b>'), 'início: pôr do sol');
  ok(home.includes('Próximo feriado') && home.includes('Feriado &lt;b&gt;de teste&lt;/b&gt;'), 'início: próximo feriado, escapado');
  ok(home.indexOf('ctx-hoje') < home.indexOf('kpi-line'), 'início: faixa entra antes da linha de totais');
  const festas = await p.evaluate(() => ver('parties', null, { parties: 'hoje' }));
  ok(festas.includes('ctx-dia') && festas.includes('pancadas de chuva'), 'festas/hoje: previsão');
  const amanha = await p.evaluate(() => ver('parties', null, { parties: 'amanha' }));
  ok(amanha.includes('céu limpo') && amanha.includes('ctx-fer'), 'festas/amanhã: previsão e feriado');
  const busca = await p.evaluate(() => { S.pf.q = 'samba'; const h = ver('parties', null, { parties: 'hoje' }); S.pf.q = ''; return h; });
  ok(!busca.includes('ctx-dia'), 'festas com busca: sem faixa de previsão');
  const ev1 = await p.evaluate(() => ver('event', 'e1'));
  ok(ev1.includes('No dia do evento') && ev1.includes('céu limpo') && ev1.includes('18:59') && ev1.includes('17:59'), 'evento amanhã: previsão e sol');
  ok(ev1.includes('Feriado &lt;b&gt;de teste&lt;/b&gt;') && ev1.indexOf('No dia do evento') < ev1.indexOf('Fonte dos dados'), 'evento: feriado e posição');
  const ev2 = await p.evaluate(() => ver('event', 'e2'));
  ok(ev2.includes('aparece até 16 dias antes') && ev2.includes('Natal'), 'evento distante: aviso de previsão e feriado');
  const ev3 = await p.evaluate(() => ver('event', 'e3'));
  ok(ev3 === '<p>evento demo</p>', 'evento de exemplo: intocado');
  const l7 = await p.evaluate(() => ver('place', 'api-7', { place: 'sobre' }));
  ok(l7.includes('Na Wikipedia') && l7.includes('&lt;script&gt;') && !l7.includes('<script>alert'), 'lugar: Wikipedia escapada');
  ok(l7.includes('href="https://pt.wikipedia.org/wiki/Bar_X"') && l7.indexOf('Na Wikipedia') < l7.indexOf('Fonte: OpenStreetMap'), 'lugar: link e posição');
  const l8 = await p.evaluate(() => ver('place', 'api-8', { place: 'sobre' }));
  ok(l8.includes('Link ruim') && !l8.includes('javascript:'), 'lugar: link não https é descartado');
  const l9 = await p.evaluate(() => ver('place', 'api-9', { place: 'sobre' }));
  ok(!l9.includes('Na Wikipedia'), 'lugar sem artigo: intocado');
  const outraAba = await p.evaluate(() => ver('place', 'api-7', { place: 'cardapio' }));
  ok(!outraAba.includes('Na Wikipedia'), 'lugar, outra aba: intocado');

  await p.goto('file://' + semPacote);
  const vazio = await p.evaluate(() => [ver('home'), ver('parties', null, { parties: 'hoje' }), ver('event', 'e1'), ver('place', 'api-7', { place: 'sobre' })].join(''));
  ok(!/ctx-|No dia do evento|Na Wikipedia|Hoje em São Paulo/.test(vazio), 'sem pacote: telas exatamente como eram');
  // PROTO declarado só depois do trecho inserido: o resto da página tem de continuar rodando
  const tardio = path.join(tmp, 'tardio.html'), tardioR = path.join(tmp, 'tardio-r.html');
  fs.writeFileSync(tardio, pagina(pacote).replace('const PROTO=true;', '').replace('function render(){', 'const PROTO=false;window.chegou=1;function render(){'));
  execFileSync('python3', [path.join(__dirname, 'patch_contexto.py'), tardio, tardioR]);
  await p.goto('file://' + tardioR);
  ok(await p.evaluate(() => window.chegou === 1 && ver('home').includes('Hoje em São Paulo')), 'PROTO declarado depois: página segue funcionando');
  ok(!erros.length, 'sem erros na página ' + erros.join(' | '));
  await b.close();
  console.log(falhas ? `${falhas} falha(s)` : 'tudo certo');
  process.exit(falhas ? 1 : 0);
})();
