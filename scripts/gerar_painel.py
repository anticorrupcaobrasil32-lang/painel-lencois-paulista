# gerar_painel.py - agrega os dados abertos do ano do Portal da Transparencia
# de Lencois Paulista (API aJSONVision.aspx, modulos LIC, REC, DSP e CTR) nos
# arquivos que o painel le. Uso: python gerar_painel.py <pasta_entrada> <pasta_saida>
# Ano na variavel ANO (padrao 2026). Com SEM_CODIGO=1, o meta de cada arquivo aponta para o script em vez de copiá-lo.
# Entrada: LIC_0.json, REC_0.json, CTR_0.json e DSP_1.json ... DSP_12.json.
# Saida: um JSON {rows, meta} por conjunto de dados.
import json, re, sys, os, glob
from collections import defaultdict

ENT, SAI = sys.argv[1], sys.argv[2]
ANO = os.environ.get("ANO", "2026")
os.makedirs(SAI, exist_ok=True)
CODIGO = open(os.path.abspath(__file__), encoding="utf-8").read()
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
API = ("https://transparencia.lencoispaulista.sp.gov.br/aJSONVision.aspx?iPBOYCyq4AianoL5ACSWiVHOVzg,2,122,1357,0,"
       "mun=Lençóis Paulista - Prefeitura&exe=" + ANO + "&mod={mod}&mes={mes}&tip=JSON")
CNPJ = re.compile(r"^(.*?)\s*\((\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\)\s*$")
CPF = re.compile(r"\(\d{3}\.\d{3}\.\d{3}-\d{2}\)\s*$")


def ler(nome):
    d = json.load(open(os.path.join(ENT, nome), encoding="utf-8-sig"))
    assert d.get("Status") == "OK", nome
    return d


def num(x):
    try:
        return float(x or 0)
    except ValueError:
        return 0.0


def r2(x):
    return round(x, 2)


def mes_de(data):  # "dd/mm/aaaa" -> 1..12 (ou None)
    return int(data[3:5]) if data and len(data) >= 10 and data[6:10] == ANO else None


def salvar(nome, rows, entrada, notas=()):
    if os.environ.get("SEM_CODIGO") == "1":
        meta = [{"label": "Script", "value": "scripts/gerar_painel.py"}]
    else:
        meta = [{"label": "gerar_painel.py", "value": CODIGO, "type": "code", "lang": "python"}]
    meta.append({"label": "Entrada", "value": entrada})
    meta += [{"label": "Observação", "value": n} for n in notas]
    with open(os.path.join(SAI, nome + ".json"), "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "meta": meta}, f, ensure_ascii=False)
    print(f"{nome}: {len(rows)} linhas")


# ---------------------------------------------------------------- leitura
lic = ler("LIC_0.json")
rec = ler("REC_0.json")
ctr = ler("CTR_0.json")
dsp_arqs = sorted(glob.glob(os.path.join(ENT, "DSP_*.json")), key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[0]))
# Na DSP cada linha e um evento (liquidacao/pagamento) de um empenho: o "Valor Empenhado"
# se repete em todas as linhas do mesmo empenho e o "Valor Pago" e o pagamento daquela linha.
# Por isso o empenho vira um registro so: empenhado contado uma vez, pagamentos somados.
# Quando uma liquidacao e estornada e refeita, a linha do pagamento se repete: cada pagamento
# conta uma vez por empenho (mesma data, valor e nota fiscal). Com essa regra o pago bate com
# a pagina inicial do portal em 06/12/2026 com diferenca de R$ 1.667,50.
# O "Valor Liquidado" tambem se repete em alguns empenhos, entao fica fora do painel.
empenhos = {}
n_linhas_dsp = 0
for p in dsp_arqs:
    for r in ler(os.path.basename(p))["Valores"]:
        n_linhas_dsp += 1
        k = (r["Nro Empenho"], r["Data Empenho"])
        e = empenhos.setdefault(k, {"r": r, "empenhado": num(r["Valor Empenhado"]), "pagos": {}})
        if num(r["Valor Pago"]) and r["Data Pagamento"]:
            e["pagos"][(r["Data Pagamento"], r["Valor Pago"], r["Nrp Docto Fiscal"])] = num(r["Valor Pago"])
