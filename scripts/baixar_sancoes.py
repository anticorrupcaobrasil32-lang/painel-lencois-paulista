# baixar_sancoes.py - baixa do Portal da Transparência da CGU as listas de sanções CEIS (empresas inidôneas e
# suspensas) e CNEP (empresas punidas pela Lei Anticorrupção) e extrai o CSV de cada uma.
# Uso: python baixar_sancoes.py <pasta_saida>
# Nem todo dia tem arquivo: tenta hoje e volta até 20 dias. Fica só a lista mais recente de cada tipo em <pasta>/x.
import io, os, sys, time, zipfile, urllib.request
from datetime import date, timedelta

SAI = sys.argv[1]
X = os.path.join(SAI, "x")
os.makedirs(X, exist_ok=True)


def baixar(lista):
    for atras in range(0, 21):
        dia = (date.today() - timedelta(days=atras)).strftime("%Y%m%d")
        url = f"https://portaldatransparencia.gov.br/download-de-dados/{lista}/{dia}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "painel-dados-abertos/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                corpo = r.read()
        except Exception:
            continue
        if not corpo.startswith(b"PK"):  # sem arquivo nesse dia: a resposta não é um zip
            continue
        with zipfile.ZipFile(io.BytesIO(corpo)) as z:
            csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
            if not csvs:
                continue
            for antigo in os.listdir(X):  # fica só a lista mais recente
                if antigo.upper().endswith(f"_{lista.upper()}.CSV"):
                    os.remove(os.path.join(X, antigo))
            with open(os.path.join(X, f"{dia}_{lista.upper()}.csv"), "wb") as f:
                f.write(z.read(csvs[0]))
        print(f"{lista.upper()}: lista de {dia[6:]}/{dia[4:6]}/{dia[:4]}", flush=True)
        return
    existentes = [n for n in os.listdir(X) if n.upper().endswith(f"_{lista.upper()}.CSV")]
    if existentes:
        print(f"{lista.upper()}: download falhou, segue com a lista guardada {existentes[0]}", flush=True)
    else:
        sys.exit(f"Não foi possível baixar a lista {lista.upper()}.")


for lista in ("ceis", "cnep"):
    baixar(lista)
    time.sleep(2)
