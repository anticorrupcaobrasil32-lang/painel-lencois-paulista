/* dash.js: o mínimo para o painel rodar como site estático.
   Carrega os arquivos de dados/ que a página cita (data-source) e chama os desenhos registrados em painel.js:
   cada elemento com data-draw="nome" é desenhado pela função de dash.draw('nome', fn).
   dash.data(nome) devolve {status: 'loading' | 'ok' | 'error', data: linhas}. */
(function () {
  var desenhos = {}, calcs = {}, dados = {};
  /* paleta categórica validada (claro e escuro), na ordem fixa: azul, laranja, ... */
  var CORES = {
    claro: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'],
    escuro: ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
  };
  var modoEscuro = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  var dash = window.dash = {
    colors: modoEscuro && modoEscuro.matches ? CORES.escuro : CORES.claro,
    draw: function (nome, fn) { desenhos[nome] = fn; },
    calc: function (nome, def) { calcs[nome] = def; },
    data: function (nome) {
      var c = calcs[nome];
      if (c) {
        var entradas = c.inputs.map(function (i) { return dash.data(i); });
        if (entradas.some(function (d) { return d.status === 'error'; })) return {status: 'error', data: null};
        if (entradas.some(function (d) { return d.status !== 'ok'; })) return {status: 'loading', data: null};
        try {
          return {status: 'ok', data: c.fn.apply(null, entradas.map(function (d) { return d.data; }))};
        } catch (e) {
          console.error(e);
          return {status: 'error', data: null};
        }
      }
      return dados[nome] || {status: 'loading', data: []};
    }
  };

  function coresDasLegendas() {
    document.querySelectorAll('[data-cor]').forEach(function (i) {
      i.style.background = dash.colors[+i.getAttribute('data-cor')] || dash.colors[0];
    });
  }

  function desenharTudo() {
    document.querySelectorAll('[data-draw]').forEach(function (el) {
      var fn = desenhos[el.getAttribute('data-draw')];
      if (!fn) return;
      try { fn(el); } catch (e) { console.error(e); }
    });
  }

  function fontes() {
    var s = new Set(['indicadores']);
    document.querySelectorAll('[data-source]').forEach(function (el) { s.add(el.getAttribute('data-source')); });
    Object.keys(calcs).forEach(function (k) {
      s.delete(k);
      calcs[k].inputs.forEach(function (i) { s.add(i); });
    });
    return Array.from(s);
  }

  function iniciar() {
    desenharTudo();
    Promise.all(fontes().map(function (f) {
      return fetch('dados/' + encodeURIComponent(f) + '.json', {cache: 'no-cache'})
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(function (j) { dados[f] = {status: 'ok', data: j.rows || [], meta: j.meta || []}; })
        .catch(function (e) { console.error(f, e); dados[f] = {status: 'error', data: []}; });
    })).then(desenharTudo);
    var espera;
    window.addEventListener('resize', function () {
      clearTimeout(espera);
      espera = setTimeout(desenharTudo, 150);
    });
    if (modoEscuro && modoEscuro.addEventListener) {
      modoEscuro.addEventListener('change', function (e) {
        dash.colors = e.matches ? CORES.escuro : CORES.claro;
        coresDasLegendas();
        desenharTudo();
      });
    }
  }

  /* painel.js vem depois deste arquivo: espera a página inteira para registrar os desenhos antes de começar */
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else window.addEventListener('load', iniciar);
})();
