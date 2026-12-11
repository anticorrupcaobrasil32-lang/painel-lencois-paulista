# checar_cpf.py - confere que nenhum arquivo de dados do site traz algo com cara de CPF
# (11 dígitos seguidos ou 000.000.000-00). Sai com erro se achar, e a publicação para.
# Uso: python checar_cpf.py <pasta_dados_site>
import glob, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
PADRAO = re.compile(r"(?<!\d)\d{11}(?!\d)|\d{3}\.\d{3}\.\d{3}-\d{2}")
problemas = 0
arquivos = sorted(glob.glob(os.path.join(sys.argv[1], "*.json")))
if not arquivos:
    sys.exit("Nenhum arquivo de dados encontrado.")
for p in arquivos:
    with open(p, encoding="utf-8") as f:
        rows = json.load(f)["rows"]
    achados = PADRAO.findall(json.dumps(rows, ensure_ascii=False))
    problemas += len(achados)
    print(f"{os.path.basename(p)}: {len(rows)} linhas" + (f"; PARECE CPF: {len(achados)}" if achados else ""))
if problemas:
    sys.exit(f"{problemas} valores parecidos com CPF nos dados do site: publicação cancelada.")
print("Nenhum CPF nos dados do site.")
