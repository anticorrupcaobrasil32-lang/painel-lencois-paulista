/* painel.js: desenhos do painel Lençóis Paulista 2026 (números, gráficos e tabelas).
   Os dados vêm dos arquivos gerados por scripts/gerar_painel.py e scripts/gerar_alertas.py. */
(function () {
  var L = d3.formatLocale({decimal: ',', thousands: '.', grouping: [3], currency: ['R$ ', ''], minus: '−'});
  var nInt = L.format(',.0f'), n1 = L.format(',.1f');
  var sinal = (v) => (v < 0 ? '−' : '');
  var brl = (v) => sinal(v) + 'R$ ' + nInt(Math.abs(v));
  function curto(v) {
    var a = Math.abs(v), s = sinal(v);
    if (a >= 1e9) return s + 'R$ ' + n1(a / 1e9) + ' bi';
    if (a >= 1e6) return s + 'R$ ' + n1(a / 1e6) + ' mi';
    if (a >= 1e3) return s + 'R$ ' + nInt(a / 1e3) + ' mil';
    return s + 'R$ ' + nInt(a);
  }
  var pct = (v) => n1(v) + '%';
  function fmt(k, v) {
    if (v == null || v === '') return '—';
    var x = +v;
    switch (k) {
      case 'brl': return brl(x);
      case 'curto': return curto(x);
      case 'int': return nInt(x);
      case 'pct': return pct(x);
      case 'x': return n1(x) + '×';
      case 'data': return String(v).slice(0, 10);
      default: return String(v);
    }
  }

  /* cores das legendas escritas no HTML */
  document.querySelectorAll('[data-cor]').forEach((i) => { i.style.background = dash.colors[+i.getAttribute('data-cor')] || dash.colors[0]; });

  /* estado de carga: tira o placeholder quando a fonte deixa de carregar */
  function estado(el, d) {
    if (d.status === 'loading') { el.classList.add('dash-skeleton'); return 'loading'; }
    el.classList.remove('dash-skeleton');
    return d.status;
  }
  function aviso(el, texto) {
    var p = document.createElement('p');
    p.className = 'lp-aviso';
    p.textContent = texto;
    el.replaceChildren(p);
  }
  function linha(d, el) {
    var w = el.getAttribute('data-where');
    if (w) {
      var i = w.indexOf('='), c = decodeURIComponent(w.slice(0, i)), v = decodeURIComponent(w.slice(i + 1));
      return d.data.find((r) => String(r[c]) === v);
    }
    return d.data[+(el.getAttribute('data-row') || 0)];
  }

  /* calc: peso das transferências correntes na receita bruta */
  dash.calc('pct_transferencias', {
    inputs: ['receita_origem'],
    title: 'Peso das transferências na receita',
    description: 'Transferências correntes sobre a soma das receitas brutas por origem, em %.',
    fn: (origem) => {
      var total = d3.sum(origem, (r) => +r.valor);
      var transf = origem.find((r) => r.origem === 'Transferências correntes');
      return total && transf ? Math.round((+transf.valor / total) * 1000) / 10 : null;
    }
  });

  /* um número de uma linha de um conjunto de dados (ou de um calc) */
  dash.draw('cel', function (el) {
    var d = dash.data(el.getAttribute('data-source'));
    if (estado(el, d) !== 'ok') { el.textContent = '—'; return; }
    var f = el.getAttribute('data-field'), v;
    if (f) { var r = linha(d, el); v = r ? r[f] : null; } else v = d.data;
    el.textContent = fmt(el.getAttribute('data-fmt'), v);
  });

  /* dica (tooltip) dentro da caixa do gráfico */
  function dica(caixa) {
    var t = document.createElement('div');
    t.className = 'lp-tip';
    t.hidden = true;
    caixa.appendChild(t);
    return {
      mostra: function (linhas, ev) {
        t.replaceChildren();
        linhas.forEach(function (l, i) {
          var dv = document.createElement('div');
          if (i === 0) dv.className = 'lp-tip-t';
          dv.textContent = l;
          t.appendChild(dv);
        });
        t.hidden = false;
        var b = caixa.getBoundingClientRect(), x = ev.clientX - b.left + 14, y = ev.clientY - b.top + 14;
        var w = t.offsetWidth, h = t.offsetHeight;
        if (x + w > b.width) x = Math.max(0, ev.clientX - b.left - w - 14);
        if (y + h > b.height) y = Math.max(0, ev.clientY - b.top - h - 14);
        t.style.left = x + 'px';
        t.style.top = y + 'px';
      },
      some: function () { t.hidden = true; }
    };
  }

  /* desenho genérico: cuida dos estados e chama monta(el, linhas) */
  function grafico(nome, fonte, monta) {
    dash.draw(nome, function (el) {
      var d = dash.data(fonte), st = estado(el, d);
      if (st === 'loading') { el.replaceChildren(); return; }
      if (st === 'error') { aviso(el, 'Não foi possível carregar estes dados.'); return; }
      if (st !== 'ok') { el.replaceChildren(); return; }
      if (!d.data.length) { aviso(el, 'Sem dados para mostrar.'); return; }
      monta(el, d.data);
    });
  }

  /* barras horizontais em HTML: rótulo | barra | valor */
  function barras(el, linhas, o) {
    el.replaceChildren();
    el.classList.toggle('lp-estreito', el.clientWidth < 460);
    var max = d3.max(linhas, o.valor) || 1;
    var lista = document.createElement('div');
    lista.className = 'lp-barras';
    lista.setAttribute('role', 'list');
    el.appendChild(lista);
    var tip = dica(el);
    linhas.forEach(function (r) {
      var item = document.createElement('div');
      item.className = 'lp-barra';
      item.setAttribute('role', 'listitem');
      var rot = document.createElement('span');
      rot.className = 'lp-barra-rot';
      rot.textContent = o.rotulo(r);
      var trilho = document.createElement('span');
      trilho.className = 'lp-barra-trilho';
      var b = document.createElement('span');
      b.className = 'lp-barra-b';
      b.style.width = Math.max(0.6, (o.valor(r) / max) * 100) + '%';
      b.style.background = dash.colors[0];
      trilho.appendChild(b);
      var val = document.createElement('span');
      val.className = 'lp-barra-v';
      val.textContent = o.texto(r);
      item.append(rot, trilho, val);
      item.addEventListener('pointerenter', (ev) => { tip.mostra(o.dica(r), ev); item.classList.add('lp-ativo'); });
      item.addEventListener('pointermove', (ev) => tip.mostra(o.dica(r), ev));
      item.addEventListener('pointerleave', () => { tip.some(); item.classList.remove('lp-ativo'); });
      lista.appendChild(item);
    });
  }

  grafico('g-origem', 'receita_origem', function (el, linhas) {
    var total = d3.sum(linhas, (r) => +r.valor);
    barras(el, linhas.slice().sort((a, b) => b.valor - a.valor), {
      rotulo: (r) => r.origem,
      valor: (r) => +r.valor,
      texto: (r) => curto(+r.valor),
      dica: (r) => [r.origem, brl(+r.valor), pct((+r.valor / total) * 100) + ' da receita bruta']
    });
  });

  grafico('g-secretaria', 'despesa_secretaria', function (el, linhas) {
    barras(el, linhas, {
      rotulo: (r) => r.secretaria,
      valor: (r) => +r.empenhado,
      texto: (r) => curto(+r.empenhado),
      dica: (r) => [r.secretaria, 'Empenhado: ' + brl(+r.empenhado), 'Pago: ' + brl(+r.pago) + (+r.empenhado > 0 ? ' (' + pct((+r.pago / +r.empenhado) * 100) + ')' : '')]
    });
  });

  grafico('g-faixa', 'dispensas_faixa', function (el, linhas) {
    var total = d3.sum(linhas, (r) => +r.processos);
    barras(el, linhas, {
      rotulo: (r) => r.faixa,
      valor: (r) => +r.processos,
      texto: (r) => nInt(+r.processos),
      dica: (r) => [r.faixa, nInt(+r.processos) + ' dispensas (' + pct((+r.processos / total) * 100) + ')', 'Somam ' + brl(+r.valor)]
    });
  });

  grafico('g-finalidade', 'dispensas_finalidade', function (el, linhas) {
    barras(el, linhas, {
      rotulo: (r) => r.finalidade,
      valor: (r) => +r.valor,
      texto: (r) => curto(+r.valor),
      dica: (r) => [r.finalidade, brl(+r.valor), nInt(+r.processos) + ' dispensas, média de ' + brl(+r.valor / Math.max(1, +r.processos))]
    });
  });

  /* pontos de atenção: dispensas por valor pela faixa do limite do seu inciso */
  grafico('g-faixa-limite', 'alertas_faixa_limite', function (el, linhas) {
    barras(el, linhas.slice().sort((a, b) => a.ordem - b.ordem), {
      rotulo: (r) => r.faixa,
      valor: (r) => +r.dispensas,
      texto: (r) => nInt(+r.dispensas),
      dica: (r) => [r.faixa + (+r.ordem < 5 ? ' do limite' : ''), nInt(+r.dispensas) + ' dispensas', 'Somam ' + brl(+r.valor)]
    });
  });

  /* barras agrupadas por mês: receita e pago */
  function topoRedondo(x, y, w, h, r) {
    if (h <= 0 || w <= 0) return '';
    r = Math.min(r, w / 2, h);
    return 'M' + x + ',' + (y + h) + 'V' + (y + r) + 'Q' + x + ',' + y + ' ' + (x + r) + ',' + y + 'H' + (x + w - r) +
      'Q' + (x + w) + ',' + y + ' ' + (x + w) + ',' + (y + r) + 'V' + (y + h) + 'Z';
  }
  grafico('g-mensal', 'mensal', function (el, linhas) {
    el.replaceChildren();
    var ind = dash.data('indicadores');
    var exp = ind.status === 'ok' && ind.data.length ? String(ind.data[0].exportado_em || '') : '';
    var mesExp = exp.length >= 10 ? exp.slice(6, 10) + '-' + exp.slice(3, 5) : '';
    var W = el.clientWidth || 600, H = Math.round(Math.max(220, Math.min(300, W * 0.42)));
    var series = [{k: 'receita', nome: 'Receita', cor: dash.colors[0]}, {k: 'pago', nome: 'Pago', cor: dash.colors[1]}];
    var max = d3.max(linhas, (r) => Math.max(+r.receita, +r.pago)) || 1;
    var y = d3.scaleLinear().domain([0, max]).nice().range([H - 26, 8]);
    var svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Receita e valor pago por mês, em reais. O último mês ainda está parcial.');
    var ticks = y.ticks(4);
    var grade = svg.append('g').attr('class', 'lp-grade');
    var gy = svg.append('g').attr('class', 'lp-eixo');
    gy.selectAll('text').data(ticks).join('text').attr('y', (t) => y(t)).attr('dy', '0.32em').text((t) => curto(t));
    var ml = 0;
    gy.selectAll('text').each(function () { ml = Math.max(ml, this.getComputedTextLength()); });
    ml = Math.ceil(ml) + 12;
    gy.selectAll('text').attr('x', ml - 8).attr('text-anchor', 'end');
    grade.selectAll('line').data(ticks).join('line').attr('x1', ml).attr('x2', W).attr('y1', (t) => y(t)).attr('y2', (t) => y(t));
    var x0 = d3.scaleBand().domain(linhas.map((r) => r.mes)).range([ml, W - 2]).paddingInner(0.26).paddingOuter(0.08);
    var x1 = d3.scaleBand().domain(series.map((s) => s.k)).range([0, x0.bandwidth()]).paddingInner(0.1);
    var gx = svg.append('g').attr('class', 'lp-eixo');
    gx.selectAll('text').data(linhas).join('text').attr('x', (r) => x0(r.mes) + x0.bandwidth() / 2).attr('y', H - 6)
      .attr('text-anchor', 'middle').text((r) => r.mes_nome);
    var gb = svg.append('g');
    var destaque = svg.append('rect').attr('class', 'lp-faixa').attr('y', 4).attr('height', H - 30).attr('width', x0.step()).attr('visibility', 'hidden');
    linhas.forEach(function (r) {
      var parcial = r.mes === mesExp;
      series.forEach(function (s) {
        var v = Math.max(0, +r[s.k]);
        gb.append('path').attr('d', topoRedondo(x0(r.mes) + x1(s.k), y(v), x1.bandwidth(), y(0) - y(v), 4))
          .style('fill', s.cor).style('opacity', parcial ? 0.45 : 1);
      });
    });
    var tip = dica(el);
    svg.append('g').selectAll('rect').data(linhas).join('rect')
      .attr('x', (r) => x0(r.mes) - (x0.step() - x0.bandwidth()) / 2).attr('y', 0).attr('width', x0.step()).attr('height', H)
      .style('fill', 'transparent')
      .on('pointerenter pointermove', function (ev, r) {
        destaque.attr('x', x0(r.mes) - (x0.step() - x0.bandwidth()) / 2).attr('visibility', 'visible');
        tip.mostra([r.mes_nome + ' de ' + r.mes.slice(0, 4) + (r.mes === mesExp ? ' (parcial)' : ''), 'Receita: ' + brl(+r.receita), 'Pago: ' + brl(+r.pago)], ev);
      })
      .on('pointerleave', function () { destaque.attr('visibility', 'hidden'); tip.some(); });
  });

  /* tabela genérica: colunas pelo data-field (e data-fmt) de cada <th>; data-bar desenha uma barrinha */
  dash.draw('tabela', function (tb) {
    var tabela = tb.closest('table');
    if (!tabela) return;
    var ths = Array.prototype.slice.call(tabela.querySelectorAll('thead th'));
    var d = dash.data(tabela.getAttribute('data-source')), st = estado(tb, d);
    function msg(texto) {
      var tr = document.createElement('tr'), td = document.createElement('td');
      td.colSpan = ths.length;
      td.className = 'lp-aviso';
      td.textContent = texto;
      tr.appendChild(td);
      tb.replaceChildren(tr);
    }
    if (st === 'error') { msg('Não foi possível carregar estes dados.'); return; }
    if (st !== 'ok') { tb.replaceChildren(); return; }
    var chave = tabela.getAttribute('data-row-key'), maximos = {};
    ths.forEach((th) => { var b = th.getAttribute('data-bar'); if (b) maximos[b] = d3.max(d.data, (r) => +r[b]) || 1; });
    var trs = d.data.map(function (r) {
      var tr = document.createElement('tr');
      tr.setAttribute('data-key', encodeURIComponent(String(r[chave])));
      ths.forEach(function (th) {
        var td = document.createElement('td'), f = th.getAttribute('data-field'), b = th.getAttribute('data-bar'), k = th.getAttribute('data-fmt');
        if (f) {
          td.textContent = fmt(k, r[f]);
          if (k && k !== 'txt' && k !== 'data') td.className = 'lp-num';
        } else if (b) {
          var s = document.createElement('span'), i = document.createElement('i');
          s.className = 'lp-mini';
          i.style.width = Math.max(1, (Math.max(0, +r[b]) / maximos[b]) * 100) + '%';
          i.style.background = dash.colors[0];
          s.appendChild(i);
          td.appendChild(s);
          td.className = 'lp-minicel';
        }
        tr.appendChild(td);
      });
      return tr;
    });
    tb.replaceChildren.apply(tb, trs);
    if (!trs.length) msg('Sem dados para mostrar.');
  });
})();
