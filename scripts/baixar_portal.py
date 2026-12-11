# baixar_portal.py - baixa da API de dados abertos do Portal da Transparência de Lençóis Paulista
# as bases do ano: licitações (LIC), receitas (REC), contratos (CTR) e empenhos (DSP, mês a mês).
# Uso: python baixar_portal.py <pasta_saida>        (ano na variável ANO, padrão 2026)
# A API não tem CORS: por isso uma página web não consegue chamá-la direto, e o painel lê arquivos já agregados.
import json, os, sys, time, urllib.parse, urllib.request

SAI = sys.argv[1]
ANO = os.environ.get("ANO", "2026")
os.makedirs(SAI, exist_ok=True)
BASE = ("https://transparencia.lencoispaulista.sp.gov.br/aJSONVision.aspx?iPBOYCyq4AianoL5ACSWiVHOVzg,2,122,1357,0,"
        "mun=" + urllib.parse.quote("Lençóis Paulista - Prefeitura"))


def baixar(mod, mes):
    url = f"{BASE}&exe={ANO}&mod={mod}&mes={mes}&tip=JSON"
    arq = os.path.join(SAI, f"{mod}_{mes}.json")
    for tent in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "painel-dados-abertos/1.0"})
            with urllib.request.urlopen(req, timeout=300) as r:
                corpo = r.read()
            d = json.loads(corpo.decode("utf-8-sig"))
            if d.get("Status") != "OK":
                raise ValueError(f"Status {d.get('Status')!r}")
            with open(arq, "wb") as f:
                f.write(corpo)
            print(f"{mod} mês {mes}: {len(d.get('Valores') or [])} linhas", flush=True)
            return
        except Exception as e:  # rede, tempo esgotado, resposta inválida
            print(f"{mod} mês {mes}: tentativa {tent + 1} falhou ({repr(e)[:90]})", flush=True)
            time.sleep(15 * (tent + 1))
    sys.exit(f"Não foi possível baixar {mod} mês {mes} do portal.")


t0 = time.time()
for mod in ("LIC", "REC", "CTR"):
    baixar(mod, 0)
for mes in range(1, 13):  # a DSP do ano inteiro num pedido só é pesada demais: mês a mês
    baixar("DSP", mes)
print(f"Portal: fim em {time.time() - t0:.0f}s", flush=True)
