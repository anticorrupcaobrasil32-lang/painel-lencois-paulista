# baixar_cnpj.py - consulta na BrasilAPI (dados públicos da Receita Federal) o cadastro de cada fornecedor
# com CNPJ que aparece nos empenhos do ano.
# Uso: python baixar_cnpj.py <pasta_portal> <pasta_saida> [dias_validade=30]
# Cada consulta fica em <cnpj>.json e é refeita quando tem mais de <dias_validade> dias. 3 consultas em paralelo.
import glob, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

PORTAL, SAI = sys.argv[1], sys.argv[2]
VALIDADE = float(sys.argv[3]) if len(sys.argv) > 3 else 30
os.makedirs(SAI, exist_ok=True)
CNPJ = re.compile(r"\((\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\)\s*$")

cnpjs = set()
for p in glob.glob(os.path.join(PORTAL, "DSP_*.json")):
    with open(p, encoding="utf-8-sig") as f:
        for r in json.load(f).get("Valores") or []:
            m = CNPJ.search(r["Credor"].strip())
            if m:
                cnpjs.add(re.sub(r"\D", "", m.group(1)))
cnpjs = sorted(cnpjs)


def consulta(c):
    arq = os.path.join(SAI, c + ".json")
    if os.path.exists(arq) and time.time() - os.path.getmtime(arq) < VALIDADE * 86400:
        return "cache"
    for tent in range(6):
        try:
            req = urllib.request.Request(f"https://brasilapi.com.br/api/cnpj/v1/{c}",
                                         headers={"User-Agent": "painel-dados-abertos/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
            with open(arq, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            return "ok"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                with open(arq, "w") as f:
                    json.dump({"erro": 404}, f)
                return "404"
            time.sleep(20 * (tent + 1) if e.code == 429 else 3 * (tent + 1))
        except Exception:
            time.sleep(3 * (tent + 1))
    return "falhou"


t0 = time.time()
res = {}
with ThreadPoolExecutor(3) as ex:
    for i, r in enumerate(ex.map(consulta, cnpjs), 1):
        res[r] = res.get(r, 0) + 1
        if i % 200 == 0:
            print(f"  {i}/{len(cnpjs)} {res} ({time.time() - t0:.0f}s)", flush=True)
print(f"CNPJ: {len(cnpjs)} fornecedores, {res}, {time.time() - t0:.0f}s", flush=True)
