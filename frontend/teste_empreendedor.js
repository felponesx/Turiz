/* Turiz Empreendedor (protótipo): estados sem servidor, painel com dados de exemplo, 6 abas, formulários, permissões, acessibilidade e 360 px.
   ATENÇÃO: este teste usa o servidor SIMULADO da prévia (empreendedor/emp-demo.js), que existe só no protótipo de DESENVOLVIMENTO. O protótipo
   publicado passa por patch_sem_exemplos.py, que remove esse servidor e a "Casa Exemplo"; nele só vale a parte 1 (sem servidor) e o teste_sem_exemplos.js.
   O painel real é testado contra a API de verdade em teste_empreendedor_real.py. Uso: NODE_PATH=/opt/node-tools/node_modules node teste_empreendedor.js /caminho/turiz.html */
const { chromium } = require('playwright');
const fs = require('fs');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
(async () => {
  const b = await chromium.launch(); let f = 0;
  const ok = (c, m) => { console.log(c ? 'OK   ' : 'FALHA', m); if (!c) f++ };
  const ctx = await b.newContext({ viewport: { width: 360, height: 740 }, isMobile: true, reducedMotion: 'reduce' });
  const p = await ctx.newPage(); const er = [];
  p.on('pageerror', e => er.push(e.message));
  await p.goto('file://' + process.argv[2]); await p.waitForTimeout(500);
  const txt = () => p.evaluate(() => document.body.innerText);
  const clk = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) throw new Error('sem ' + s); e.click() }, sel);
  const esp = ms => p.waitForTimeout(ms);
  const axe = async nome => { await p.addScriptTag({ content: AXE }).catch(() => {}); const r = await p.evaluate(async () => await axe.run(document.querySelector('.emp') || document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa'] })); ok(r.violations.length === 0, `${nome}: sem violações axe ` + r.violations.map(v => v.id + ':' + v.nodes.map(n => n.target.join(' ')).slice(0, 2).join('|')).join(',')) };

  /* ---- 1. Configurações → EMPREENDEDOR (sem servidor: prévia) ---- */
  await p.evaluate(() => { S.stack = []; go('settings', null, true) }); await esp(500);
  ok(/Empreendedor/.test(await txt()), 'Configurações tem a seção Empreendedor');
  ok(await p.evaluate(() => !!document.querySelector('[data-act="emp:entrarpainel"],[data-act="emp:novaentrada"]')), 'a seção tem uma entrada para o painel');
  await clk('[data-act="emp:entrarpainel"]'); await esp(900);
  let t = await txt();
  ok(/Prévia sem servidor/.test(t), 'sem servidor: estado "Prévia sem servidor" (nada inventado)');
  ok(!/\d+ visualizações|Visão geral|R\$ \d/.test(t), 'sem servidor: nenhum número aparece');
  await axe('estado sem servidor');
  await clk('[data-act="emp:sair"]'); await esp(300);
  ok(await p.evaluate(() => S.route.n === 'settings'), 'Voltar ao app retorna às Configurações');

  /* ---- 2. demonstração com dados de exemplo ---- */
  await p.evaluate(() => { PNL.st.demo = true; PNL.reset(); PNL.st.demo = true; go('emp') }); await esp(1500);
  await p.waitForFunction(() => /Visita confirmada pelo estabelecimento/.test(document.body.innerText), null, { timeout: 8000 }).catch(() => {});
  t = await txt();
  ok(/Dados de exemplo/.test(t), 'demonstração marcada como "Dados de exemplo"');
  ok(/Casa Exemplo/.test(t) && /Visão geral/.test(t), 'painel abre na Visão geral da empresa');
  const tabs = await p.evaluate(() => [...document.querySelectorAll('.emp-tabs button')].map(x => x.innerText.trim()));
  ok(tabs.join('|') === 'Visão geral|Empresa|Publicações|Mercado|Marketing|Mais', 'seis abas: ' + tabs.join('|'));
  ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), '360 px sem rolagem horizontal (visão geral)');
  ok(await p.evaluate(() => !!document.querySelector('svg.emp-chart')), 'gráfico SVG de evolução renderizado');
  ok(/Fluxo de pessoas/i.test(t) && /Visita confirmada pelo estabelecimento/.test(t), 'fluxo separa clique/rota de visita confirmada');
  /* período */
  await clk('[data-act="emp:per:7d"]'); await esp(700);
  ok(await p.evaluate(() => PNL.st.per === '7d' && document.querySelectorAll('svg.emp-chart text').length > 0), 'trocar para 7 dias recarrega os dados');
  await clk('[data-act="emp:per:personalizado"]'); await esp(300);
  ok(await p.evaluate(() => !!document.querySelector('#pd-de')), 'período personalizado abre as datas');
  await p.evaluate(() => { document.querySelector('#pd-de').value = '2026-12-10'; document.querySelector('#pd-ate').value = '2026-12-01'; document.querySelector('form[data-emp-form=periodo]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(200);
  ok(/anterior ou igual/.test(await p.evaluate(() => document.querySelector('#pd-err').textContent)), 'datas invertidas são recusadas com mensagem');
  await p.evaluate(() => closeSheet()); await esp(300);
  await clk('[data-act="emp:per:30d"]'); await esp(500);
  await axe('visão geral');

  /* ---- 3. cada aba ---- */
  const abas = { empresa: /Minha empresa/, pub: /Publicações/, mercado: /Inteligência de mercado/, mkt: /Marketing/, mais: /Equipe e permissões/ };
  for (const [k, re] of Object.entries(abas)) {
    await clk(`[data-act="emp:aba:${k}"]`); await esp(800);
    ok(re.test(await txt()), `aba ${k} renderiza`);
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `aba ${k}: sem rolagem horizontal em 360 px`);
  }
  await clk('[data-act="emp:aba:mercado"]'); await esp(800); t = await txt();
  ok(/Comparado à mediana de 7 empresas/.test(t) && /Só mostramos|Mostramos só a diferença/.test(t), 'mercado: comparação só em % e com regra de privacidade visível');
  await axe('mercado');
  await clk('[data-act="emp:aba:mkt"]'); await esp(800); t = await txt();
  ok(/Veiculação paga ainda não disponível/.test(t) && /R\$ 0,00/.test(t) && /Nada é cobrado hoje/.test(t), 'marketing: honesto sobre veiculação paga indisponível e investimento zero');
  ok(/Retorno estimado/.test(t) && !/Retorno estimado\s*R\$/.test(t), 'marketing: retorno estimado não é inventado');
  await axe('marketing');

  /* ---- 4. Minha empresa: cadastro, horários, salvar ---- */
  await clk('[data-act="emp:aba:empresa"]'); await esp(500);
  await clk('[data-act="emp:sub:cad:horarios"]'); await esp(500);
  ok(/Horários de funcionamento/.test(await txt()) && await p.evaluate(() => !!document.querySelector('input[type=time]')), 'editor do cadastro abre na seção de horários');
  await p.evaluate(() => { const i = document.querySelector('#f-descricao') || document.querySelector('[data-f=descricao]'); i.value = 'Nova descrição de teste com mais de vinte caracteres.'; i.dispatchEvent(new Event('input', { bubbles: true })) });
  ok(await p.evaluate(() => PNL.st.sujo === true), 'editar marca o formulário como alterado');
  await clk('[data-act="emp:volta"]'); await esp(300);
  ok(await p.evaluate(() => !!document.querySelector('#sheet.open')) && /Descartar alterações/.test(await txt()), 'sair com alterações pergunta antes de descartar');
  await clk('[data-act="close"]'); await esp(300);
  await p.evaluate(() => document.querySelector('form#emp-cad').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }))); await esp(700);
  ok(await p.evaluate(() => PNL.st.e.descricao.startsWith('Nova descrição')) && await p.evaluate(() => PNL.st.sujo === false), 'salvar atualiza a empresa e limpa o estado de alteração');
  await axe('cadastro');
  await clk('[data-act="emp:volta"]'); await esp(300);

  /* ---- 5. Cardápio: criar prato com validação ---- */
  await clk('[data-act="emp:sub:itens"]'); await esp(700);
  ok(/Risoto de cogumelos/.test(await txt()), 'cardápio lista os itens por categoria');
  await clk('[data-act="emp:sub:item_ed"]'); await esp(400);
  await p.evaluate(() => document.querySelector('form[data-emp-form=item]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }))); await esp(200);
  ok(/Informe o nome/.test(await p.evaluate(() => document.querySelector('#item-err').textContent)), 'item sem nome é recusado com mensagem');
  await p.evaluate(() => { const n = document.querySelector('[data-f=nome]'); n.value = 'Pizza de teste'; n.dispatchEvent(new Event('input', { bubbles: true })); const pr = document.querySelector('[data-f=preco]'); pr.value = 'abc'; pr.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('form[data-emp-form=item]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(200);
  ok(/Preço inválido/.test(await p.evaluate(() => document.querySelector('#item-err').textContent)), 'preço inválido é recusado');
  await p.evaluate(() => { const pr = document.querySelector('[data-f=preco]'); pr.value = '49,90'; pr.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('form[data-emp-form=item]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(900);
  ok(/Pizza de teste/.test(await txt()) && /R\$ 49,90/.test(await txt()), 'item criado aparece na lista com o preço');
  await clk('[data-act="emp:volta"]'); await esp(300);

  /* ---- 6. Publicação: criar rascunho, publicar ---- */
  await clk('[data-act="emp:aba:pub"]'); await esp(700);
  ok(/Chegou o risoto de cogumelos/.test(await txt()) && /Programada/.test(await txt()), 'publicações listam publicada, programada e rascunho');
  await clk('[data-act="emp:sub:pub_ed"]'); await esp(500);
  ok((await p.evaluate(() => document.querySelectorAll('[data-act^="emp:settpub:"]').length)) === 11, 'onze tipos de publicação');
  await p.evaluate(() => { const n = document.querySelector('[data-f=titulo]'); n.value = 'Promoção de teste'; n.dispatchEvent(new Event('input', { bubbles: true })) });
  await p.evaluate(() => { PNL.st._modoPub = 'publicar'; document.querySelector('form[data-emp-form=pub]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(900);
  ok(/Promoção de teste/.test(await txt()) && /Publicada/.test(await txt()), 'publicar leva à lista com a publicação publicada');

  /* ---- 7. Cupom e balcão ---- */
  await clk('[data-act="emp:aba:mkt"]'); await esp(500);
  await clk('[data-act="emp:sub:balcao"]'); await esp(400);
  await p.evaluate(() => { const c = document.querySelector('[data-f=bc_codigo]'); c.value = 'xxxx9999'; c.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('form[data-emp-form=balcao]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(700);
  ok(/Código não encontrado/.test(await txt()), 'balcão: código inexistente mostra erro');
  await p.evaluate(() => { const c = document.querySelector('[data-f=bc_codigo]'); c.value = 'DEMO1234'; c.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('form[data-emp-form=balcao]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(700);
  ok(/Cupom confirmado/.test(await txt()), 'balcão: código válido confirma o uso');
  await axe('balcão');
  await clk('[data-act="emp:volta"]'); await esp(300);
  await clk('[data-act="emp:sub:camp_ed"]'); await esp(400);
  await p.evaluate(() => { const n = document.querySelector('[data-f=nome]'); n.value = 'Campanha de teste'; n.dispatchEvent(new Event('input', { bubbles: true })); PNL.st._modoCamp = 'planejar'; document.querySelector('form[data-emp-form=camp]').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true })) }); await esp(900);
  ok(/Complete: texto da campanha/.test(await p.evaluate(() => document.querySelector('#camp-err')?.textContent || '')), 'planejar campanha incompleta lista o que falta');

  /* ---- 8. Mais: equipe, notificações, histórico, ajuda, suporte ---- */
  await clk('[data-act="emp:volta"]'); await esp(300);
  if (await p.evaluate(() => !!document.querySelector('[data-act="emp:descartar"]'))) { await clk('[data-act="emp:descartar"]'); await esp(300); }
  await clk('[data-act="emp:aba:mais"]'); await esp(400);
  await clk('[data-act="emp:sub:equipe"]'); await esp(700);
  t = await txt();
  ok(/Ana \(exemplo\)/.test(t) && /Gerar código de convite/.test(t) && /O que cada papel pode fazer/i.test(t), 'equipe lista membros, convite e permissões por papel');
  await axe('equipe');
  await clk('[data-act="emp:volta"]'); await esp(300);
  await clk('[data-act="emp:notif"]'); await esp(700);
  ok(/Pico de visualizações do perfil/.test(await txt()), 'notificações listam os avisos');
  await clk('[data-act="emp:volta"]'); await esp(300);
  await clk('[data-act="emp:sub:hist"]'); await esp(600);
  ok(/Cadastro enviado para análise/.test(await txt()), 'histórico traduz as ações');
  await clk('[data-act="emp:volta"]'); await esp(300);
  await clk('[data-act="emp:sub:ajuda"]'); await esp(400);
  ok(await p.evaluate(() => document.querySelectorAll('details.emp-sec').length >= 8), 'central de ajuda com perguntas');
  await clk('[data-act="emp:volta"]'); await esp(300);
  await clk('[data-act="emp:sub:suporte"]'); await esp(400);
  ok(/Canal de atendimento ainda não configurado/.test(await txt()), 'suporte é honesto sobre canal não configurado');
  await clk('[data-act="emp:volta"]'); await esp(300);

  /* ---- 9. sair e privacidade da tela ---- */
  ok(!/\d{2}\.\d{3}\.\d{3}\/\d{4}-\d{2}/.test(await txt()), 'nenhum CNPJ formatado aparece no painel');
  await p.evaluate(() => PNL.st.demo = false);
  ok(er.length === 0, 'sem erros JS ' + JSON.stringify(er));
  await b.close(); console.log(f ? f + ' FALHAS' : 'TUDO OK'); process.exit(f ? 1 : 0);
})();
