// Categorias novas (padaria, doceria, cafeteria, temático): atalhos da Início, chips da Explorar, filtros e contagens batem com os dados.
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); let f = 0;
  const ok = (c, m) => { console.log(c ? 'OK   ' : 'FALHA', m); if (!c) f++; };
  const ctx = await b.newContext({ viewport: { width: 390, height: 800 }, isMobile: true, reducedMotion: 'reduce' });
  const p = await ctx.newPage(); const er = [];
  p.on('pageerror', e => er.push(e.message));
  await p.addInitScript(() => { try { localStorage.setItem('turiz-theme', 'dark') } catch (e) { } });
  await p.goto('file://' + process.argv[2]); await p.evaluate(() => go('login', null, true));
  await p.fill('#f-mail', 'admin'); await p.fill('#f-pass', 'admin');
  await p.evaluate(() => submitAuth(new Event('submit'))); await p.waitForTimeout(600);
  const total = await p.evaluate(() => P.length);
  const cont = (t) => p.evaluate(() => parseInt((document.querySelector('.m-count span') || {}).textContent.replace(/\./g, '') || '-1', 10));
  // Início
  await p.evaluate(() => { S.stack = []; go('home', null, true) }); await p.waitForTimeout(350);
  const rotulos = await p.evaluate(() => [...document.querySelectorAll('.cats .cat')].map(c => c.textContent.trim()));
  ok(rotulos.length === 9, `Início: 9 categorias (${rotulos.length})`);
  for (const r of ['Padarias', 'Docerias', 'Cafeterias', 'Temáticos']) ok(rotulos.includes(r), `Início: atalho "${r}"`);
  ok(await p.evaluate(() => /padarias/.test(document.querySelector('.kpi-line').textContent)), 'Início: resumo mostra padarias');
  // Padarias: atalho leva à Explorar só com padarias
  await p.evaluate(() => document.querySelector('[data-act="cat:explore:Padaria"]').click()); await p.waitForTimeout(350);
  const nPad = await p.evaluate(() => P.filter(x => x.type === 'Padaria').length);
  ok(await p.evaluate(() => S.route.n) === 'explore' && (await cont()) === nPad, `atalho Padarias: Explorar mostra ${nPad} padarias (${await cont()})`);
  ok(await p.evaluate(() => { const t = [...document.querySelectorAll('.m-tag')]; return t.length > 0 && t.every(x => /Padaria/.test(x.textContent)); }), 'cartões de padaria carregam o rótulo do tipo');
  // Temáticos: chip na Explorar
  await p.evaluate(() => { S.filt = { q: '', types: new Set(), prices: new Set(), maxDist: null, minRating: 0, cuisines: new Set() }; go('explore', null, true) }); await p.waitForTimeout(300);
  const chips = await p.evaluate(() => [...document.querySelectorAll('.m-chips .chip')].map(c => c.textContent.trim()));
  for (const r of ['Padarias', 'Docerias', 'Cafeterias', 'Temáticos']) ok(chips.includes(r), `Explorar: chip "${r}"`);
  const nTem = await p.evaluate(() => P.filter(x => x.tematico).length);
  await p.click('[data-act="qtem:tematico"]'); await p.waitForTimeout(300);
  ok(await p.evaluate(() => S.filt.tematico === true) && (await cont()) === nTem, `chip Temáticos: ${nTem} lugares (${await cont()})`);
  ok(await p.evaluate(() => document.querySelector('[data-act="qtem:tematico"]').getAttribute('aria-pressed') === 'true'), 'chip Temáticos marcado (aria-pressed)');
  ok(await p.evaluate(() => [...document.querySelectorAll('.m-tag')].some(t => /Temático/.test(t.textContent))), 'cartão temático mostra "Temático"');
  // Doceria e Cafeteria pelos chips de tipo
  await p.click('[data-act="qall"]'); await p.waitForTimeout(250);
  ok((await cont()) === total, `Todos: volta ao total (${total})`);
  for (const [tipo, rotulo] of [['Doceria', 'Docerias'], ['Cafeteria', 'Cafeterias']]) {
    await p.click(`[data-act="qtype:${tipo}"]`); await p.waitForTimeout(250);
    const n = await p.evaluate(t => P.filter(x => x.type === t).length, tipo);
    ok((await cont()) === n, `chip ${rotulo}: ${n} lugares (${await cont()})`);
    await p.click(`[data-act="qtype:${tipo}"]`); await p.waitForTimeout(200);
  }
  // Temático combina com tipo: Restaurante + Temático só mostra os temáticos restaurantes
  await p.click('[data-act="qtem:tematico"]'); await p.waitForTimeout(200);
  await p.click('[data-act="qtype:Restaurante"]'); await p.waitForTimeout(250);
  const nRT = await p.evaluate(() => P.filter(x => x.tematico && x.type === 'Restaurante').length);
  ok((await cont()) === nRT, `Restaurante + Temático: ${nRT} (${await cont()})`);
  await p.click('[data-act="qall"]'); await p.waitForTimeout(200);
  ok(await p.evaluate(() => !S.filt.tematico && S.filt.types.size === 0), 'Todos limpa tipo e temático');
  ok(er.length === 0, `sem erros de JavaScript ${JSON.stringify(er)}`);
  await b.close(); console.log(f ? f + ' FALHAS' : 'TUDO OK'); process.exit(f ? 1 : 0);
})();
