# baixar_pncp.py - baixa do PNCP (API pública de consulta) as dispensas publicadas pelo Município de
# Lençóis Paulista (CNPJ 46200846000176). O amparo legal de cada uma diz o inciso do art. 75 da Lei 14.133.
# Uso: python baixar_pncp.py <pasta_saida> [threads=2] [dias_refazer=45]      (ano na variável ANO, padrão 2026)
# A API é lenta (~30 s por página) e dá 504 com janela grande: baixa por quinzena, 50 por página.
# Com 6 downloads em paralelo ela devolve 429 (limite de acessos); 2 em paralelo funciona.
# Cada página fica em cache na pasta. As quinzenas que terminam nos últimos <dias_refazer> dias são baixadas de
# novo, porque o PNCP publica em lotes e com atraso. Saída: todas_m8.json (uma linha por numeroControlePNCP).
import json, os, sys, time, glob, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

SAI = sys.argv[1]
THREADS = int(sys.argv[2]) if len(sys.argv) > 2 else 2
DIAS_REFAZER = int(sys.argv[3]) if len(sys.argv) > 3 else 45
ANO = int(os.environ.get("ANO", "2026"))
MOD = 8  # dispensa
os.makedirs(SAI, exist_ok=True)
URL = ("https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao?dataInicial={a}&dataFinal={b}"
       "&codigoModalidadeContratacao={m}&cnpj=46200846000176&pagina={p}&tamanhoPagina=50")
hoje = date.today()
INI = date(ANO, 1, 1)
FIM = min(hoje, date(ANO + 1, 3, 31))  # dispensas do fim do ano ainda saem no começo do ano seguinte
corte = (hoje - timedelta(days=DIAS_REFAZER)).strftime("%Y%m%d")


def janelas():
    d0 = INI
    while d0 <= FIM:
        fim = min(d0 + timedelta(days=14), FIM)
        yield d0.strftime("%Y%m%d"), fim.strftime("%Y%m%d")
        d0 = fim + timedelta(days=1)


# apaga do cache as quinzenas recentes, para baixar de novo
for arq in glob.glob(os.path.join(SAI, f"m{MOD}_*_p*.json")):
    if os.path.basename(arq).split("_")[2] >= corte:
        os.remove(arq)


def pagina(a, b, p):
    arq = os.path.join(SAI, f"m{MOD}_{a}_{b}_p{p:03d}.json")
    if os.path.exists(arq):
        with open(arq, encoding="utf-8") as f:
            return json.load(f)
    url = URL.format(a=a, b=b, m=MOD, p=p)
    erro = ""
    for tent in range(6):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "painel-dados-abertos/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                corpo = r.read()
            d = json.loads(corpo) if corpo.strip() else {"data": [], "totalPaginas": 0, "totalRegistros": 0}
            with open(arq, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            return d
        except urllib.error.HTTPError as e:
            if e.code == 204:
                d = {"data": [], "totalPaginas": 0, "totalRegistros": 0}
                with open(arq, "w", encoding="utf-8") as f:
                    json.dump(d, f)
                return d
            erro = f"HTTP {e.code}"
            if e.code == 429:  # limite de acessos: espera bem mais
                time.sleep(30 * (tent + 1))
                continue
        except Exception as e:  # tempo esgotado, conexão
            erro = repr(e)[:80]
        time.sleep(5 * (tent + 1))
    print(f"FALHOU {a}-{b} p{p}: {erro}", flush=True)
    return None


t0 = time.time()
js = list(janelas())
with ThreadPoolExecutor(THREADS) as ex:
    primeiras = list(ex.map(lambda w: (w, pagina(w[0], w[1], 1)), js))
resto = [(w[0], w[1], p) for w, d in primeiras if d for p in range(2, (d.get("totalPaginas") or 0) + 1)]
esperado = sum((d or {}).get("totalRegistros", 0) for _, d in primeiras)
falhas = sum(1 for _, d in primeiras if d is None)
print(f"{len(js)} quinzenas, {esperado} registros, {len(resto)} páginas a mais ({time.time() - t0:.0f}s)", flush=True)
with ThreadPoolExecutor(THREADS) as ex:
    for i, d in enumerate(ex.map(lambda t: pagina(*t), resto), 1):
        falhas += d is None
        if i % 50 == 0:
            print(f"  {i}/{len(resto)} páginas ({time.time() - t0:.0f}s)", flush=True)
regs = []
for nome in sorted(os.listdir(SAI)):
    if nome.startswith(f"m{MOD}_"):
        with open(os.path.join(SAI, nome), encoding="utf-8") as f:
            regs += json.load(f).get("data", [])
uniq = {r["numeroControlePNCP"]: r for r in regs}
with open(os.path.join(SAI, f"todas_m{MOD}.json"), "w", encoding="utf-8") as f:
    json.dump(list(uniq.values()), f, ensure_ascii=False)
print(f"PNCP: {len(uniq)} dispensas únicas (esperado {esperado}), {falhas} páginas com falha, {time.time() - t0:.0f}s", flush=True)
