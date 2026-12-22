"""Memória de cálculo do solo grampeado passo a passo (HTML, PDF e Word), igual para o PLAXIS e para o Slide.

Ordem: objetivo e método → dados informados → valores adotados → método do cálculo manual (q_s, capacidades do
grampo, cunhas planas, Bishop com grampos, deslizamento, paramento, deslocamento) → triagem → arranjos calculados
no programa → quadro de decisão → passo a passo dos escolhidos (geometria, capacidades, superfícies críticas com as
forças nos grampos, deslizamento, paramento, deslocamento, resultado do programa com prints, custo) → limitações →
referências.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from . import documento as DOC
from . import entrada as E
from . import terreno as T
from .croquis import forcas_fatias

br = E.br
REFERENCIAS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 11682**: estabilidade de encostas. Rio de Janeiro: ABNT, 2009.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 16920-2**: muros e taludes em solos reforçados: parte 2: solos "
    "grampeados. Rio de Janeiro: ABNT, 2021.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 6118**: projeto de estruturas de concreto. Rio de Janeiro: ABNT, 2023.",
    "BISHOP, A. W. The use of the slip circle in the stability analysis of slopes. **Géotechnique**, London, v. 5, "
    "n. 1, p. 7-17, 1955.",
    "CLOUTERRE. **Recommandations Clouterre 1991**: soil nailing recommendations. Paris: Presses de l'École "
    "Nationale des Ponts et Chaussées, 1991.",
    "FERNANDES, M. T.; FERNANDES, G. L. D.; PORTO, T. B. Avaliação da utilização de solo reforçado com grampo na "
    "estabilização de um talude de escavação composto por solo arenoso. In: CONGRESSO BRASILEIRO DE MECÂNICA DOS "
    "SOLOS E ENGENHARIA GEOTÉCNICA, 21., 2024, Balneário Camboriú. **Anais** [...]. São Paulo: ABMS, 2024.",
    "GONDIM, A. **Dimensionamento geotécnico de solo grampeado**. 2018. Trabalho de Conclusão de Curso (Graduação "
    "em Engenharia Civil) – Universidade Federal de Uberlândia, Uberlândia, 2018.",
    "LAZARTE, C. A. et al. **Soil nail walls reference manual**. Washington, DC: Federal Highway Administration, "
    "2015. (Geotechnical Engineering Circular, n. 7; FHWA-NHI-14-007).",
    "ORTIGÃO, J. A. R. Pullout tests in soil nailing structures. **Solos e Rochas**, São Paulo, v. 20, n. 1, "
    "p. 39-43, 1997.",
    "ORTIGÃO, J. A. R.; SAYÃO, A. S. F. J. **Manual técnico de encostas**: ancoragens e grampos. 2. ed. Rio de "
    "Janeiro: GEO-RIO, 2000.",
    "SEVERO, R. N. F. et al. **Estabilização de encostas de corte utilizando solo grampeado**: estudo de caso no "
    "município de Bananeiras-PB. 2024.",
    "TAYLOR, T.; COLLIN, J.; BERG, R. **Evaluation of limit equilibrium analysis methods for design of soil nail "
    "walls**. Washington, DC: Federal Highway Administration, 2017. (FHWA-NHI-17-068).",
    "TOMIMORI, B. Y.; ELEUTÉRIO, J. O. S. **Análise do comportamento de ensaios de arrancamento em solo grampeado "
    "com face vertical**. 2026. Trabalho de Conclusão de Curso (Graduação em Engenharia Civil) – Universidade "
    "Federal de Mato Grosso do Sul, Campo Grande, 2026.",
    "WHITMAN, R. V.; BAILEY, W. A. Use of computers for slope stability analysis. **Journal of the Soil Mechanics "
    "and Foundations Division**, New York, v. 93, n. SM4, p. 475-498, 1967.",
]
REF_PROGRAMA = {
    "plaxis": ["BENTLEY SYSTEMS. **PLAXIS 2D**: reference manual. Exton: Bentley Systems, 2024.",
               "BOLTON, M. D. The strength and dilatancy of sands. **Géotechnique**, London, v. 36, n. 1, p. 65-78, 1986.",
               "TEIXEIRA, A. H.; GODOY, N. S. Análise, projeto e execução de fundações rasas. In: HACHICH, W. et al. "
               "(ed.). **Fundações**: teoria e prática. 2. ed. São Paulo: Pini, 1998."],
    "slide": ["ROCSCIENCE. **Slide**: 2D limit equilibrium slope stability analysis. Version 6.0. Toronto: "
              "Rocscience, 2010.",
              "ROCSCIENCE. Soil nail. In: ROCSCIENCE. **Slide3 documentation**: support properties. Toronto: "
              "Rocscience, 2025. Disponível em: https://www.rocscience.com/help/slide3/documentation/support-2/"
              "support-properties/soil-nail. Acesso em: 16 dez. 2026."],
}
NOMES_ESC = {"melhor_reprovada": "Melhor entre os reprovados (NÃO aprovado)", "mais_economica": "Mais econômico",
             "equilibrada": "Equilibrado", "mais_conservadora": "Mais conservador", "arranjo_unico": "Arranjo analisado"}
ORDEM_ESC = ("arranjo_unico", "mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada")
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def _m(s):
    return s.replace(",", "{,}")


def _valor_campo(c, v):
    if c["tipo"] == "lista":
        return ", ".join(br(x, 2) if isinstance(x, float) else str(x) for x in v)
    if c["tipo"] == "num":
        return br(v, 3).rstrip("0").rstrip(",") if isinstance(v, float) else str(v)
    return str(v) if v not in (None, "") else "—"


def _ok(c):
    return "atende" if c else "NÃO atende"


# ---------------------------------------------------------------------- seções gerais
def secao_entradas(doc, p, programa, grupos=None, num=2):
    doc.h(1, f"{num}. Dados informados pelo usuário")
    doc.p("Tudo o que está nesta seção foi digitado (ou confirmado) pelo usuário na tela de entrada.")
    n = 0

    def sub(titulo):
        nonlocal n
        n += 1
        t = titulo.split(". ", 1)[1] if titulo[:1].isdigit() else titulo
        doc.h(2, f"{num}.{n} {t}")
    for gid, titulo, _ in E.GRUPOS:
        if (gid in ("plaxis", "slide") and gid != programa) or (grupos and gid not in grupos):
            continue
        if gid == "solo":
            sub(titulo)
            cab = ["Camada", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "c' (kPa)", "φ' (°)", "N_SPT", "q_s ensaio (kPa)"]
            if programa == "plaxis":
                cab += ["Tipo", "E (MPa)", "ν"]
            linhas = []
            for c in p["camadas"]:
                l = [c["nome"], br(c["espessura"]), br(c["gamma"], 1), br(c["gamma_sat"], 1), br(c["c"], 1),
                     br(c["phi"], 1), br(c.get("NSPT") or 0, 0), br(c["qs"], 1) if c.get("qs") else "—"]
                if programa == "plaxis":
                    l += [c.get("tipo", ""), br(c["E"], 1) if c.get("E") else "pelo N", br(c.get("nu"))]
                linhas.append(l)
            doc.tab(cab, linhas, "Camadas horizontais, espessura a partir da cota da crista. A última continua até o "
                                 "fundo do modelo.")
            continue
        if gid == "sondagem":
            if programa == "plaxis" and p.get("sondagem"):
                sub(titulo)
                doc.tab(["Profundidade (m)", "N_SPT"], [[br(s["prof"]), br(s["N"], 0)] for s in p["sondagem"]])
            continue
        campos = [c for c in E.CAMPOS if c["g"] == gid and c["k"] in p and E.visivel_campo(c, p)
                  and c["prog"] in ("ambos", programa)]
        if not campos:
            continue
        sub(titulo)
        doc.tab(["Item", "Valor", "Unidade"], [[E.so_programa(c["rot"], programa), _valor_campo(c, p[c["k"]]), c["un"]]
                                               for c in campos])


def secao_adotados(doc, adot, motor, p, der):
    doc.h(1, "3. Valores adotados e calculados pelo programa")
    doc.p("Valores que o usuário não digitou: saem das entradas por fórmula (mostrada ao lado) ou de norma e "
          "referência citada. Nenhum valor é arbitrado: o que não é calculado é campo da tela.")
    doc.tab(["Item", "Valor", "Unidade", "Como foi obtido"],
            [[a["rot"], br(a["valor"], 3) if isinstance(a["valor"], (int, float)) else str(a["valor"]), a["un"],
              a["conta"]] for a in adot])
    doc.p("Sinais e eixos: pé da face em (0; −H) e crista em (H·tan β; 0); a escavação fica à esquerda (x < 0) e o "
          "terreno contido à direita. A massa escorrega da direita para a esquerda (Slide: 'right to left'). Cada "
          "grampo sai da face com inclinação i abaixo da horizontal, na direção (cos i; −sen i).")
    if motor:
        doc.h(2, f"Premissas do modelo no {motor.rotulo}")
        doc.tab(["Item", "Valor adotado", "Origem"], [l for l in motor.premissas(p, der) if l])


def secao_metodo(doc, p):
    doc.h(1, "4. Método do cálculo manual")
    doc.p("O cálculo manual faz a triagem de todos os arranjos e confere o programa. Segue o Guia de dimensionamento "
          "de solo grampeado do autor, com base em LAZARTE et al. (2015) e na NBR 16920-2 (ABNT, 2021).")
    doc.h(2, "4.1 Atrito lateral e capacidades do grampo")
    doc.p("Atrito lateral unitário q_s (kPa) de cada camada: o ensaio de arrancamento, quando informado; senão a "
          "correlação com o N_SPT escolhida (SEVERO et al., 2024):")
    doc.eq(r"q_s = 50 + 7{,}5\,N \quad \mathrm{(Ortig\tilde{a}o,\ 1997)} \qquad q_s = 67 + 60 \ln N \quad \mathrm{(Ortig\tilde{a}o\ e\ Say\tilde{a}o,\ 2000)}")
    doc.p("Aderência admissível por metro de grampo e capacidade admissível da barra, com a espessura de sacrifício:")
    doc.eq(r"t_{adm} = \frac{\pi D q_s}{FS_{arr}} \qquad d_{ef} = d - 2 e_s \qquad R_T = \frac{f_{yk} \pi d_{ef}^2 / 4}{FS_t}")
    doc.p("Capacidade admissível da cabeça (ligação com o paramento), a menor das resistências do paramento à punção "
          "e à flexão dividida pelo FS do paramento (LAZARTE et al., 2015, cap. 6):")
    doc.eq(r"R_{FP} = 0{,}33 \sqrt{f_{ck}}\, \pi D'_c h \qquad R_{FF} = C_F (m_{neg} + m_{pos}) \frac{8 S_h}{S_v} \qquad R_F = \frac{\min(R_{FP}; R_{FF})}{FS_{par}}")
    doc.p("com D'c = b_PL + h, m = A_s f_y (d − a/2) por metro e a = A_s f_y / (0,85 f_ck). Força que um grampo leva "
          "quando a superfície o cruza a uma distância t* da cabeça (LAZARTE et al., 2015; Rocscience, Soil Nail):")
    doc.eq(r"T = \min\left[\int_{t^*}^{L} t_{adm}\, ds;\ R_T;\ R_F + \int_{0}^{t^*} t_{adm}\, ds\right] \qquad T_m = T / S_h")
    doc.p("A aderência é integrada ao longo do grampo com o t_adm da camada de cada trecho. A força age no ponto de "
          "cruzamento, na direção do grampo, puxando a massa para dentro do maciço (força ativa, método A do Slide, "
          "como na FHWA, TAYLOR; COLLIN; BERG, 2017).")
    doc.h(2, "4.2 Estabilidade global: cunhas planas")
    doc.p("Cunhas planas que saem na face no pé e a meia altura entre linhas consecutivas de grampos, com ângulo θ "
          f"(com a horizontal) do menor φ' até 89° (ou a inclinação da face), em passos de {br(p['cunha_passo'], 2)}°. "
          "Para cada cunha, com W o peso (γ natural acima do NA e saturado abaixo) mais a sobrecarga, U a resultante da "
          "poropressão no plano, Σc'·l a coesão integrada ao longo do plano e tan φ'_méd a média ponderada pelo "
          "comprimento em cada camada (Guia de dimensionamento, eq. 11):")
    doc.eq(r"FS = \frac{\sum c' l + [W \cos\theta + \sum T_m \sin(\theta + i) - U] \tan\phi'_{m}}{W \sin\theta - \sum T_m \cos(\theta + i)}")
    doc.h(2, "4.3 Estabilidade global: Bishop simplificado com os grampos")
    doc.p("Em cada círculo, as forças dos grampos entram como forças externas: a componente vertical soma-se ao peso "
          "da fatia em que o grampo cruza a base, e o momento das forças em torno do centro reduz o momento "
          "instabilizante:")
    doc.eq(r"FS = \frac{\sum [c' b + (W + Q + T_v - u b) \tan\phi'] / m_\alpha}{\sum (W + Q) \sin\alpha - \sum M_T / R} \qquad m_\alpha = \cos\alpha + \frac{\sin\alpha \tan\phi'}{FS}")
    gr = ("x de (pé − 1,5·H) a (crista + 1,0·H) e y de 0 a 2·H acima da crista, 20 × 20 intervalos"
          if p["grelha_modo"] == "regra do app" else
          f"x de {br(p['grelha_x1_H'])}·H a crista + {br(p['grelha_x2_H'])}·H e y de {br(p['grelha_y1_H'])}·H a "
          f"{br(p['grelha_y2_H'])}·H, {p['grelha_n']} × {p['grelha_n']} intervalos")
    doc.lista([f"Grelha de centros: {gr}; {p['raios']} raios por centro mais o círculo pelo pé; refinamento 8 × 8 em "
               "± uma célula em torno do melhor centro, com o dobro de raios.",
               f"Fatias: {p['fatias']}; circulo descartado com m_α ≤ 0,2 (Whitman e Bailey, 1967) ou profundidade "
               f"menor que {br(E.prof_minima(p)[0])} m (Minimum Depth: {E.prof_minima(p)[1]}).",
               "FS global do cálculo manual = o menor entre a cunha plana crítica e o círculo crítico. O mesmo cálculo "
               "sem os grampos mostra a necessidade da contenção."])
    doc.h(2, "4.4 Deslizamento do bloco grampeado")
    doc.p("O bloco de largura B (projeção horizontal do grampo até a ponta) é verificado como muro de gravidade "
          "contra o empuxo ativo de Rankine na altura H1 (H mais o talude acima sobre o bloco), com c' e φ' da camada "
          "da base e a coesão desprezada no empuxo (Guia de dimensionamento, eq. 12 a 14; LAZARTE et al., 2015):")
    doc.eq(r"FS_{desl} = \frac{c'_b B + (W + Q + P_a \sin\omega) \tan\phi'_b}{P_a \cos\omega} \qquad P_a = \frac{1}{2}\gamma H_1^2 K_a + q K_a H_1")
    doc.p("Com terreno não horizontal, ω é a inclinação média do terreno da crista até x = B. Como essa média pode "
          "subestimar o empuxo de um terreno quebrado (talude que começa depois de B, degrau, berma), o P_a adotado é o "
          "maior entre o de Rankine e o da maior cunha plana (Coulomb por tentativas, c' = 0) atrás do plano vertical "
          "x = B, do pé do bloco até o terreno real, com o peso pelas camadas, a sobrecarga sobre a cunha e o empuxo "
          "inclinado de ω:")
    doc.eq(r"P_a = \max_\theta \frac{(W_c + Q_c) \sin(\theta - \phi'_b)}{\cos(\theta - \phi'_b - \omega)}")
    doc.h(2, "4.5 Paramento e deslocamento")
    doc.p("Força na cabeça do grampo (Clouterre, em LAZARTE et al., 2015), com T_máx a maior força de grampo na "
          "superfície crítica e S_máx o maior espaçamento, em m; o paramento atende se R_FP/FS e R_FF/FS ≥ T0:")
    doc.eq(r"T_0 = T_{max} [0{,}6 + 0{,}2 (S_{max} - 1)]")
    doc.p("Deslocamento horizontal do topo e distância atrás da face em que o terreno se move (LAZARTE et al., 2015):")
    doc.eq(r"\delta_h = (\delta_h / H)_i\, H \qquad D_{DEF} = C (1 - \tan\beta) H")


def secao_triagem(doc, p, itens, total, fs_min, figs_gerais):
    doc.h(1, "5. Triagem de todos os arranjos")
    ok = [x for x in itens if x["manual"]["ok"]]
    doc.p(f"Arranjos distintos estudados: **{total}** (combinação das listas da seção 8). Atendem a todas as "
          f"verificações manuais (FS global ≥ {br(fs_min, 2)}, deslizamento, paramento): **{len(ok)}**. Custo por "
          "metro de contenção, com os preços da seção 11.")
    from .alternativas import pareto
    front = {x["alt"]["id"] for x in pareto(itens)}
    doc.tab(["Arranjo", "Linhas", "L (m)", "S_v' × S_h (m)", "φ (mm)", "i (°)", "FS cunha", "FS Bishop", "FS desl.",
             "Custo (R$/m)", "Situação", "Pareto"],
            [[x["alt"]["id"], str(len(x["geo"]["grampos"])), br(x["alt"]["L"], 1),
              f"{br(x['geo']['linhas']['Sv_real'], 2)} × {br(x['alt']['Sh'], 2)}", f"{x['alt']['d']:g}",
              f"{x['alt']['i']:g}", br((x["manual"]["lem"].get("cunha") or {}).get("FS"), 3),
              br((x["manual"]["lem"].get("circulo") or {}).get("FS"), 3), br(x["manual"]["deslizamento"]["FS"], 2),
              br(x["manual"]["custo"]["total"], 0), "atende" if x["manual"]["ok"] else ", ".join(x["manual"]["motivos"]),
              "sim" if x["alt"]["id"] in front else ""]
             for x in sorted(itens, key=lambda x: x["manual"]["custo"]["total"])],
            "Triagem pelo cálculo manual, em ordem de custo. 'Pareto': nenhum outro arranjo é ao mesmo tempo mais "
            "barato e mais seguro.")
    for arq, leg in figs_gerais:
        doc.img(arq, leg)


def tabela_analisadas(doc, analisadas, por_id, fs_min, motor, p):
    doc.h(1, f"6. Arranjos calculados no {motor.rotulo if motor else 'programa'}")
    if not analisadas:
        doc.p("Nenhum arranjo foi calculado no programa nesta execução (só triagem).")
        return
    if p.get("modo") != E.UNICA:
        doc.p("Seleção para o programa: o mais barato que atende na triagem e pontos da fronteira de Pareto custo × FS. "
              "Os reprovados por FS voltam corrigidos na rodada seguinte, com r = FS_mín / FS: comprimento L·r "
              "(arredondado para cima no passo de L) e espaçamento S/√r (arredondado para baixo em 0,05 m, nunca "
              "abaixo de 1,00 m).")
    cab = ["Caso", "Rodada", "Custo (R$/m)", "FS manual", "FS programa", "Governa", "Situação"]
    if any(h["v"].get("u_max_mm") is not None for h in analisadas):
        cab.insert(6, "|u| face (mm)")
    rows = []
    for h in sorted(analisadas, key=lambda h: (h["rodada"], h["custo"])):
        v = h["v"]
        r = [h["id"], str(h["rodada"]), br(h["custo"], 0), br(h.get("FS_manual"), 3), br(v["FS"], 3) if v["FS"] else "—",
             h["res"].get("governa") or "redução c-φ", "aprovado" if v["aprovado"] else "reprovado: " + ", ".join(v["motivos"])]
        if len(cab) == 8:
            r.insert(6, br(v.get("u_max_mm"), 1) if v.get("u_max_mm") is not None else "—")
        rows.append(r)
    doc.tab(cab, rows, f"FS mínimo = {br(fs_min, 2)}. A aprovação inclui também o deslizamento e o paramento do "
                       "cálculo manual.")
    origem = [h for h in analisadas if (por_id.get(h["id_alt"]) or {}).get("corrigida_de")]
    if origem:
        doc.lista([f"**{h['id_alt']}**: corrigido de {por_id[h['id_alt']]['corrigida_de']} "
                   f"(r = FS_mín / FS = {br(por_id[h['id_alt']]['razao'], 3)})" for h in origem])


def quadro_decisao(doc, num, esc, linhas_rank, por_id, analisadas, rot):
    lin = {l["id_alt"]: l for l in linhas_rank or []}
    doc.h(1, f"{num}. Quadro de decisão")
    doc.p("Margem = a menor folga entre o FS global (FS / FS_mín), o deslizamento, a tração no aço (no PLAXIS) e o "
          "deslocamento (quando limitado). As três escolhas são arranjos diferentes: mais econômico (menor custo), "
          "mais conservador (maior margem) e equilibrado (mais perto do ponto ideal custo × margem).")
    rows = []
    for k in ("mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
        if k in esc:
            i = esc[k]
            x, l = por_id.get(i) or {}, lin.get(i) or {}
            fs = [h["v"]["FS"] for h in analisadas if h["id_alt"] == i and h.get("principal", True) and h["v"]["FS"]]
            rows.append([f"**{NOMES_ESC[k]}**", i, br(l.get("custo"), 0), br(l.get("margem_min"), 3),
                         br(fs[0], 3) if fs else "—", br(x["manual"]["FS"], 3) if x else "—", x.get("descricao", "")])
    doc.tab(["Papel", "Arranjo", "Custo (R$/m)", "Margem", f"FS ({rot})", "FS manual", "Descrição"], rows)


# ---------------------------------------------------------------------- figuras do programa
def figuras_caso(pasta, programa, h, p, log=print):
    from . import figuras_programa as FP
    d = Path(pasta) / "casos" / h["id"]
    if not d.exists():
        return []
    try:
        if programa == "slide":
            if p.get("slide_capturar_tela", "não") == "sim" and h.get("principal", True):
                capturar_telas_slide(d, p, log)
            return FP.slide(d)
        if programa == "plaxis":
            return FP.plaxis(d)
    except Exception as e:  # noqa: BLE001
        log(f"  figuras do caso {h['id']} falharam: {type(e).__name__}: {e}")
    return []


def capturar_telas_slide(d, p, log=print):
    from . import figuras_programa as FP
    arq_res = d / "resultados.json"
    try:
        res = json.loads(arq_res.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    prints = res.get("prints") or []
    feitos = {x["arquivo"] for x in prints}
    slide_exe = Path(p.get("slide_exe") or Path(p.get("slide_aslide", "")).parent / "Slide.exe")
    exe = FP.interpret_slide(slide_exe)
    telas = [(slide_exe, "nao_circular", "modelo", "Tela do Slide com o modelo (geometria, materiais, sobrecarga e "
                                                    "grampos como Soil Nail)")]
    for busca, rot in (("circular", "busca circular"), ("nao_circular", "busca não circular")):
        telas.append((exe, busca, f"resultado_{busca}", f"Tela do SlideInterpret com o resultado da {rot} "
                                                       "(método de Spencer: superfície crítica e grampos)"))
    for exe_, busca, nome, leg in telas:
        slim = d / f"modelo_{busca}.slim"
        alvo = d / "figuras" / f"slide_tela_{nome}.png"
        if not slim.exists() or str(alvo) in feitos:
            continue
        log(f"  print do Slide: {d.name}, {nome.replace('_', ' ')}")
        if FP.capturar_slide(slim, alvo, exe_, log=log, metodo=None if nome == "modelo" else "Spencer"):
            prints.append({"arquivo": str(alvo), "legenda": leg})
    slim = d / "modelo_circular.slim"
    alvos = {k: d / "figuras" / f"{v}.png" for k, v in FP.SECOES_INFO.items()}
    if slim.exists() and any(str(a) not in feitos for a in alvos.values()):
        log(f"  tabelas do Slide: {d.name}")
        for nome, png in FP.tabelas_slide(slim, d / "figuras", exe, log=log).items():
            if str(png) not in feitos:
                prints.append({"arquivo": str(png), "legenda": FP.LEGENDAS_INFO.get(nome, "Tabela do Slide (Info Viewer)")})
    res["prints"] = prints
    arq_res.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


# ---------------------------------------------------------------------- passo a passo
def _tab_grampos_sup(doc, sup, legenda):
    gs = sup.get("grampos") or []
    if not gs:
        doc.p("Nenhum grampo cruza esta superfície.")
        return
    doc.tab(["Grampo", "Cruzamento (x; y) (m)", "t* da cabeça (m)", "T (kN/grampo)", "T/S_h (kN/m)", "Modo que governa"],
            [[g["nome"], f"({br(g['x'], 2)}; {br(g['y'], 2)})", br(g["t"], 2), br(g["T"], 1), br(g["T_m"], 2), g["modo"]]
             for g in gs], legenda)


def passo_a_passo(doc, num, titulo, item, p, fs_min, res_prog, figs, pasta, programa, log):
    alt, g, m = item["alt"], item["geo"], item["manual"]
    lem = m["lem"]
    figs = figs or []
    doc.h(1, f"{num}. {titulo}: {alt['id']}")
    doc.p(item["descricao"] + ".")
    # geometria
    doc.h(2, f"{num}.1 Geometria e posição dos grampos")
    doc.lista([f"H = {br(g['H'])} m; face com β = {br(g['beta'], 1)}° (crista em x = {br(g['xc'], 3)} m)"
               + "; " + T.descricao(p) + ".",
               "Linhas: " + g["linhas"]["conta"] + ".",
               f"Comprimento L = {br(alt['L'], 2)} m (L/H = {br(alt['L'] / g['H'], 3)}), inclinação i = {br(alt['i'], 1)}°, "
               f"espaçamento horizontal S_h = {br(alt['Sh'], 2)} m, furo D = {br(p['D_furo'], 3)} m, barra φ{alt['d']:g} mm."])
    doc.tab(["Grampo", "z (m)", "Cabeça (x; y)", "Ponta (x; y)"],
            [[gr["nome"], br(gr["z"], 2), f"({br(gr['cabeca'][0], 3)}; {br(gr['cabeca'][1], 3)})",
              f"({br(gr['ponta'][0], 3)}; {br(gr['ponta'][1], 3)})"] for gr in g["grampos"]],
            "Coordenadas dos grampos: ponta = cabeça + L·(cos i; −sen i).")
    for arq, leg in figs[:1]:
        doc.img(arq, leg, "elaborada pelo programa (croqui em escala)")
    # capacidades
    doc.h(2, f"{num}.2 Capacidades do grampo")
    rows = []
    for i, cm in enumerate(p["camadas"]):
        qs, txt = E.qs_camada(p, cm)
        rows.append([cm["nome"], txt, br(math.pi * p["D_furo"] * qs, 2), br(m["t_adm"][i], 2)])
    doc.tab(["Camada", "q_s", "t_ult = π·D·q_s (kN/m)", "t_adm (kN/m)"], rows,
            f"Aderência por camada (FS_arrancamento = {br(p['FS_arrancamento'], 2)}).")
    par = m["paramento"]
    doc.lista([f"Tração na barra: {m['barra']['conta']}.",
               f"Cabeça (paramento): {par['conta_p']}; {par['conta_m']}; {par['conta_f']}; {par['conta_R']}."])
    for arq, leg in figs:
        if "_capacidade" in arq:
            doc.img(arq, leg, "elaborada pelo programa")
    # estabilidade global
    doc.h(2, f"{num}.3 Estabilidade global (cálculo manual)")
    cu, ci = lem.get("cunha"), lem.get("circulo")
    if cu:
        doc.p(f"**Cunha plana crítica**: sai na face em ({br(cu['xe'], 2)}; {br(cu['ye'], 2)}) com θ = "
              f"{br(cu['theta'], 1)}° e chega ao terreno em ({br(cu['xs'][0], 2)}; {br(cu['xs'][1], 2)}); comprimento "
              f"do plano l = {br(cu['lp'], 3)} m; peso W = {br(cu['W'], 1)} kN/m e sobrecarga Q = {br(cu['Q'], 1)} kN/m; "
              f"Σc'·l = {br(cu['cl'], 2)} kN/m; tan φ'_méd = {br(cu['tan_med'], 4)}; U = {br(cu['U'], 1)} kN/m.")
        _tab_grampos_sup(doc, cu, "Forças nos grampos que cruzam a cunha crítica.")
        doc.eq(rf"FS = \frac{{{_m(br(cu['cl'], 2))} + ({_m(br(cu['Wt'], 1))} \cos {_m(br(cu['theta'], 1))}° + "
               rf"{_m(br(cu['T_nor'], 1))} - {_m(br(cu['U'], 1))}) \cdot {_m(br(cu['tan_med'], 4))}}}"
               rf"{{{_m(br(cu['Wt'], 1))} \sin {_m(br(cu['theta'], 1))}° - {_m(br(cu['T_par'], 1))}}} = {_m(br(cu['FS'], 3))}")
        doc.p(f"Σ T_m·sen(θ + i) = {br(cu['T_nor'], 1)} kN/m e Σ T_m·cos(θ + i) = {br(cu['T_par'], 1)} kN/m.")
    if ci:
        doc.p(f"**Círculo crítico com grampos** (Bishop simplificado): centro ({br(ci['xc'], 3)}; {br(ci['yc'], 3)}) m, "
              f"R = {br(ci['R'], 3)} m; sai em x = {br(ci['x1'], 2)} m e entra em x = {br(ci['x2'], 2)} m; círculos válidos "
              f"{ci['validos']} de {ci['total']}. Momento dos grampos / R = {br(ci.get('MT', 0), 2)} kN/m. FS = "
              f"**{br(ci['FS'], 3)}**.")
        _tab_grampos_sup(doc, ci, "Forças nos grampos que cruzam o círculo crítico.")
        ff = forcas_fatias(item)
        if ff:
            doc.tab(["Fatia", "x (m)", "α (°)", "W+Q (kN/m)", "T_v (kN/m)", "u (kPa)", "m_α", "(W+Q)·sen α", "Resistência"],
                    [[str(k), br(f["x"], 2), br(f["alfa"], 1), br(f["W"], 1), br(f["Tv"], 1), br(f["u"], 1), br(f["ma"], 3),
                      br(f["T"], 1), br(f["S"], 1)] for k, f in enumerate(ff, 1)],
                    "Fatias do círculo crítico. Resistência = [c' b + (W + Q + T_v − u b) tan φ'] / m_α.")
            sT, sS = sum(f["T"] for f in ff), sum(f["S"] for f in ff)
            doc.eq(rf"FS = \frac{{{_m(br(sS, 1))}}}{{{_m(br(sT, 1))} - {_m(br(ci.get('MT', 0), 1))}}} = "
                   rf"{_m(br(sS / (sT - ci.get('MT', 0)), 3))}")
    cs, ccs = lem.get("cunha_sem"), lem.get("circulo_sem")
    doc.tab(["Superfície", "Sem grampos", "Com grampos"],
            [["Cunha plana", br((cs or {}).get("FS"), 3), br((cu or {}).get("FS"), 3)],
             ["Círculo (Bishop simplificado)", br((ccs or {}).get("FS"), 3), br((ci or {}).get("FS"), 3)]],
            f"FS global do cálculo manual = {br(m['FS'], 3)} ({(lem.get('critica') or {}).get('tipo', '')}); mínimo "
            f"{br(fs_min, 2)}: {_ok(m['FS'] and m['FS'] >= fs_min)}.")
    for a in lem.get("avisos") or []:
        doc.p("Aviso: " + a)
    for arq, leg in figs:
        if any(k in arq for k in ("_forcas", "_fatias")):
            doc.img(arq, leg, "elaborada pelo programa")
    # demais verificações
    doc.h(2, f"{num}.4 Deslizamento, paramento e deslocamento")
    de, pa, dl = m["deslizamento"], m["paramento"], m["deslocamento"]
    doc.lista([f"Deslizamento (camada da base: {de['camada_base']}): {de['conta']}.",
               f"Paramento: {pa['conta_T0']}; punção R_FP / FS = {br(pa['R_FP'], 1)} / {br(p['FS_paramento'], 2)} = "
               f"{br(pa['R_FP'] / p['FS_paramento'], 1)} kN; flexão R_FF / FS = {br(pa['R_FF'], 1)} / "
               f"{br(p['FS_paramento'], 2)} = {br(pa['R_FF'] / p['FS_paramento'], 1)} kN.",
               f"Deslocamento estimado: {dl['conta']}."])
    doc.tab(["Verificação", "Valor", "Limite", "Situação"],
            [["FS global (manual)", br(m["FS"], 3), f"≥ {br(fs_min, 2)}", _ok(m["FS"] and m["FS"] >= fs_min)],
             ["FS ao deslizamento", br(de["FS"], 2), f"≥ {br(p['FS_deslizamento'], 2)}",
              _ok(de["FS"] and de["FS"] >= p["FS_deslizamento"])],
             ["Punção do paramento", f"{br(pa['R_FP'] / p['FS_paramento'], 1)} kN", f"≥ T0 = {br(pa['T0'], 1)} kN", _ok(pa["ok_p"])],
             ["Flexão do paramento", f"{br(pa['R_FF'] / p['FS_paramento'], 1)} kN", f"≥ T0 = {br(pa['T0'], 1)} kN", _ok(pa["ok_f"])],
             ["Deslocamento horizontal estimado", f"{br(dl['dh_mm'], 1)} mm",
              f"≤ {br(p['u_max_mm'], 0)} mm" if p.get("u_max_mm") else "informativo",
              _ok(dl["dh_mm"] <= p["u_max_mm"]) if p.get("u_max_mm") else "—"]],
            "Verificações do cálculo manual.")
    # programa
    doc.h(2, f"{num}.5 Resultado do programa")
    if not res_prog:
        doc.p("Este arranjo não foi calculado no programa (só triagem).")
    for h in res_prog:
        v, res = h["v"], h["res"]
        doc.p(f"**{h['id']}** ({h.get('variante') or 'principal'}):")
        linhas = [["Fator de segurança global", br(v["FS"], 3) if v["FS"] else "—", f"≥ {br(fs_min, 2)}",
                   "ok" if v["FS"] and v["FS"] >= fs_min else "NÃO"]]
        if v.get("u_max_mm") is not None:
            linhas.append(["Deslocamento máximo do paramento", f"{br(v['u_max_mm'], 1)} mm",
                           f"≤ {br(p['u_max_mm'], 0)} mm" if p.get("u_max_mm") else "informativo",
                           "ok" if "deslocamento" not in v["motivos"] else "NÃO"])
        if res.get("N_max_kN") is not None:
            linhas.append(["Maior força axial nos grampos", f"{br(res['N_max_kN'], 1)} kN",
                           f"≤ R_T = {br(m['barra']['R_T'], 1)} kN", "ok" if res["N_max_kN"] <= m["barra"]["R_T"] * 1.0001 else "NÃO"])
        linhas += res.get("linhas_memoria") or []
        doc.tab(["Verificação", "Valor", "Limite", "Situação"], linhas)
        for a in v.get("avisos") or []:
            doc.p("Aviso: " + a)
        fp = figuras_caso(pasta, programa, h, p, log)
        if fp:
            doc.p(f"Modelo e resultados do caso {h['id']} no {({'plaxis': 'PLAXIS 2D', 'slide': 'Slide', 'geo5': 'GEO5 2024'}).get(programa, programa)}:")
            for arq, leg, fonte in fp:
                doc.img(arq, leg, fonte)
    for arq, leg in figs:
        if any(k in arq for k in ("_metodos", "_face", "_N.png", "_msf")):
            doc.img(arq, leg, "elaborada pelo programa com os resultados lidos do programa")
    # custo
    doc.h(2, f"{num}.6 Custo por metro de contenção")
    c = m["custo"]
    doc.tab(["Item", "Quantidade", "Unidade", "Preço (R$)", "Subtotal (R$/m)"],
            [[it[0], br(it[1], 2), it[2], br(it[3], 2), br(it[4], 2)] for it in c["itens"]] +
            [["**Total**", "", "", "", f"**{br(c['total'], 2)}**"]])


# ---------------------------------------------------------------------- documento
def _documento(p, rot, titulo, natureza):
    t = time.localtime()
    return DOC.Documento(titulo, f"Contenção em solo grampeado, {rot}",
                         meta={"empresa": p.get("empresa") or "", "autor": p.get("responsavel") or "",
                               "obra": p.get("obra") or "", "local": p.get("cidade") or "",
                               "data": f"{MESES[t.tm_mon - 1]} de {t.tm_year}", "natureza": natureza})


def gerar(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta, so_triagem, log=print,
          linhas_rank=None, nome_memoria="memoria"):
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    fs_min = der["FS_min"]
    doc = _documento(p, rot, f"Memória de cálculo: {p['nome']}",
                     f"Memória de cálculo de contenção em solo grampeado: arranjos estudados, verificação no {rot} e "
                     f"escolha do arranjo. Gerada em {time.strftime('%d/%m/%Y %H:%M')}.")
    unica = p.get("modo") == E.UNICA
    doc.h(1, "1. Objetivo e método")
    if unica:
        it = por_id[esc["arranjo_unico"]]
        doc.p(f"Verificar a contenção em solo grampeado de uma escavação de H = {br(p['H'])} m no arranjo montado pelo "
              f"usuário ({it['descricao']}), contra o FS mínimo de {br(fs_min, 2)}. Modo programa sem otimizador "
              "(arranjo único): sem correção e sem ranking.")
        doc.lista(["Cálculo manual: capacidades do grampo, cunhas planas e Bishop simplificado com os grampos, "
                   "deslizamento, paramento e deslocamento estimado (seção 4).",
                   f"{rot}: " + (motor.descricao_metodo if motor else "não usado nesta execução (só cálculo manual).")])
    else:
        doc.p(f"Estudar arranjos de grampos para uma escavação de H = {br(p['H'])} m e escolher o mais econômico, o "
              f"equilibrado e o mais conservador entre os que atendem ao FS mínimo de {br(fs_min, 2)} e às demais "
              f"verificações. Arranjos estudados: **{total}**; atendem no cálculo manual: "
              f"**{sum(1 for x in itens if x['manual']['ok'])}**; calculados no {rot}: "
              f"**{len({h['id_alt'] for h in analisadas})}**.")
        doc.lista(["Triagem: cada combinação de L/H, espaçamento, diâmetro da barra e inclinação é calculada à mão "
                   "(seção 4).",
                   "Seleção: fronteira de Pareto custo × FS; os escolhidos vão para o programa.",
                   f"{rot}: " + (motor.descricao_metodo if motor else "não usado nesta execução (só triagem)."),
                   "Os reprovados voltam corrigidos na rodada seguinte (grampos mais longos ou mais próximos).",
                   "Ranking entre os aprovados: mais econômico, mais conservador e equilibrado."])
    if p.get("obs"):
        doc.p("Observações do usuário: " + p["obs"])
    secao_entradas(doc, p, programa)
    secao_adotados(doc, adot, motor, p, der)
    secao_metodo(doc, p)
    if unica:
        doc.h(1, "5. Arranjo único")
        doc.p("Modo programa sem otimizador: não há triagem nem otimização; o único arranjo é o informado na seção 6.")
    else:
        secao_triagem(doc, p, itens, total, fs_min, figs.get("_geral") or [])
    tabela_analisadas(doc, analisadas, por_id, fs_min, motor, p)
    num = 7
    if not unica:
        if esc and "melhor_reprovada" not in esc:
            quadro_decisao(doc, num, esc, linhas_rank, por_id, analisadas, rot)
        else:
            doc.h(1, f"{num}. Nenhum arranjo aprovado")
            doc.p("Nenhum arranjo atendeu a todas as verificações. Amplie as listas da seção 8 (grampos mais longos, "
                  "mais próximos ou barras mais grossas) ou reveja os parâmetros. A seção seguinte mostra o reprovado "
                  "de maior margem.")
        num += 1
    mostradas = {}
    for chave in ORDEM_ESC:
        if chave not in esc or esc[chave] not in por_id:
            continue
        if esc[chave] in mostradas:
            doc.h(1, f"{num}. {NOMES_ESC[chave]}: {esc[chave]}")
            doc.p(f"É o mesmo arranjo da seção {mostradas[esc[chave]]}.")
            num += 1
            continue
        mostradas[esc[chave]] = num
        res_prog = [h for h in analisadas if h["id_alt"] == esc[chave]]
        passo_a_passo(doc, num, NOMES_ESC[chave], por_id[esc[chave]], p, fs_min, res_prog, figs.get(chave), pasta,
                      programa, log)
        num += 1
    doc.h(1, f"{num}. Limitações")
    doc.lista(["Os parâmetros do solo, o q_s e os preços são do usuário; a memória mostra de onde saiu cada número.",
               "As correlações de q_s com o N_SPT têm grande dispersão: confirme o q_s de projeto com ensaios de "
               "arrancamento antes da produção (NBR 16920-2).",
               "Análise em deformação plana, camadas horizontais e NA da seção 5 (hidrostático, sem fluxo). O solo "
               "grampeado pede drenagem do paramento.",
               "O cálculo manual testa cunhas planas e círculos; superfícies não circulares completas ficam para o "
               "programa. O deslocamento da triagem e do Slide é a estimativa empírica de LAZARTE et al. (2015).",
               "Itens marcados [conferir] dependem de tabelas da NBR 16920-2 e do manual da FHWA que não puderam ser "
               "lidas na íntegra.",
               "Não há viga de coroamento no topo do paramento, e o cálculo manual não usa o método da viga sobre "
               "apoio elástico: o paramento é verificado à punção e à flexão na cabeça de cada grampo.",
               "O custo é comparativo (quantidades por metro × preços informados); não substitui o orçamento."]
              + (motor.limitacoes if motor else []))
    doc.referencias(sorted(REFERENCIAS + REF_PROGRAMA.get(programa, []), key=lambda r: r.replace("*", "")))
    return _exportar(doc, pasta / nome_memoria, pasta, log)


def _exportar(doc, pm, pasta, log):
    pm.mkdir(parents=True, exist_ok=True)
    html = DOC.para_html(doc, pm / "memoria_de_calculo.html")
    arqs = {"html": html, "triagem": pasta / "triagem.csv"}
    try:
        tex = DOC.para_latex(doc, pm / "tex", "memoria_de_calculo")
        pdf, _ = DOC.para_pdf(tex, html, log)
        if pdf:
            destino = pm / "memoria_de_calculo.pdf"
            Path(pdf).replace(destino)
            arqs["pdf"] = destino
    except Exception as e:  # noqa: BLE001
        log(f"  PDF falhou: {e}")
    try:
        dx = DOC.para_docx(doc, pm / "memoria_de_calculo.docx", log)
        if dx:
            arqs["docx"] = dx
    except Exception as e:  # noqa: BLE001
        log(f"  Word falhou: {e}")
    return arqs


# ---------------------------------------------------------------------- memória simplificada
GRUPOS_SIMPLES = ("geometria", "solo", "agua", "grampos", "paramento", "variar", "criterios")
PRINTS_PRINCIPAIS = ("slide_tela_resultado_nao_circular", "slide_tela_resultado_circular", "plaxis_output_")


def gerar_simplificada(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta, log=print,
                       linhas_rank=None):
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    fs_min = der["FS_min"]
    unica = p.get("modo") == E.UNICA
    doc = _documento(p, rot, f"Memória de cálculo simplificada: {p['nome']}",
                     "Memória de cálculo simplificada (entradas, resultados, verificações principais, gráficos e "
                     "prints principais). O passo a passo completo está na memória completa. Gerada em "
                     f"{time.strftime('%d/%m/%Y %H:%M')}.")
    doc.h(1, "1. Resumo")
    if unica:
        it = por_id[esc["arranjo_unico"]]
        h = [x for x in analisadas if x["id_alt"] == it["alt"]["id"] and x.get("principal", True)]
        fs = h[0]["v"]["FS"] if h else it["manual"]["FS"]
        ok = (h[0]["v"]["aprovado"] if h else it["manual"]["ok"])
        doc.p(f"Escavação de H = {br(p['H'])} m em solo grampeado, arranjo montado pelo usuário: {it['descricao']}. FS "
              f"global = **{br(fs, 3)}** ({rot if h else 'cálculo manual'}) contra o mínimo de {br(fs_min, 2)}; todas "
              f"as verificações: **{'atende' if ok else 'NÃO atende'}**. Custo comparativo: R$ "
              f"{br(it['manual']['custo']['total'], 0)}/m.")
    else:
        doc.p(f"Escavação de H = {br(p['H'])} m em solo grampeado. {total} arranjos estudados à mão; "
              f"{len({h['id_alt'] for h in analisadas})} calculados no {rot}. FS mínimo = {br(fs_min, 2)}.")
        lin = {l["id_alt"]: l for l in linhas_rank or []}
        rows = []
        for k in ("mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
            if k in esc and esc[k] in por_id:
                i = esc[k]
                fsp = [h["v"]["FS"] for h in analisadas if h["id_alt"] == i and h.get("principal", True) and h["v"]["FS"]]
                rows.append([f"**{NOMES_ESC[k]}**", br(fsp[0], 3) if fsp else "—", br(por_id[i]["manual"]["FS"], 3),
                             br((lin.get(i) or {}).get("custo") or por_id[i]["manual"]["custo"]["total"], 0),
                             por_id[i]["descricao"]])
        doc.tab(["Escolha", f"FS ({rot})", "FS manual", "Custo (R$/m)", "Arranjo"], rows, "Arranjos escolhidos.")
    secao_entradas(doc, p, programa, GRUPOS_SIMPLES)
    doc.h(1, "3. Resultados")
    if analisadas:
        doc.tab(["Caso", "Custo (R$/m)", "FS manual", "FS programa", "Situação", "Arranjo"],
                [[h["id"], br(h["custo"], 0), br(h.get("FS_manual"), 3), br(h["v"]["FS"], 3) if h["v"]["FS"] else "—",
                  "aprovado" if h["v"]["aprovado"] else "reprovado", (por_id.get(h["id_alt"]) or {}).get("descricao", "")]
                 for h in sorted(analisadas, key=lambda h: h["custo"]) if h.get("principal", True)],
                f"Arranjos calculados no {rot}, por custo.")
    else:
        doc.tab(["Arranjo", "FS manual", "Custo (R$/m)", "Situação"],
                [[x["alt"]["id"], br(x["manual"]["FS"], 3), br(x["manual"]["custo"]["total"], 0),
                  "atende" if x["manual"]["ok"] else "não atende"]
                 for x in sorted(itens, key=lambda x: x["manual"]["custo"]["total"])], "Cálculo manual.")
    for arq, leg in figs.get("_geral") or []:
        doc.img(arq, leg)
    num = 4
    for chave in ORDEM_ESC:
        if chave not in esc or esc[chave] not in por_id:
            continue
        i = esc[chave]
        it = por_id[i]
        m = it["manual"]
        doc.h(1, f"{num}. {NOMES_ESC[chave]}: {i}")
        doc.p(it["descricao"] + ".")
        tab = [["FS global (manual, " + ((m["lem"].get("critica") or {}).get("tipo") or "") + ")", br(m["FS"], 3),
                f"≥ {br(fs_min, 2)}", _ok(m["FS"] and m["FS"] >= fs_min)],
               ["FS sem grampos (manual)", br(m["FS_sem"], 3), "—", "—"],
               ["FS ao deslizamento", br(m["deslizamento"]["FS"], 2), f"≥ {br(p['FS_deslizamento'], 2)}",
                _ok(m["deslizamento"]["FS"] and m["deslizamento"]["FS"] >= p["FS_deslizamento"])],
               ["Paramento: punção / flexão", f"{br(m['paramento']['R_FP'] / p['FS_paramento'], 1)} / "
                f"{br(m['paramento']['R_FF'] / p['FS_paramento'], 1)} kN", f"≥ T0 = {br(m['paramento']['T0'], 1)} kN",
                _ok(m["paramento"]["ok_p"] and m["paramento"]["ok_f"])],
               ["Deslocamento estimado", f"{br(m['deslocamento']['dh_mm'], 1)} mm", "informativo", "—"]]
        for h in [h for h in analisadas if h["id_alt"] == i]:
            v = h["v"]
            tab.append([f"FS global ({rot}; {h['res'].get('governa') or 'redução c-φ'})", br(v["FS"], 3) if v["FS"] else "—",
                        f"≥ {br(fs_min, 2)}", "ok" if v["FS"] and v["FS"] >= fs_min else "NÃO"])
            if v.get("u_max_mm") is not None:
                tab.append(["Deslocamento do paramento (programa)", f"{br(v['u_max_mm'], 1)} mm",
                            f"≤ {br(p['u_max_mm'], 0)} mm" if p.get("u_max_mm") else "informativo", "—"])
        tab.append(["Custo comparativo", f"R$ {br(m['custo']['total'], 0)}/m", "", ""])
        doc.tab(["Verificação", "Valor", "Limite", "Situação"], tab)
        for arq, leg in figs.get(chave) or []:
            if any(k in Path(arq).name for k in ("_secao", "_forcas", "_metodos", "_face")):
                doc.img(arq, leg)
        for h in [h for h in analisadas if h["id_alt"] == i]:
            for arq, leg, fonte in figuras_caso(pasta, programa, h, p, log):
                if any(k in Path(arq).name for k in PRINTS_PRINCIPAIS):
                    doc.img(arq, leg, fonte)
        num += 1
    doc.h(1, f"{num}. Observações")
    doc.lista(["Memória simplificada: o passo a passo completo (capacidades, superfícies com as forças nos grampos, "
               "deslizamento, paramento e custos) está na memória completa.",
               "Confirme o q_s com ensaios de arrancamento (NBR 16920-2); custo comparativo."]
              + (motor.limitacoes if motor else []))
    doc.referencias(sorted([REFERENCIAS[1], REFERENCIAS[7]] + REF_PROGRAMA.get(programa, [])[:1],
                           key=lambda r: r.replace("*", "")))
    return _exportar(doc, pasta / "memoria_simplificada", pasta, log)
