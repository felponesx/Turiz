/* Sem dados de exemplo: o protótipo (depois de patch_sem_exemplos.py) mostra SÓ os lugares existentes e os eventos reais.
   Confere os dados em memória e o texto visível nas telas principais (celular e computador): nenhum selo "Exemplo", nenhuma foto "ilustrativa",
   nenhuma nota/preço/cardápio/avaliação inventados, nenhum evento `demo-…`, histórico/extrato vazios, e nada da camada demo no armazenamento.
   Uso: NODE_PATH=/opt/node-tools/node_modules node teste_sem_exemplos.js /caminho/turiz.html */
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); let f = 0;
  const ok = (c, m) => { console.log(c ? 'OK   ' : 'FALHA', m); if (!c) f++ };
  const RX = /exemplo|ilustrativ|demonstra/i;
  for (const [n, vp, m] of [['mobile', { width: 390, height: 844 }, true], ['desktop', { width: 1440, height: 900 }, false]]) {
    const ctx = await b.newContext({ viewport: vp, isMobile: m, hasTouch: m, reducedMotion: 'reduce' });
    const p = await ctx.newPage(); const er = [];
    p.on('pageerror', e => er.push(e.message));
    await p.goto('file://' + process.argv[2]);
    await p.evaluate(() => go('login', null, true)); await p.fill('#f-mail', 'admin'); await p.fill('#f-pass', 'admin');
    await p.evaluate(() => submitAuth(new Event('submit'))); await p.waitForTimeout(800);
    const txt = () => p.evaluate(() => document.body.innerText);
    const abre = async (r, id) => { await p.evaluate(([r, id]) => { S.stack = []; go(r, id, true) }, [r, id || null]); await p.waitForTimeout(450) };

    // ---- dados em memória
    const d = await p.evaluate(() => ({
      P: P.length, notas: P.filter(x => x.rating != null || x.n || x.price != null).length, desc: P.filter(x => x.desc).length, pratos: P.filter(x => x.dishes.length).length,
      horaDemo: P.filter(x => x.hoursDemo).length, E: E.length, Ereais: E.filter(e => e.real).length, demoIds: Object.keys(EM).filter(k => /^demo/.test(k)).length,
      hist: S.hist.length, ledger: S.ledger.length, demoFav: [...S.fav].length, blocoFotosEx: !!document.getElementById('api-fotos-ex'),
      simbolos: ['DEMO', 'applyDemo', 'demoFor', 'demoEvents', 'fotoEx', 'FEX', 'MENUS'].filter(k => { try { return typeof eval(k) !== 'undefined' } catch (e) { return false } }),
      chaves: Object.keys(localStorage).filter(k => /demo/.test(k)),
      fotosPorTema: [...document.querySelectorAll('img')].filter(i => /fotos_exemplo|commons\.wikimedia/.test(i.src || '')).length }));
    console.log(n, JSON.stringify(d));
    ok(d.P > 20000, `${n}: lugares reais carregados (${d.P})`);
    ok(d.notas === 0 && d.desc === 0 && d.pratos === 0 && d.horaDemo === 0, `${n}: nenhum lugar tem nota, preço, descrição, prato ou horário inventado`);
    ok(d.E === d.Ereais && d.demoIds === 0, `${n}: só eventos reais (${d.Ereais} de ${d.E}), nenhum demo-…`);
    ok(d.hist === 0 && d.ledger === 0 && d.demoFav === 0, `${n}: histórico, extrato e favoritos começam vazios (nada de usuário fictício)`);
    ok(!d.blocoFotosEx && d.fotosPorTema === 0, `${n}: sem o bloco de fotos ilustrativas e sem foto de banco de imagens genérica`);
    ok(d.simbolos.length === 0 && d.chaves.length === 0, `${n}: camada demo não existe mais (${d.simbolos.join(',') || '—'}) nem grava no armazenamento (${d.chaves.join(',') || '—'})`);

    // ---- texto visível das telas
    const pid = await p.evaluate(() => (P.find(x => IMGS[x.id] && plImg(x)) || P[0]).id);
    const semFoto = await p.evaluate(() => P.find(x => !IMGS[x.id]).id);
    const telas = [['home'], ['explore'], ['parties'], ['favs'], ['history'], ['notifs'], ['settings'], ['privacy']];
    for (const [r] of telas) { await abre(r); const t = await txt(); ok(!RX.test(t.replace(/Exemplo de|por exemplo|voce@exemplo\.com/gi, '')), `${n}: tela ${r} sem "exemplo"/"ilustrativa" (${(t.match(RX) || [''])[0]})`) }
    for (const tab of ['sobre', 'cardapio', 'aval', 'eventos']) {
      for (const id of [pid, semFoto]) { await p.evaluate(([t]) => { S.tab.place = t }, [tab]); await abre('place', id); const t = await txt();
        ok(!RX.test(t.replace(/por exemplo/gi, '')), `${n}: lugar ${id} aba ${tab} sem exemplo (${(t.match(RX) || [''])[0]})`) } }
    await abre('place', semFoto); const semImg = await p.evaluate(() => ({ img: document.querySelectorAll('.hero img.evimg, .ph img.evimg').length, ilus: document.querySelectorAll('.ilus, .ilus-ic').length }));
    ok(semImg.img === 0 && semImg.ilus === 0, `${n}: lugar sem foto real não recebe foto de banco de imagens nem selo ilustrativo ${JSON.stringify(semImg)}`);
    const ev = await p.evaluate(() => (E.find(e => e.real) || {}).id);
    if (ev) { await abre('event', ev); ok(!RX.test((await txt()).replace(/por exemplo/gi, '')), `${n}: evento real sem "exemplo"`) }
    // ---- painel do empreendedor sem servidor: nada inventado e sem botão de demonstração
    await abre('settings'); const ent = await p.evaluate(() => !!document.querySelector('[data-act="emp:entrarpainel"]'));
    if (ent) { await p.evaluate(() => document.querySelector('[data-act="emp:entrarpainel"]').click()); await p.waitForTimeout(900);
      const t = await txt(); ok(/Prévia sem servidor/.test(t) && !/Ver com dados de exemplo|Casa Exemplo|Dados de exemplo/.test(t) && !(await p.evaluate(() => !!document.querySelector('[data-act="emp:demo"]'))), `${n}: painel sem servidor não oferece demonstração`) }
    await p.screenshot({ path: `${process.env.SHOTS || '.'}/semex-${n}.png` });
    ok(er.length === 0, `${n}: sem erros JS ${JSON.stringify(er).slice(0, 200)}`);
    await ctx.close();
  }
  await b.close(); console.log(f ? f + ' FALHAS' : 'TUDO OK'); process.exit(f ? 1 : 0);
})();