for e in empenhos.values():
    e["pagos"] = [(chave[0], v) for chave, v in e["pagos"].items()]
# "NNNNN-01" é o empenho original; "NNNNN-02", "-03"... são anulações (estornos, valor negativo) do mesmo empenho.
dsp = list(empenhos.values())
n_emp = len({k[0].partition("-")[0] for k in empenhos})
exportado = lic["DataExportacao"]
ENT_LIC = API.format(mod="LIC", mes=0) + f" (exportado em {exportado})"
ENT_REC = API.format(mod="REC", mes=0) + f" (exportado em {rec['DataExportacao']})"
ENT_CTR = API.format(mod="CTR", mes=0) + f" (exportado em {ctr['DataExportacao']})"
ENT_DSP = API.format(mod="DSP", mes="1 a 12") + f" ({len(dsp_arqs)} arquivos mensais, {n_linhas_dsp} linhas, {n_emp} empenhos e {len(dsp) - n_emp} anulações)"

# ---------------------------------------------------------------- receita
rec_mes = [sum(num(r[m]) for r in rec["Valores"]) for m in MESES]
ultimo_mes_rec = max(i for i, v in enumerate(rec_mes) if abs(v) > 0)
ORIGEM = [("1.1", "Impostos, taxas e contribuições de melhoria"), ("1.2", "Contribuições"), ("1.3", "Receita patrimonial"),
          ("1.6", "Receita de serviços"), ("1.7", "Transferências correntes"), ("1.9", "Outras receitas correntes"),
          ("2.", "Receitas de capital"), ("7.", "Receitas intraorçamentárias"), ("9.", "Deduções (Fundeb e outras)")]
orig = defaultdict(float)
for r in rec["Valores"]:
    cod = r["Código Receita"]
    nome = next((n for p, n in ORIGEM if cod.startswith(p)), "Outras")
    orig[nome] += num(r["Total"])
receita_liquida = sum(orig.values())
deducoes = orig.get("Deduções (Fundeb e outras)", 0.0)
salvar("receita_origem",
       [{"origem": n, "valor": r2(orig[n])} for _, n in ORIGEM if n in orig and n != "Deduções (Fundeb e outras)"],
       ENT_REC, ["Valores brutos por origem (código da receita). As deduções para o Fundeb e outras ficam fora do gráfico e entram na receita líquida."])

# ---------------------------------------------------------------- despesa (empenhos)
emp_mes, pag_mes = [0.0] * 12, [0.0] * 12
func, secr = defaultdict(lambda: [0.0, 0.0]), defaultdict(lambda: [0.0, 0.0])
mod_dsp = defaultdict(float)
forn = defaultdict(lambda: {"empenhado": 0.0, "pago": 0.0, "liquido": defaultdict(float), "mods": defaultdict(float)})
pf_total, pf_cred = 0.0, set()
for emp in dsp:
    r, e, p = emp["r"], emp["empenhado"], sum(v for _, v in emp["pagos"])
    if (m := mes_de(r["Data Empenho"])): emp_mes[m - 1] += e
    for data, v in emp["pagos"]:
        if (m := mes_de(data)): pag_mes[m - 1] += v
    func[r["Função"].strip() or "Não informada"][0] += e
    func[r["Função"].strip() or "Não informada"][1] += p
    secr[r["Unidade Orçamentária"].strip() or "Não informada"][0] += e
    secr[r["Unidade Orçamentária"].strip() or "Não informada"][1] += p
    mod = r["Modalidade de Licitação"].strip() or "Não informada"
    mod_dsp[mod] += e
    if mod == "Outros":  # adiantamentos, folha, repasses: fora do ranking de fornecedores de compras
        continue
    cred = r["Credor"].strip()
    if (mm := CNPJ.match(cred)):
        f = forn[(mm.group(1).strip(), mm.group(2))]
        f["empenhado"] += e; f["pago"] += p; f["mods"][mod] += e
        f["liquido"][r["Nro Empenho"].partition("-")[0]] += e  # empenho original + suas anulações
    elif CPF.search(cred):
        pf_total += e; pf_cred.add(cred)

