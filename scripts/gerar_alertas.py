# gerar_alertas.py - "Pontos de atenção" das compras do ano da Prefeitura de Lençóis Paulista.
# São sinais para olhar com mais cuidado, não prova de irregularidade. Cada critério está descrito abaixo.
# Uso: python gerar_alertas.py <pasta_trabalho> <pasta_saida>     (ano na variável ANO, padrão 2026)
#   <pasta_trabalho>/portal         DSP_1..12.json (empenhos) do portal de dados abertos
#   <pasta_trabalho>/pncp           todas_m8.json: dispensas publicadas no PNCP (amparo legal = inciso)
#   <pasta_trabalho>/cnpj           <cnpj>.json: cadastro na Receita (BrasilAPI)
#   <pasta_trabalho>/sancoes/x      <data>_CEIS.csv e <data>_CNEP.csv (Portal da Transparência da CGU)
import json, re, sys, os, glob, csv, unicodedata
from collections import defaultdict
from datetime import date

ENT, SAI = sys.argv[1], sys.argv[2]
os.makedirs(SAI, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
CODIGO = open(os.path.abspath(__file__), encoding="utf-8").read()
ANO = os.environ.get("ANO", "2026")

# Limites para dispensa por valor (Lei 14.133, art. 75), atualizados todo ano por decreto.
# 2026: Decreto 12.807/2025, vigente desde 01/01/2026. Para outro ano, acrescente os valores do decreto vigente.
LIMITES = {"2026": {"I": 130984.20,    # obras, serviços de engenharia e manutenção de veículos automotores
                    "II": 65492.11}}   # demais serviços e compras
# Teto de receita bruta anual do MEI (LC 123, art. 18-A) e o teto com a tolerância de 20%.
TETOS_MEI = {"2026": (81000.00, 97200.00)}
if ANO not in LIMITES or ANO not in TETOS_MEI:
    sys.exit(f"Faltam os limites de dispensa e o teto do MEI de {ANO} em gerar_alertas.py.")
LIMITE = LIMITES[ANO]
MEI_TETO, MEI_TOLERANCIA = TETOS_MEI[ANO]
EMPRESA_NOVA_DIAS, EMPRESA_NOVA_MIN = 180, 50000.00
# Naturezas fora da análise de fracionamento: energia elétrica é comprada da distribuidora local (mercado cativo),
# sem concorrência possível, então somar essas contas contra o limite de dispensa não indica fracionamento.
NATUREZAS_FORA = {"Servicos de Energia Eletrica"}

CNPJ_RE = re.compile(r"^(.*?)\s*\((\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\)\s*$")


def num(x):
    try:
        return float(x or 0)
    except ValueError:
        return 0.0


def iso(d):  # dd/mm/aaaa -> aaaa-mm-dd
    return f"{d[6:10]}-{d[3:5]}-{d[:2]}" if d and len(d) >= 10 else ""


def br(d):  # aaaa-mm-dd -> dd/mm/aaaa
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""


def fmt_cnpj(c):
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def sem_acento(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()


def moeda(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------- empenhos, com as anulações descontadas
# Na DSP cada movimento do empenho tem número próprio: "NNNNN-01" é o empenho original e "NNNNN-02", "-03"...
# são anulações (estorno total ou parcial, valor negativo), com o mesmo credor, processo, unidade e natureza.
# Dentro de um movimento, o "Valor Empenhado" se repete em todas as linhas (uma por liquidação/pagamento):
# conta uma vez por (número, data), como no gerar_painel.py. Aqui os movimentos se juntam no empenho original,
# e o empenhado é o líquido. Empenho anulado por inteiro fica com zero e não entra nos pontos de atenção.
movimentos = {}
for p in glob.glob(os.path.join(ENT, "portal", "DSP_*.json")):
    d = json.load(open(p, encoding="utf-8-sig"))
    assert d.get("Status") == "OK", p
    for r in d["Valores"]:
        m = movimentos.setdefault((r["Nro Empenho"], r["Data Empenho"]), {"r": r, "valor": num(r["Valor Empenhado"]), "linhas": []})
        m["linhas"].append(r)
exportado = max(iso(k[1]) for k in movimentos)
empenhos = {}
for (nro, _), m in movimentos.items():
    base, _, seq = nro.partition("-")
    e = empenhos.setdefault(base, {"r": m["r"], "empenhado": 0.0, "pagos": {}, "linhas": []})
    if seq == "01":
        e["r"] = m["r"]  # dados do empenho original
    e["empenhado"] += m["valor"]
    e["linhas"] += m["linhas"]
    for r in m["linhas"]:
        if num(r["Valor Pago"]) and r["Data Pagamento"]:
            e["pagos"][(r["Data Pagamento"], r["Valor Pago"], r["Nrp Docto Fiscal"])] = num(r["Valor Pago"])
for e in empenhos.values():
    e["empenhado"] = round(e["empenhado"], 2)
    r = e["r"]
    m = CNPJ_RE.match(r["Credor"].strip())
    e["cnpj"] = re.sub(r"\D", "", m.group(2)) if m else None
    e["nome"] = m.group(1).strip() if m else None
    e["data"] = iso(r["Data Empenho"])
    e["processo"] = r["Nro Processo"].strip()
    e["natureza"] = r["Natureza"].strip()
dsp = list(empenhos.values())
ativos = [e for e in dsp if e["empenhado"] > 0]  # empenhos que não foram anulados por inteiro
anulados = len(dsp) - len(ativos)
print(f"empenhos: {len(dsp)} ({len(movimentos)} movimentos); anulados por inteiro: {anulados}")

# ---------------------------------------------------------------- cadastro CNPJ (BrasilAPI / Receita Federal)
cad = {}
for p in glob.glob(os.path.join(ENT, "cnpj", "*.json")):
    d = json.load(open(p, encoding="utf-8"))
    if d.get("cnpj"):
        cad[d["cnpj"]] = d


def individual(c):  # empresário individual (inclui MEI): o nome da empresa é o nome da pessoa
    d = cad.get(c) or {}
    return bool(d.get("opcao_pelo_mei")) or "Individual" in (d.get("natureza_juridica") or "")


def nome_publico(c, nome):
    if individual(c) or re.search(r"\d{11}\s*$", nome or ""):  # nome com CPF no fim (padrão do MEI)
        ativ = ((cad.get(c) or {}).get("cnae_fiscal_descricao") or "").split(",")[0]
        return "Empresário individual" + (f" ({ativ[:45]})" if ativ else "")
    return nome


def cnpj_publico(c, nome=""):
    # empresário individual: CNPJ só parcial, porque ele leva direto ao nome da pessoa
    if individual(c) or re.search(r"\d{11}\s*$", nome or ""):
        return f"{c[:2]}.***.***/****-{c[12:]}"
    return fmt_cnpj(c)


def processos_txt(es, n=3):
    ps = sorted({e["processo"] for e in es})
    return ", ".join(ps[:n]) + ("..." if len(ps) > n else "")


def natureza_principal(es):
    t = defaultdict(float)
    for e in es:
        t[e["natureza"]] += e["empenhado"]
    return max(t, key=t.get) if t else ""


def chave_unica(base, usadas):
    k, i = base, 2
    while k in usadas:
        k, i = f"{base}#{i}", i + 1
    usadas.add(k)
    return k


nome_de = {}
for e in dsp:
    if e["cnpj"]:
        nome_de.setdefault(e["cnpj"], e["nome"])

# ---------------------------------------------------------------- PNCP: inciso de cada dispensa de 2026
pncp = {}
for r in json.load(open(os.path.join(ENT, "pncp", "todas_m8.json"), encoding="utf-8")):
    if str(r.get("anoCompra")) != ANO:
        continue
    m = re.search(r"Art\. 75, (I|II)$", (r.get("amparoLegal") or {}).get("nome") or "")
    pncp[r["processo"]] = {"inciso": m.group(1) if m else None, "amparo": r["amparoLegal"]["nome"], "r": r}


def inciso_de(e):
    p = e["processo"]
    if not (p.startswith("S") and p.endswith("/" + ANO)):
        return None, False
    x = pncp.get(p.split("/")[0])
    return (x["inciso"] if x else None), bool(x)


disp_2026 = {e["processo"] for e in ativos if e["processo"].startswith("S") and e["processo"].endswith("/" + ANO)}
disp_pncp = {p for p in disp_2026 if p.split("/")[0] in pncp}
cobertura = len(disp_pncp) / len(disp_2026)
print(f"dispensas {ANO} nos empenhos: {len(disp_2026)}; achadas no PNCP: {len(disp_pncp)} ({cobertura:.1%})")

casos = []      # tabela única de casos por fornecedor/processo
resumo = []
chaves_casos = set()


def caso(sinal, ordem, cnpj, detalhe, valor, ref, nome=None):
    nm = nome or nome_de.get(cnpj, "")
    doc = cnpj_publico(cnpj, nm) if cnpj else ""
    casos.append({"chave": chave_unica(f"{ordem}|{doc}|{ref}", chaves_casos), "sinal": sinal, "ordem": ordem,
                  "fornecedor": nome_publico(cnpj, nm) if cnpj else (nome or ""),
                  "cnpj": doc, "detalhe": detalhe, "valor": round(valor, 2)})


# ---------------------------------------------------------------- A. soma anual das dispensas por valor (art. 75, § 1º)
# A lei manda somar, no exercício, o que a unidade gestora gastou com objetos de mesma natureza (mesmo ramo de
# atividade). Aqui o ramo é aproximado pela natureza da despesa do empenho (subelemento). Só entram empenhos
# de dispensas de 2026 cujo amparo no PNCP é o art. 75, I ou II (dispensa por valor).
nat = defaultdict(lambda: {"v": 0.0, "proc": set(), "forn": defaultdict(float)})
forn_nat = defaultdict(lambda: {"v": 0.0, "proc": set()})
for e in ativos:
    inc, _ = inciso_de(e)
    if not inc or e["natureza"] in NATUREZAS_FORA:
        continue
    g = nat[(inc, e["natureza"])]
    g["v"] += e["empenhado"]
    g["proc"].add(e["processo"])
    g["forn"][e["cnpj"] or "PF"] += e["empenhado"]
    if e["cnpj"]:
        h = forn_nat[(e["cnpj"], inc, e["natureza"])]
        h["v"] += e["empenhado"]
        h["proc"].add(e["processo"])

linhas_nat = []
for (inc, nt), g in nat.items():
    if g["v"] <= LIMITE[inc]:
        continue
    top_c, top_v = max(g["forn"].items(), key=lambda x: x[1])
    linhas_nat.append({"chave": f"{inc}|{nt}", "natureza": nt, "inciso": f"Art. 75, {inc}", "limite": LIMITE[inc],
                       "empenhado": round(g["v"], 2), "vezes": round(g["v"] / LIMITE[inc], 1),
                       "processos": len(g["proc"]), "fornecedores": len(g["forn"]),
                       "maior_fornecedor": "Pessoas físicas" if top_c == "PF" else nome_publico(top_c, nome_de.get(top_c, "")),
                       "maior_pct": round(100 * top_v / g["v"], 1)})
linhas_nat.sort(key=lambda x: -(x["empenhado"] - x["limite"]))
print(f"A1 naturezas acima do limite: {len(linhas_nat)}, R$ {sum(x['empenhado'] for x in linhas_nat):,.2f}")
for x in linhas_nat[:12]:
    print(f"   {x['vezes']:6.1f}x {x['inciso']:12s} R$ {x['empenhado']:>13,.2f} {x['processos']:5d} proc {x['fornecedores']:4d} forn  {x['natureza'][:45]} | {x['maior_fornecedor'][:30]} {x['maior_pct']}%")

linhas_fn = []
chaves_fn = set()
for (c, inc, nt), h in forn_nat.items():
    if h["v"] > LIMITE[inc]:
        doc = cnpj_publico(c, nome_de.get(c, ""))
        linhas_fn.append({"chave": chave_unica(f"{doc}|{inc}|{nt}", chaves_fn), "fornecedor": nome_publico(c, nome_de.get(c, "")), "cnpj": doc,
                          "natureza": nt, "inciso": f"Art. 75, {inc}", "dispensas": len(h["proc"]),
                          "empenhado": round(h["v"], 2), "vezes": round(h["v"] / LIMITE[inc], 1)})
linhas_fn.sort(key=lambda x: -(x["empenhado"] - LIMITE[x["inciso"].split(", ")[1]]))
print(f"A2 fornecedor+natureza acima do limite: {len(linhas_fn)}, R$ {sum(x['empenhado'] for x in linhas_fn):,.2f}")
for x in linhas_fn[:12]:
    print(f"   {x['vezes']:5.1f}x {x['inciso']:12s} R$ {x['empenhado']:>13,.2f} {x['dispensas']:4d} disp  {x['fornecedor'][:35]} | {x['natureza'][:40]}")

# ---------------------------------------------------------------- D. valor de cada dispensa perto do limite
# Valor homologado da dispensa no PNCP (ou estimado, se não houver) dividido pelo limite do seu inciso.
# Muitas dispensas logo abaixo de 100% e poucas logo acima pode indicar pedidos ajustados para caber no limite.
FAIXAS = [(0.5, 0.6, "50–60%"), (0.6, 0.7, "60–70%"), (0.7, 0.8, "70–80%"), (0.8, 0.9, "80–90%"),
          (0.9, 1.0, "90–100%"), (1.0, 1e9, "Acima do limite")]
faixa = {rot: {"faixa": rot, "ordem": i, "dispensas": 0, "valor": 0.0} for i, (_, _, rot) in enumerate(FAIXAS)}
abaixo_50 = 0
forn_proc = defaultdict(set)
proc_anulado = {e["processo"].split("/")[0] for e in dsp} - {e["processo"].split("/")[0] for e in ativos}
for e in ativos:
    forn_proc[e["processo"].split("/")[0]].add(e["cnpj"] or "PF")
for proc, x in pncp.items():
    r = x["r"]
    if not x["inciso"] or r.get("situacaoCompraNome") == "Revogada":
        continue
    v = num(r.get("valorTotalHomologado")) or num(r.get("valorTotalEstimado"))
    pct = v / LIMITE[x["inciso"]]
    if pct < 0.5:
        abaixo_50 += 1
        continue
    for a, b, rot in FAIXAS:
        if a <= pct < b:
            faixa[rot]["dispensas"] += 1
            faixa[rot]["valor"] += v
    if pct >= 1.0:
        fs = sorted(forn_proc.get(proc, set()) - {"PF"})
        caso("Dispensa acima do limite", 1, fs[0] if len(fs) == 1 else None,
             f"Dispensa {proc[1:]}/{ANO}: o valor publicado no PNCP é {pct:.0%} do limite do art. 75, {x['inciso']}, "
             f"informado como amparo. Objeto: {(r.get('objetoCompra') or '').strip()[:90]}.",
             v, proc, nome=None if len(fs) == 1 else (f"{len(fs)} fornecedores" if fs else
                                                         "Empenho anulado" if proc in proc_anulado else "Sem empenho identificado"))
linhas_faixa = [dict(f, valor=round(f["valor"], 2)) for f in faixa.values()]
print("D faixas:", [(f["faixa"], f["dispensas"]) for f in linhas_faixa], "abaixo de 50%:", abaixo_50)

# ---------------------------------------------------------------- E. pagamento registrado antes da liquidação
# Só compras (processos S, E, I, N...). Os processos "O" (folha, tributos, repasses) ficam de fora: neles a ordem
# das datas segue rotinas contábeis próprias.
pag_antes = defaultdict(lambda: {"v": 0.0, "e": None, "datas": set()})
for e in dsp:
    if e["processo"].startswith("O"):
        continue
    for r in e["linhas"]:
        if r["Data Pagamento"] and r["Data Liquidação"] and num(r["Valor Pago"]) > 0 \
                and iso(r["Data Pagamento"]) < iso(r["Data Liquidação"]) \
                and "adiantamento" not in (r["Ação"] + r["Tipo Docto Fiscal"] + r["Descrição do Empenho"]).lower():
            k = (r["Nro Empenho"], r["Data Empenho"], r["Data Pagamento"], r["Valor Pago"])
            if k not in pag_antes[(r["Nro Empenho"], r["Data Empenho"])]["datas"]:
                pag_antes[(r["Nro Empenho"], r["Data Empenho"])]["datas"].add(k)
                pag_antes[(r["Nro Empenho"], r["Data Empenho"])]["v"] += num(r["Valor Pago"])
                pag_antes[(r["Nro Empenho"], r["Data Empenho"])]["e"] = (e, r)
for k, x in pag_antes.items():
    e, r = x["e"]
    caso("Pagamento antes da liquidação", 6, e["cnpj"],
         f"Empenho {k[0]} (processo {e['processo']}): pagamento registrado em {r['Data Pagamento']}, "
         f"liquidação registrada em {r['Data Liquidação']}",
         x["v"], k[0] + k[1])

# ---------------------------------------------------------------- F. fornecedor com sanção que vale em Lençóis Paulista
# CEIS/CNEP da CGU. Conta só sanção que impede contratar e que alcança o Município:
#   - aplicada pela própria Prefeitura de Lençóis Paulista;
#   - declaração de inidoneidade (Lei 14.133, art. 156, § 5º: vale para todos os entes);
#   - decisão judicial registrada com abrangência "Todas as Esferas em todos os Poderes".
# Impedimento aplicado por outro órgão administrativo (município, Estado, União) vale só no ente que aplicou
# (Lei 14.133, art. 156, § 4º; Lei 13.019, art. 73, II), mesmo quando o registro indica abrangência maior: fica fora.
# Multa e publicação extraordinária (Lei 12.846) não impedem contratar: ficam fora.
# A sanção vale para a pessoa jurídica: o cruzamento usa a raiz do CNPJ (8 dígitos), que inclui matriz e filiais.
# O CEIS repete a mesma sanção para cada estabelecimento: aqui ela conta uma vez.
# Entra como caso quando há empenho do fornecedor com data dentro do período da sanção.
SINAL_SANCAO = "Sanção registrada no período dos empenhos"
emp_por_raiz = defaultdict(list)
for e in ativos:
    if e["cnpj"]:
        emp_por_raiz[e["cnpj"][:8]].append(e)
JUDICIAL = re.compile(r"VARA|TRIBUNAL|TRF|JUSTICA|JUDICI|GRAU")
sancoes_cruzadas = 0
sancoes = {}
datas_listas = []
for arq in sorted(glob.glob(os.path.join(ENT, "sancoes", "x", "*.csv"))):
    lista = "CNEP" if "CNEP" in arq.upper() else "CEIS"
    datas_listas.append(os.path.basename(arq)[:8])
    for s in csv.DictReader(open(arq, encoding="latin-1"), delimiter=";"):
        doc = re.sub(r"\D", "", s["CPF OU CNPJ DO SANCIONADO"])
        if len(doc) != 14 or doc[:8] not in emp_por_raiz:
            continue
        sancoes_cruzadas += 1
        cat, abr, org = s["CATEGORIA DA SANÇÃO"], s["ABRAGÊNCIA DA SANÇÃO"], s["ÓRGÃO SANCIONADOR"]
        if cat in ("Multa", "Publicação extraordinária da decisão condenatória") or "Advert" in cat:
            continue
        if "LENCOIS PAULISTA" in sem_acento(org):
            motivo = "aplicada pela própria Prefeitura"
        elif "Inidoneidade" in cat:
            motivo = "a inidoneidade vale para toda a Administração Pública"
        elif abr == "Todas as Esferas em todos os Poderes" and JUDICIAL.search(sem_acento(org)):
            motivo = "decisão judicial com abrangência em todas as esferas"
        else:
            continue
        ini, fim = iso(s["DATA INÍCIO SANÇÃO"]), iso(s["DATA FINAL SANÇÃO"])
        k = (doc[:8], cat, org, ini, fim)
        x = sancoes.setdefault(k, {"lista": lista, "s": s, "motivo": motivo, "docs": set()})
        x["docs"].add(doc)
for (raiz, cat, org, ini, fim), x in sancoes.items():
    dentro = [e for e in emp_por_raiz[raiz] if e["data"] >= ini and (not fim or e["data"] <= fim)]
    if not dentro:
        continue
    s = x["s"]
    cs = sorted({e["cnpj"] for e in dentro})
    procs = sorted({e["processo"] for e in dentro})
    fund = re.match(r"^(.*?ART\. [^-;]+)", s["FUNDAMENTAÇÃO LEGAL"].upper())
    fund = f" Fundamento: {fund.group(1).strip()}." if fund else ""
    anos = [int(p[-4:]) for p in procs if p[-4:].isdigit()]
    antes = " (processo aberto antes do início da sanção)" if anos and max(anos) < int(ini[:4]) else ""
    outro = "" if set(cs) & x["docs"] else (
        f" O registro no CEIS é de outro estabelecimento da mesma empresa "
        f"({', '.join(cnpj_publico(d) for d in sorted(x['docs'])[:2])}{'...' if len(x['docs']) > 2 else ''}); "
        f"vale conferir se a decisão alcança o estabelecimento contratado.")
    caso(SINAL_SANCAO, 2, cs[0],
         f"{x['lista']}: {cat.lower()}, registrada por {org.strip()} ({s['ESFERA ÓRGÃO SANCIONADOR'].lower()}), "
         f"de {br(ini)} a {br(fim) if fim else 'sem data final'}; {x['motivo']}.{fund} "
         f"{len(dentro)} empenho(s) com data no período, do(s) processo(s) {processos_txt(dentro)}{antes}.{outro}",
         sum(e["empenhado"] for e in dentro), "|".join([cat, ini]))
print(f"F sanções: {sancoes_cruzadas} registros cruzados pela raiz do CNPJ, {sum(1 for c in casos if c['ordem'] == 2)} com efeito e empenho no período")

# ---------------------------------------------------------------- G, J, MEI: cadastro na Receita
emp_cnpj = defaultdict(list)
for e in dsp:
    if e["cnpj"]:
        emp_cnpj[e["cnpj"]].append(e)
novas = []
for c, es in emp_cnpj.items():
    d = cad.get(c)
    if not d:
        continue
    pos = [e for e in es if e["empenhado"] > 0]
    total = sum(e["empenhado"] for e in es)
    # J. situação cadastral diferente de ATIVA, com empenho depois da data dessa situação
    sit, dsit = d.get("descricao_situacao_cadastral"), d.get("data_situacao_cadastral") or ""
    if sit and sit != "ATIVA":
        depois = [e for e in pos if e["data"] >= dsit]
        if depois:
            caso("CNPJ não ativo na Receita", 3, c,
                 f"Cadastro da Receita: {sit.lower()} desde {br(dsit)}. {len(depois)} empenho(s) com data posterior, "
                 f"processo(s) {processos_txt(depois)}",
                 sum(e["empenhado"] for e in depois), "sit")
    # MEI: pagamentos de 2026 recebidos enquanto optante pelo MEI, acima do teto anual de receita
    op, ex = d.get("data_opcao_pelo_mei"), d.get("data_exclusao_do_mei")
    if op and op <= f"{ANO}-12-31" and (not ex or ex >= f"{ANO}-01-01"):
        pago = sum(v for e in es for (dp, v) in [(iso(k[0]), v) for k, v in e["pagos"].items()]
                   if dp >= op and (not ex or dp < ex))
        if pago > MEI_TETO:
            caso("MEI acima do teto", 4, c,
                 f"Recebeu da Prefeitura em {ANO}, como optante pelo MEI, {moeda(pago)}: acima do teto anual de {moeda(MEI_TETO)}"
                 + (f" e da tolerância de 20% ({moeda(MEI_TOLERANCIA)})" if pago > MEI_TOLERANCIA else "")
                 + f". Processo(s) {processos_txt(pos)}",
                 pago, "mei")
    # G. empresa aberta pouco antes do primeiro empenho de 2026
    # Aluguel de imóvel fica de fora: o que se escolhe é o imóvel, e é comum o dono abrir uma empresa só para alugá-lo.
    ini = d.get("data_inicio_atividade")
    if ini and pos and total >= EMPRESA_NOVA_MIN and natureza_principal(pos) != "Locacao de Imoveis":
        prim = min(e["data"] for e in pos)
        dias = (date.fromisoformat(prim) - date.fromisoformat(ini)).days
        if dias <= EMPRESA_NOVA_DIAS:
            novas.append((c, ini, prim, dias, total))
            caso("Empresa recém-aberta", 5, c,
                 f"Aberta em {br(ini)}; primeiro empenho em {br(prim)} ({dias} dias depois). "
                 f"Principal despesa: {natureza_principal(pos)}; processo(s) {processos_txt(pos)}", total, "nova")
print(f"G empresas novas (<= {EMPRESA_NOVA_DIAS} dias, >= R$ {EMPRESA_NOVA_MIN:,.0f}): {len(novas)}")

# ---------------------------------------------------------------- K. fornecedores com sócio em comum
# Sócio pessoa física igual (nome + dígitos visíveis do CPF no QSA) em empresas diferentes que receberam
# empenhos de dispensa na mesma natureza: podem ter concorrido entre si nas cotações. Nome do sócio não é mostrado.
nat_disp = defaultdict(lambda: defaultdict(float))  # cnpj -> natureza -> empenhado em dispensas
for e in dsp:
    if e["cnpj"] and e["processo"].startswith("S"):
        nat_disp[e["cnpj"]][e["natureza"]] += e["empenhado"]
socio_emp = defaultdict(set)
for c, d in cad.items():
    for q in d.get("qsa") or []:
        doc = q.get("cnpj_cpf_do_socio") or ""
        if doc.startswith("***") and q.get("nome_socio"):
            socio_emp[(sem_acento(q["nome_socio"]), doc)].add(c)
# matriz e filiais (mesma raiz) são a mesma empresa: só conta par de raízes diferentes
pares = defaultdict(set)  # grupo de empresas -> naturezas em comum
for _, emps in socio_emp.items():
    emps = sorted(emps)
    for i in range(len(emps)):
        for j in range(i + 1, len(emps)):
            if emps[i][:8] == emps[j][:8]:
                continue
            comuns = {n for n, v in nat_disp[emps[i]].items() if v > 0} & {n for n, v in nat_disp[emps[j]].items() if v > 0}
            if comuns:
                pares[(emps[i], emps[j])] |= comuns
# junta pares que se encadeiam (A-B, B-C) num mesmo grupo
grupo_de = {}
for a, b in pares:
    ga, gb = grupo_de.get(a, {a}), grupo_de.get(b, {b})
    g = ga | gb
    for x in g:
        grupo_de[x] = g
grupos = {frozenset(g) for g in grupo_de.values()}
linhas_soc = []
chaves_soc = set()
for g in grupos:
    g = sorted(g)
    comuns = set().union(*[pares[p] for p in pares if p[0] in g])
    v_comum = {n: sum(nat_disp[c][n] for c in g) for n in comuns}
    principal = max(v_comum, key=v_comum.get)
    uma_por_raiz = list({c[:8]: c for c in reversed(g)}.values())[::-1]  # matriz e filial: nome uma vez só
    docs = [cnpj_publico(c, nome_de.get(c, "")) for c in g]
    linhas_soc.append({"chave": chave_unica("|".join(docs), chaves_soc), "empresas": "; ".join(nome_publico(c, nome_de.get(c, "")) for c in uma_por_raiz),
                       "cnpjs": "; ".join(docs), "qtd_empresas": len(g),
                       "naturezas_comuns": len(comuns), "natureza_principal": principal,
                       "empenhado_comum": round(sum(v_comum.values()), 2)})
linhas_soc.sort(key=lambda x: -x["empenhado_comum"])
print(f"K grupos com sócio em comum e mesma natureza em dispensas: {len(linhas_soc)}")
for x in linhas_soc[:10]:
    print(f"   R$ {x['empenhado_comum']:>12,.2f} {x['qtd_empresas']} emp {x['naturezas_comuns']} nat  {x['empresas'][:70]} | {x['natureza_principal'][:30]}")

# ---------------------------------------------------------------- resumo
def soma(sinal):
    cs = [c for c in casos if c["sinal"] == sinal]
    return len(cs), round(sum(c["valor"] for c in cs), 2)


f_disp = faixa["90–100%"]
resumo_def = [
    ("natureza", "Dispensas por valor acima do limite anual, por natureza",
     "Soma no ano das dispensas do art. 75, I ou II, na mesma natureza de despesa, passa do limite do inciso",
     len(linhas_nat), sum(x["empenhado"] for x in linhas_nat)),
    ("fornecedor_natureza", "Mesmo fornecedor, mesma natureza, acima do limite anual",
     "Um fornecedor somou no ano, em dispensas por valor da mesma natureza, mais que o limite do inciso",
     len(linhas_fn), sum(x["empenhado"] for x in linhas_fn)),
    ("faixa_90", "Dispensas entre 90% e 100% do limite",
     f"Valor da dispensa no PNCP entre 90% e 100% do limite do seu inciso (de 80% a 90%: {faixa['80–90%']['dispensas']})",
     f_disp["dispensas"], f_disp["valor"]),
    ("acima", "Dispensa acima do limite do inciso",
     "Valor da dispensa no PNCP maior que o limite do inciso informado como amparo", *soma("Dispensa acima do limite")),
    ("sancao", SINAL_SANCAO,
     "CEIS/CNEP: sanção que impede contratar e pode alcançar o Município, com empenho do fornecedor dentro do período",
     *soma(SINAL_SANCAO)),
    ("situacao", "CNPJ não ativo na Receita",
     "Empresa baixada, inapta ou suspensa, com empenho depois dessa data", *soma("CNPJ não ativo na Receita")),
    ("mei", "MEI acima do teto de receita",
     f"MEI que recebeu da Prefeitura em {ANO} mais que o teto anual de R$ {MEI_TETO / 1000:.0f} mil", *soma("MEI acima do teto")),
    ("nova", "Empresa recém-aberta",
     f"Aberta até {EMPRESA_NOVA_DIAS} dias antes do primeiro empenho de {ANO}, com R$ 50 mil ou mais empenhados (fora aluguel de imóvel)",
     *soma("Empresa recém-aberta")),
    ("socios", "Fornecedores com sócio em comum",
     "Empresas com o mesmo sócio que receberam por dispensa na mesma natureza (grupos)",
     len(linhas_soc), sum(x["empenhado_comum"] for x in linhas_soc)),
    ("pagamento", "Pagamento antes da liquidação",
     "Compra paga antes da data de liquidação registrada (sem adiantamentos)", *soma("Pagamento antes da liquidação")),
]
resumo = [{"chave": k, "ordem": i, "ponto": p, "criterio": c, "casos": n, "valor": round(v, 2)}
          for i, (k, p, c, n, v) in enumerate(resumo_def)]
for x in resumo:
    print(f"   {x['casos']:5d}  R$ {x['valor']:>15,.2f}  {x['ponto']}")

# ---------------------------------------------------------------- saída: arquivos {rows, meta} do painel
datas = sorted(set(datas_listas))
ENTRADA = (f"Empenhos {ANO} do Portal da Transparência (até {br(exportado)}); dispensas publicadas no PNCP "
           f"({len(pncp)} de {ANO}, {cobertura:.0%} das dispensas com empenho); cadastro CNPJ na Receita via BrasilAPI "
           f"({len(cad)} fornecedores); CEIS/CNEP da CGU de {', '.join(br(f'{d[:4]}-{d[4:6]}-{d[6:]}') for d in datas)}.")


def salvar(nome, rows, notas=()):
    if os.environ.get("SEM_CODIGO") == "1":
        meta = [{"label": "Script", "value": "scripts/gerar_alertas.py"}]
    else:
        meta = [{"label": "gerar_alertas.py", "value": CODIGO, "type": "code", "lang": "python"}]
    meta.append({"label": "Entrada", "value": ENTRADA})
    meta += [{"label": "Observação", "value": n} for n in notas]
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(SAI, nome + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False)


AVISO = "Ponto de atenção não é prova de irregularidade: indica onde vale pedir explicação ou olhar o processo."
ANULACOES = (f"Cada empenho entra com as anulações (estornos) já descontadas; os {anulados} empenhos de {ANO} "
             "anulados por inteiro ficam de fora.")
salvar("alertas_resumo", resumo, [AVISO, ANULACOES])
salvar("alertas_natureza", linhas_nat[:15],
       [f"{len(linhas_nat)} naturezas passam do limite; aqui as 15 com maior excesso em reais.",
        "Natureza da despesa (subelemento do empenho) usada como aproximação do 'ramo de atividade' do art. 75, § 1º.",
        "Energia elétrica fica de fora: é comprada da distribuidora local, sem concorrência possível."])
salvar("alertas_fornecedor_natureza", linhas_fn[:15],
       [f"{len(linhas_fn)} pares fornecedor + natureza passam do limite; aqui os 15 com maior excesso em reais."])
salvar("alertas_faixa_limite", linhas_faixa,
       [f"{abaixo_50} dispensas por valor ficaram abaixo de 50% do limite e não aparecem no gráfico."])
info = [("cobertura_pncp", round(100 * cobertura, 1), f"Dispensas de {ANO} com empenho achadas no PNCP, em %"),
        ("dispensas_com_empenho", len(disp_2026), f"Dispensas de {ANO} com empenho"),
        ("dispensas_no_pncp", len(disp_pncp), f"Dispensas de {ANO} com empenho achadas no PNCP"),
        ("abaixo_50", abaixo_50, "Dispensas por valor abaixo de 50% do limite"),
        ("sancoes_cruzadas", sancoes_cruzadas, "Registros do CEIS/CNEP com a raiz do CNPJ de um fornecedor"),
        ("cadastros", len(cad), "Fornecedores com cadastro consultado na Receita"),
        ("empenhos_anulados", anulados, "Empenhos anulados por inteiro, fora dos pontos de atenção"),
        ("data_sancoes", br(f"{datas[-1][:4]}-{datas[-1][4:6]}-{datas[-1][6:]}"), "Data das listas CEIS/CNEP"),
        ("exportado_em", br(exportado), "Data do empenho mais recente")]
salvar("alertas_info", [{"chave": k, "valor": v, "descricao": d} for k, v, d in info])
casos.sort(key=lambda x: (x["ordem"], -x["valor"]))
salvar("alertas_casos", casos, ["Empresário individual (inclui MEI) aparece sem o nome, que é o nome da pessoa.", ANULACOES])
salvar("alertas_socios", linhas_soc,
       ["O nome do sócio em comum não é mostrado. Empresas da mesma família ou grupo podem ter sócio em comum "
        "sem irregularidade; o ponto é saber se concorreram entre si nas cotações."])
print("casos por sinal:", {s: sum(1 for c in casos if c["sinal"] == s) for s in dict.fromkeys(c["sinal"] for c in casos)})
