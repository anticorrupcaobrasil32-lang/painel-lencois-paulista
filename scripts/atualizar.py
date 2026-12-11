# atualizar.py - roda o painel inteiro: baixa as fontes e gera os arquivos de dados do site.
# Uso: python scripts/atualizar.py <pasta_trabalho> <pasta_dados_site> [--sem-download]
#   <pasta_trabalho>  fontes baixadas: portal/, pncp/, cnpj/, sancoes/ (não vão para o site nem para o git)
#   <pasta_dados_site> arquivos {rows, meta} que o site lê (site/dados)
# Ano na variável ANO (padrão 2026).
import os, subprocess, sys, time

TRAB, DADOS = sys.argv[1], sys.argv[2]
SEM_DOWNLOAD = "--sem-download" in sys.argv
AQUI = os.path.dirname(os.path.abspath(__file__))
env = dict(os.environ, SEM_CODIGO="1", PYTHONIOENCODING="utf-8")


def rodar(script, *args):
    print(f"\n== {script} {' '.join(args)}", flush=True)
    t0 = time.time()
    subprocess.run([sys.executable, "-I", os.path.join(AQUI, script), *args], check=True, env=env)
    print(f"== {script}: {time.time() - t0:.0f}s", flush=True)


p = lambda *x: os.path.join(TRAB, *x)
if not SEM_DOWNLOAD:
    rodar("baixar_portal.py", p("portal"))
    rodar("baixar_sancoes.py", p("sancoes"))
    rodar("baixar_cnpj.py", p("portal"), p("cnpj"))
    rodar("baixar_pncp.py", p("pncp"))
os.makedirs(DADOS, exist_ok=True)
rodar("gerar_painel.py", p("portal"), DADOS)
rodar("gerar_alertas.py", TRAB, DADOS)