salvar("mensal", [{"mes": f"{ANO}-{i + 1:02d}", "mes_nome": MESES[i], "receita": r2(rec_mes[i]), "empenhado": r2(emp_mes[i]),
                   "pago": r2(pag_mes[i])} for i in range(12)],
       ENT_REC + " | " + ENT_DSP,
       ["Receita: soma das colunas mensais de todas as receitas, já descontadas as deduções.",
        "Empenhado pelo mês da data do empenho, contado uma vez por empenho (anulações entram negativas); pago pelo mês da data de cada pagamento, sem repetir o mesmo pagamento (data, valor e nota fiscal) dentro do empenho."])

tot_emp, tot_pag = sum(emp_mes), sum(pag_mes)
top_secr = sorted(secr.items(), key=lambda x: -x[1][0])
linhas = [{"secretaria": k, "empenhado": r2(v[0]), "pago": r2(v[1])} for k, v in top_secr[:12]]
if len(top_secr) > 12:
    linhas.append({"secretaria": f"Demais ({len(top_secr) - 12} unidades)", "empenhado": r2(sum(v[0] for _, v in top_secr[12:])),
                   "pago": r2(sum(v[1] for _, v in top_secr[12:]))})
salvar("despesa_secretaria", linhas, ENT_DSP, ["Unidade orçamentária do empenho. As 12 maiores aparecem; as outras somadas em Demais."])

# ---------------------------------------------------------------- compras (LIC)
proc = {}
for r in lic["Valores"]:
    k = (r["Modalidade"].strip(), r["Número"].replace(" ", ""))
    p = proc.setdefault(k, {"fin": r["Finalidade"].strip(), "sit": r["Situação"].strip(), "data": r["Data"], "itens": 0, "valor": 0.0})
    p["itens"] += 1; p["valor"] += num(r["Valor Total"])
mods = defaultdict(lambda: {"processos": 0, "itens": 0, "valor_lic": 0.0})
for (mod, _), p in proc.items():
    if p["sit"] == "cancelada":
        continue
    mods[mod]["processos"] += 1; mods[mod]["itens"] += p["itens"]; mods[mod]["valor_lic"] += p["valor"]
nomes = set(mods) | {m for m in mod_dsp if m not in ("Outros", "Não informada")}
salvar("compras_modalidade",
       sorted([{"modalidade": m, "processos": mods[m]["processos"], "itens": mods[m]["itens"], "valor_lic": r2(mods[m]["valor_lic"]),
                "empenhado": r2(mod_dsp.get(m, 0.0))} for m in nomes], key=lambda x: -x["empenhado"]),
       ENT_LIC + " | " + ENT_DSP,
       ["processos, itens e valor_lic vêm da base de licitações (LIC), sem processos cancelados. No pregão, valor_lic é o valor registrado em ata, não o comprado.",
        "empenhado vem dos empenhos (DSP) com essa modalidade de licitação."])

disp = {k: p for k, p in proc.items() if k[0] == "Dispensa de Licitacao" and p["sit"] != "cancelada"}
fin = defaultdict(lambda: [0, 0.0])
for p in disp.values():
    fin[p["fin"]][0] += 1; fin[p["fin"]][1] += p["valor"]
salvar("dispensas_finalidade", [{"finalidade": k, "processos": n, "valor": r2(v)}
                                for k, (n, v) in sorted(fin.items(), key=lambda x: -x[1][1])[:12]],
       ENT_LIC, ["As 12 finalidades de maior valor entre as dispensas não canceladas."])
FAIXAS = [("Até R$ 1 mil", 0, 1000), ("R$ 1 mil a 5 mil", 1000, 5000), ("R$ 5 mil a 10 mil", 5000, 10000),
          ("R$ 10 mil a 50 mil", 10000, 50000), ("Acima de R$ 50 mil", 50000, float("inf"))]
salvar("dispensas_faixa", [{"faixa": n, "processos": sum(1 for p in disp.values() if lo < p["valor"] <= hi or (lo == 0 and p["valor"] <= hi)),
                            "valor": r2(sum(p["valor"] for p in disp.values() if lo < p["valor"] <= hi or (lo == 0 and p["valor"] <= hi)))}
                           for n, lo, hi in FAIXAS], ENT_LIC, ["Valor de cada dispensa = soma dos seus itens."])
