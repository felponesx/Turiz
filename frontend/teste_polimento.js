/* Polimento visual (frontend/polimento): regressões encontradas na revisão de 06/12/2026.
   - chip escolhido legível no modo claro (antes: texto branco em fundo branco);
   - ícones da seção "Empreendedor" em Configurações desenhados (antes: molduras vazias), inclusive depois de abrir o painel;
   - painel da empresa no computador: menu na coluna estreita, conteúdo na larga;
   - abas: nenhum rótulo quebra em duas linhas; com muitas abas o trilho rola e a escolhida fica à vista;
   - animações: interruptor, chip e destaque do menu do painel; nada disso com "Reduzir animações";
   - sem erros de JavaScript.
   Uso: NODE_PATH=/opt/node-tools/node_modules node teste_polimento.js /caminho/turiz.html */
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); let f = 0;
  const ok = (c, m) => { console.log(c ? 'OK   ' : 'FALHA', m); if (!c) f++; };
  const lum = c => { const m = c.match(/[\d.]+/g).map(Number); const g = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * g(m[0]) + .7152 * g(m[1]) + .0722 * g(m[2]); };
  const cr = (a, c) => { const x = lum(a), y = lum(c); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  for (const [nome, reduz] of [['animado', 'no-preference'], ['reduzido', 'reduce']]) {
    const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: reduz });
    const p = await ctx.newPage(); const er = [];
    p.on('pageerror', e => er.push(e.message));
    await p.goto('file://' + process.argv[2]); await p.waitForTimeout(3000);
    const bn = await p.$('#pv-banner [data-act="pv:aceitar"]'); if (bn) await bn.click();
    await p.evaluate(() => applyTheme('light'));
    const ir = async (r, extra = '') => { await p.evaluate(`try{closeSheet()}catch(e){};S.stack=[];go('${r}',null,true);${extra}`); await p.waitForTimeout(500); };
    // 1. chips escolhidos legíveis
    for (const [r, sel] of [['explore', '#root .m-chips .chip[aria-pressed="true"]'], ['parties', '#root .m-cats .chip[aria-pressed="true"]']]) {
      await ir(r);
      const c = await p.evaluate(s => { const e = document.querySelector(s); if (!e) return null; const cs = getComputedStyle(e); return [cs.color, cs.backgroundColor, e.textContent.trim()]; }, sel);
      ok(c && cr(c[0], c[1]) >= 4.5, `[${nome}] ${r}: chip escolhido "${c && c[2]}" legível (contraste ${c ? cr(c[0], c[1]).toFixed(1) : '-'})`);
    }
    await ir('explore', 'filterSheet&&sheet(filterSheet())'); await p.waitForTimeout(300);
    await p.evaluate(() => { const c = document.querySelector('#panel [data-act="fdist:3"]'); c && c.click(); }); await p.waitForTimeout(250);     // sem preço/nota reais não há chip marcado por padrão: escolhe "Até 3 km"
    const fc = await p.evaluate(() => { const e = document.querySelector('#panel .chip[aria-pressed="true"]'); const cs = getComputedStyle(e); return [cs.color, cs.backgroundColor]; });
    ok(cr(fc[0], fc[1]) >= 4.5, `[${nome}] folha de filtros: escolha legível`);
    ok(await p.evaluate(() => { const r = document.querySelector('#panel>.row:last-child'); return r && getComputedStyle(r).position === 'sticky'; }), `[${nome}] folha de filtros: rodapé "Limpar / Ver resultados" fixo`);
    // 2. abas sem quebra de linha
    for (const r of ['parties', 'favs', 'settings', 'legal', 'missions', 'history']) {
      await ir(r);
      const t = await p.evaluate(() => [...document.querySelectorAll('#root .tabs>button')].map(x => [x.textContent.trim(), Math.round(x.getBoundingClientRect().height)]));
      ok(t.length && t.every(([, h]) => h <= 42), `[${nome}] ${r}: abas numa linha só (${t.map(x => x[0] + ':' + x[1]).join(', ')})`);
      ok(await p.evaluate(() => [...document.querySelectorAll('#root .tabs')].every(x => x.querySelector(':scope>.ind') && x.classList.contains('ind-on'))), `[${nome}] ${r}: destaque deslizante presente`);
    }
    await ir('legal');
    await p.evaluate(() => [...document.querySelectorAll('#root .tabs>button')].pop().click()); await p.waitForTimeout(200);
    ok(await p.evaluate(() => { const t = document.querySelector('#root .tabs'), c = t.querySelector('[aria-selected="true"]'); return c.offsetLeft >= t.scrollLeft - 1 && c.offsetLeft + c.offsetWidth <= t.scrollLeft + t.clientWidth + 1; }), `[${nome}] legal: a última aba escolhida fica à vista`);
    // 3. interruptor e chip
    await ir('settings');
    const sw = await p.evaluate(() => { const s = [...document.querySelectorAll('#root .switch[data-act]')].find(x => !/motion/.test(x.dataset.act)); return s && s.dataset.act; });
    await p.click(`[data-act="${sw}"]`); await p.waitForTimeout(30);
    const swc = await p.evaluate(a => document.querySelector(`[data-act="${a}"]`).className, sw);
    ok(reduz === 'reduce' ? !/pl-sw/.test(swc) : /pl-sw-(on|off)/.test(swc), `[${nome}] interruptor: ${reduz === 'reduce' ? 'sem' : 'com'} animação (${swc})`);
    await p.click(`[data-act="${sw}"]`); await p.waitForTimeout(100);
    await ir('explore');
    const ch = await p.evaluate(() => [...document.querySelectorAll('#root .m-chips .chip')].find(x => x.getAttribute('aria-pressed') === 'false').dataset.act);
    await p.click(`#root [data-act="${ch}"]`); await p.waitForTimeout(30);
    const chc = await p.evaluate(a => document.querySelector(`#root [data-act="${a}"]`).className, ch);
    ok(reduz === 'reduce' ? !/pl-pop/.test(chc) : /pl-pop/.test(chc), `[${nome}] chip: ${reduz === 'reduce' ? 'sem' : 'com'} animação ao escolher`);
    await p.evaluate(() => document.querySelector('#root [data-act="qall"]').click()); await p.waitForTimeout(100);
    // 4. Configurações → Empreendedor: ícones desenhados, também depois de abrir o painel
    await ir('emp'); const temPainel = await p.evaluate(() => { const b = document.querySelector('[data-act="emp:demo"]'); b && b.click(); return !!b; }); await p.waitForTimeout(1200);
    // o painel só abre sem servidor real no protótipo de desenvolvimento (servidor simulado); no publicado, sem exemplos, ele depende da API e é coberto por teste_empreendedor_real.py
    if (temPainel) {
    if (reduz === 'no-preference') {
      await p.evaluate(() => document.querySelectorAll('.emp-tabs button')[2].click()); await p.waitForTimeout(40);
      ok(await p.evaluate(() => { const i = document.querySelector('.emp-tabs .pl-eind'); return !!i && i.getAnimations().length > 0; }), `[${nome}] painel: destaque do menu desliza até a aba`);
    }
    await p.setViewportSize({ width: 1280, height: 860 }); await p.waitForTimeout(300);
    const d = await p.evaluate(() => { const t = document.querySelector('.emp-tabs').getBoundingClientRect(), m = document.querySelector('.emp-main').getBoundingClientRect(), i = document.querySelector('.emp-tabs .pl-eind').getBoundingClientRect(), c = document.querySelector('.emp-tabs [aria-current="page"]').getBoundingClientRect(); return { tw: t.width, tx: t.x, mx: m.x, mw: m.width, ind: Math.abs(i.y - c.y) < 2 && Math.abs(i.width - c.width) < 2 }; });
    ok(d.tw < 260 && d.mx > d.tx + d.tw - 1 && d.mw > 600, `[${nome}] painel no computador: menu à esquerda (${Math.round(d.tw)}px), conteúdo à direita (${Math.round(d.mw)}px)`);
    ok(d.ind, `[${nome}] painel no computador: destaque sobre a aba atual`);
    await p.setViewportSize({ width: 390, height: 844 });
    await p.evaluate(() => { try { PNL.act(['emp', 'sair']) } catch (e) { } });
    } else console.log(`NOTA  [${nome}] painel do empreendedor sem servidor simulado: verificações do painel puladas (ver teste_empreendedor_real.py)`);
    await ir('settings');
    const ic = await p.evaluate(() => { const u = [...document.querySelectorAll('#root use[href^="#e-"]')]; return [u.length, u.filter(x => document.getElementById(x.getAttribute('href').slice(1))).length]; });
    ok(ic[0] > 0 && ic[0] === ic[1], `[${nome}] Configurações → Empreendedor: ${ic[1]}/${ic[0]} ícones desenhados`);
    ok(await p.evaluate(() => new Set([...document.querySelectorAll('[id]')].map(x => x.id)).size === document.querySelectorAll('[id]').length), `[${nome}] sem ids repetidos na página`);
    ok(er.length === 0, `[${nome}] sem erros de JavaScript ${er.join(' | ')}`);
    await ctx.close();
  }
  await b.close(); console.log(f ? `${f} falha(s)` : 'tudo certo'); process.exit(f ? 1 : 0);
})();
