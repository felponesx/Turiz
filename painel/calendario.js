/* Calendário de eventos, feriados e movimento esperado. Funções puras (sem rede, sem DOM), testadas com node.
   Movimento esperado = ESTIMATIVA POR REGRAS (dia da semana, eventos captados, feriados e datas de grande consumo).
   Não usa dados reais de movimento dos bares: o Google Maps não oferece "horários de pico" pela API oficial. */
(function (raiz) {
  const pad = (n) => String(n).padStart(2, "0");
  const chave = (d) => `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
  const utc = (a, m, d) => new Date(Date.UTC(a, m - 1, d));
  const soma = (d, n) => new Date(d.getTime() + n * 864e5);

  function pascoa(ano) {   // algoritmo de Meeus/Jones/Butcher
    const a = ano % 19, b = Math.floor(ano / 100), c = ano % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
    const mes = Math.floor((h + l - 7 * m + 114) / 31), dia = ((h + l - 7 * m + 114) % 31) + 1;
    return utc(ano, mes, dia);
  }
  function nesimoDomingo(ano, mes, n) { const p = utc(ano, mes, 1); return soma(p, (7 - p.getUTCDay()) % 7 + (n - 1) * 7); }

  const NAC = "feriado_nacional", EST = "feriado_estadual", MUN = "feriado_municipal", FAC = "ponto_facultativo", ESP = "data_especial";
  const ROTULO_TIPO = { [NAC]: "Feriado nacional", [EST]: "Feriado estadual (SP)", [MUN]: "Feriado municipal (São Paulo)", [FAC]: "Ponto facultativo", [ESP]: "Data de grande consumo" };

  const cache = {};
  function feriados(ano) {
    if (cache[ano]) return cache[ano];
    const m = {}, add = (d, nome, tipo) => { const k = typeof d === "string" ? d : chave(d); if (!m[k] || (m[k].tipo === ESP && tipo !== ESP)) m[k] = { nome, tipo }; };
    const fixo = (mes, dia, nome, tipo) => add(`${ano}-${pad(mes)}-${pad(dia)}`, nome, tipo);
    fixo(1, 1, "Confraternização Universal", NAC); fixo(4, 21, "Tiradentes", NAC); fixo(5, 1, "Dia do Trabalho", NAC); fixo(9, 7, "Independência do Brasil", NAC);
    fixo(10, 12, "Nossa Senhora Aparecida", NAC); fixo(11, 2, "Finados", NAC); fixo(11, 15, "Proclamação da República", NAC); if (ano >= 2024) fixo(11, 20, "Consciência Negra", NAC); fixo(12, 25, "Natal", NAC);
    fixo(1, 25, "Aniversário de São Paulo", MUN); fixo(7, 9, "Revolução Constitucionalista (1932)", EST);
    const p = pascoa(ano);
    add(soma(p, -48), "Carnaval (segunda)", FAC); add(soma(p, -47), "Carnaval (terça)", FAC); add(soma(p, -46), "Quarta-feira de Cinzas (até 14h)", FAC);
    add(soma(p, -2), "Sexta-feira Santa", NAC); add(p, "Páscoa", ESP); add(soma(p, 60), "Corpus Christi", FAC);
    fixo(6, 12, "Dia dos Namorados", ESP); add(nesimoDomingo(ano, 5, 2), "Dia das Mães", ESP); add(nesimoDomingo(ano, 8, 2), "Dia dos Pais", ESP);
    fixo(12, 24, "Véspera de Natal", ESP); fixo(12, 31, "Réveillon", ESP);
    return (cache[ano] = m);
  }
  const infoDia = (k) => feriados(+k.slice(0, 4))[k] || null;
  const ehFeriado = (i) => !!i && [NAC, EST, MUN].includes(i.tipo);
  const diaSemana = (k) => new Date(k + "T12:00:00Z").getUTCDay();          // 0 = domingo
  const vizinho = (k, n) => chave(soma(new Date(k + "T12:00:00Z"), n));

  /* eventos por dia: cancelados não contam; evento de vários dias (até 7) conta em cada dia; os mais longos contam só no dia de início */
  function agruparEventos(eventos) {
    const m = {};
    for (const e of eventos || []) {
      if (!e || !e.inicio || e.status === "cancelado") continue;
      const ini = e.inicio.slice(0, 10), fim = (e.fim || e.inicio).slice(0, 10);
      const dias = Math.round((new Date(fim + "T12:00:00Z") - new Date(ini + "T12:00:00Z")) / 864e5);
      const n = dias >= 0 && dias <= 7 ? dias : 0;
      for (let i = 0; i <= n; i++) (m[vizinho(ini, i)] = m[vizinho(ini, i)] || []).push(e);
    }
    return m;
  }

  /* pontos: dia da semana (qui 1, sex 2, sáb 2, dom 1) + eventos (1–2: 1; 3–5: 2; 6 ou mais: 3) + feriado, véspera ou emenda (1) + data de grande consumo (1) */
  const NIVEIS = [[6, "muito_alto", "Muito alto"], [4, "alto", "Alto"], [2, "moderado", "Moderado"], [0, "baixo", "Baixo"]];
  function movimento(k, nEventos) {
    const razoes = [], dow = diaSemana(k), info = infoDia(k);
    const base = { 4: [1, "quinta-feira"], 5: [2, "sexta-feira"], 6: [2, "sábado"], 0: [1, "domingo"] }[dow];
    if (base) razoes.push({ pts: base[0], txt: `Dia da semana: ${base[1]}` });
    const pe = nEventos >= 6 ? 3 : nEventos >= 3 ? 2 : nEventos >= 1 ? 1 : 0;
    if (pe) razoes.push({ pts: pe, txt: `${nEventos} ${nEventos === 1 ? "evento captado" : "eventos captados"}` });
    if (ehFeriado(info) || (info && info.tipo === FAC)) razoes.push({ pts: 1, txt: info.nome });
    else if (info && info.tipo === ESP) razoes.push({ pts: 1, txt: info.nome });
    else {
      const amanha = infoDia(vizinho(k, 1)), ontem = infoDia(vizinho(k, -1));
      if (dow === 1 && ehFeriado(amanha)) razoes.push({ pts: 1, txt: `Emenda: ${amanha.nome} na terça` });
      else if (dow === 5 && ehFeriado(ontem)) razoes.push({ pts: 1, txt: `Emenda: ${ontem.nome} na quinta` });
      else if (ehFeriado(amanha) && dow >= 1 && dow <= 5) razoes.push({ pts: 1, txt: `Véspera de ${amanha.nome}` });
      else if (ehFeriado(ontem) && dow >= 1 && dow <= 5) razoes.push({ pts: 0, txt: `Depois de ${ontem.nome}` });
    }
    const pts = razoes.reduce((a, r) => a + r.pts, 0);
    const [, id, rotulo] = NIVEIS.find(([min]) => pts >= min);
    return { pts, nivel: id, rotulo, razoes };
  }
  const barras = (nivel) => ({ baixo: 1, moderado: 2, alto: 3, muito_alto: 4 })[nivel] || 1;
  function diasDoMes(ano, mes) {       // 6 semanas completas (domingo a sábado) com os dias dos meses vizinhos
    const primeiro = utc(ano, mes, 1), ini = soma(primeiro, -primeiro.getUTCDay()), out = [];
    for (let i = 0; i < 42; i++) { const d = soma(ini, i); out.push({ chave: chave(d), dia: d.getUTCDate(), doMes: d.getUTCMonth() === mes - 1 }); }
    return out;
  }
  const API = { pascoa, feriados, infoDia, ehFeriado, agruparEventos, movimento, barras, diasDoMes, diaSemana, ROTULO_TIPO, TIPOS: { NAC, EST, MUN, FAC, ESP } };
  if (typeof module !== "undefined" && module.exports) module.exports = API; else raiz.CAL = API;
})(typeof window !== "undefined" ? window : globalThis);