lote = defaultdict(lambda: [0, 0.0])
for p in disp.values():
    lote[(p["data"], p["fin"])][0] += 1; lote[(p["data"], p["fin"])][1] += p["valor"]
salvar("dispensas_lotes", [{"chave": f"{d}|{f}", "data": d, "finalidade": f, "processos": n, "valor": r2(v)}
                           for (d, f), (n, v) in sorted(lote.items(), key=lambda x: (-x[1][0], -x[1][1]))[:15]],
       ENT_LIC, ["Dias em que mais dispensas da mesma finalidade foram abertas. Não é prova de fracionamento: é onde olhar primeiro."])

# ---------------------------------------------------------------- fornecedores (DSP, só pessoa jurídica)
top_f = sorted(forn.items(), key=lambda x: -x[1]["empenhado"])
salvar("fornecedores", [{"cnpj": c, "fornecedor": n, "empenhado": r2(f["empenhado"]), "pago": r2(f["pago"]),
                         "empenhos": sum(1 for v in f["liquido"].values() if v > 0.005),
                         "modalidade_principal": max(f["mods"].items(), key=lambda x: x[1])[0]} for (n, c), f in top_f[:15]],
       ENT_DSP, ["Credores com CNPJ em empenhos de compras (modalidade diferente de Outros). Pessoas físicas não são listadas.",
                  "empenhos: quantos empenhos o fornecedor tem, sem contar os anulados por inteiro."])

# ---------------------------------------------------------------- contratos (CTR)
tipos = defaultdict(lambda: [0, 0.0, 0.0])
for r in ctr["Valores"]:
    t = tipos[r["Tipo"].strip()]
    t[0] += 1; t[1] += num(r["Valor Contratado"]); t[2] += num(r["Valor Pago"])
salvar("contratos_tipo", [{"tipo": k, "contratos": v[0], "contratado": r2(v[1]), "pago": r2(v[2])}
                          for k, v in sorted(tipos.items(), key=lambda x: -x[1][1])], ENT_CTR)

# ---------------------------------------------------------------- indicadores
n_proc = sum(m["processos"] for m in mods.values())
n_disp = mods["Dispensa de Licitacao"]["processos"]
kpis = [
    ("receita_liquida", receita_liquida, "Receita líquida arrecadada (todas as receitas menos deduções)"),
    ("deducoes", deducoes, "Deduções da receita (Fundeb e outras), valor negativo"),
    ("receita_ate_mes", ultimo_mes_rec + 1, "Último mês com receita lançada (1 a 12)"),
    ("despesa_empenhada", tot_emp, f"Soma do valor empenhado em {ANO} (anulações descontadas)"),
    ("despesa_paga", tot_pag, "Soma do valor pago"),
    ("pct_pago", tot_pag / tot_emp * 100 if tot_emp else 0, "Pago sobre empenhado, em %"),
    ("processos_compra", n_proc, "Processos de compra não cancelados na base de licitações"),
    ("processos_dispensa", n_disp, "Dispensas de licitação não canceladas"),
    ("pct_dispensa", n_disp / n_proc * 100 if n_proc else 0, "Dispensas sobre o total de processos, em %"),
    ("valor_dispensas", mods["Dispensa de Licitacao"]["valor_lic"], "Valor somado das dispensas"),
    ("dispensas_ate_1mil", sum(1 for p in disp.values() if p["valor"] <= 1000), "Dispensas de até R$ 1 mil"),
    ("contratos_qtd", len(ctr["Valores"]), f"Contratos de {ANO} na base de contratos"),
    ("contratos_valor", sum(num(r["Valor Contratado"]) for r in ctr["Valores"]), "Valor contratado somado"),
    ("pf_credores", len(pf_cred), "Pessoas físicas credoras em empenhos de compras (não listadas)"),
    ("pf_empenhado", pf_total, "Valor empenhado para pessoas físicas em compras"),
]
salvar("indicadores", [{"indicador": k, "valor": r2(v), "descricao": d, "exportado_em": exportado} for k, v, d in kpis],
       " | ".join([ENT_LIC, ENT_REC, ENT_DSP, ENT_CTR]), [f"Dados exportados pelo portal em {exportado}."])
