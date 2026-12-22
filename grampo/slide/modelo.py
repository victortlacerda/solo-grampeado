"""Monta o modelo do Slide 6.0 (.slim) de um arranjo de solo grampeado: geometria final da escavação, camadas, NA,
sobrecarga e os grampos como Soil Nail (anchor type 3: Tensile Capacity = R_T, Plate Capacity = R_F, Bond Strength
= t_adm por material ou único, Out-of-Plane Spacing = S_h). O tipo 3 foi confirmado no aslidew.exe do Slide 6.0:
o FS reage à Plate Capacity e à Bond Strength como um Soil Nail.

Geometria, células, NA, cargas, métodos e busca: módulo 03 do slide2-automacao (planilha_para_slim.py, v0.4,
validado no Slide). Cálculo pelo aslidew.exe (calcular_lote.py). Cada valor gravado é lido de volta e conferido
(registro.py). Mesmo formato já validado no Slide 6.0 real pelo app da cortina atirantada.
"""
from __future__ import annotations

import math

import importlib.util
import re
import sys
from pathlib import Path

from .. import entrada as E
from .. import geometria as G
from .. import lem
from .. import verificacoes as V
from .registro import ErroModelo, Registro

AQUI = Path(__file__).resolve().parent
BASE_SLIM = AQUI / "vazio.slim"


def _carregar(nome, arquivo):
    if nome in sys.modules:
        return sys.modules[nome]
    spec = importlib.util.spec_from_file_location(nome, AQUI / arquivo)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nome] = mod
    spec.loader.exec_module(mod)
    return mod


P = _carregar("s2_planilha_talude", "planilha_para_slim.py")
C = _carregar("s2_lote_talude", "calcular_lote.py")

CORES = ["#BCDEBB", "#FFCE9D", "#C0C0C0", "#C6D9F1", "#F2DCDB", "#E4DFEC", "#DDD9C3", "#FDE9D9"]
FA = {"ativa": 0, "passiva": 1}
METODOS = ["bishop", "janbu", "janbu_corrigido", "spencer", "gle", "fellenius", "corps1", "corps2", "lowe"]
METODOS_PEDIDOS = ["spencer", "gle/morgenstern-price", "bishop simplified", "janbu simplified", "janbu corrected"]
METODOS_RIGOROSOS = ["spencer", "gle/morgenstern-price"]
BUSCAS = {
    "circular": {"tipo": "circular", "metodo": "grid", "bloco": "grid search"},
    "nao_circular": {"tipo": "nao_circular", "metodo": "path", "otimizar": True, "bloco": "path search"},
}


def montar_caso(p, item, ident):
    g = item.get("geo") or G.caso(p, item["alt"])
    cams = [dict(c, slot=k + 1, cor=CORES[k % len(CORES)]) for k, c in enumerate(g["camadas"])]
    t_adm, barra, par = V.capacidades(p, g["alt"])
    por_mat = p.get("slide_aderencia", "").startswith("por material")
    bs_mat = {c["slot"]: round(t_adm[c["i"]], 3) for c in cams}
    nail = {"fa": p.get("slide_forca", "ativa"), "sp": g["alt"]["Sh"], "cap": round(barra["R_T"], 2),
            "pc": round(par["R_F"], 2), "bs": round(min(bs_mat.values()), 3), "bs_mat": bs_mat if por_mat else None}
    return {"id": ident, "descricao": item.get("descricao", ""), "H": g["H"], "xc": g["xc"], "contorno": g["contorno"],
            "terreno": g["terreno"], "camadas": cams, "nivel_agua": g["nivel_agua"], "sobrecarga": g["sobrecarga"],
            "gamma_w": g["gamma_w"], "prof_min": E.prof_minima(p)[0], "fatias": int(p["fatias"]), "raios": int(p["raios"]),
            "grelha": lem.grelha(p, g), "grampos": [{"nome": x["nome"], "p1": x["cabeca"], "p2": x["ponta"]}
                                                    for x in g["grampos"]], "nail": nail}


def regioes(caso):
    g = {"contorno": caso["contorno"], "terreno": caso["terreno"], "camadas": caso["camadas"], "xc": caso["xc"]}
    return [{"material": r["material"], "aneis": {0: r["pts"]}} for r in G.regioes(g)]


def materiais(caso):
    return {c["chave"]: {"slot": c["slot"], "c": c["c"], "phi": c["phi"], "gamma": c["gamma"],
                         "gamma_sat": c["gamma_sat"], "cor": c["cor"], "nome": c["nome"]} for c in caso["camadas"]}


def _na_indices(geo, pontos, caso, reg):
    idx = []
    for p in pontos:
        k = P.chave(p)
        if k in geo["vertices"]:
            idx.append(geo["vertices"].index(k) + 1)
        else:
            geo["vertices"].append(k)
            idx.append(len(geo["vertices"]))
    xs = [geo["vertices"][i - 1][0] for i in (idx[0], idx[-1])]
    if abs(xs[0] - caso["contorno"][0]) > 1e-6 or abs(xs[1] - caso["contorno"][2]) > 1e-6:
        reg.erro("o NA não começa e termina nas bordas do modelo")
    return idx


def _cargas(caso):
    """Distributed Load vertical sobre o terreno de x1 a x2, cortada nos vértices do terreno (vale também com o
    talude acima da crista)."""
    sob = caso["sobrecarga"]
    if not sob:
        return [], []
    ter = caso["terreno"]
    xs = [sob["x1"]] + sorted(x for x, _ in ter if sob["x1"] + 1e-9 < x < sob["x2"] - 1e-9) + [sob["x2"]]
    yt = lambda x: G.y_topo(ter, x)
    # o ângulo da Distributed Load do Slide é medido a partir do trecho (270° = normal ao trecho); para a carga ficar
    # vertical num trecho inclinado de β, vale 270° + β (conferido no Slide real pela cortina em balanço, 22/12/2026)
    forcas = []
    for a, b in zip(xs, xs[1:]):
        ya, yb = round(yt(a), 6), round(yt(b), 6)
        forcas.append({"tipo": 0, "x1": a, "y1": ya, "x2": b, "y2": yb, "q": sob["q"],
                       "ang": round((270.0 + math.degrees(math.atan2(yb - ya, b - a))) % 360, 6)})
    return forcas, [{"ini": 0, "fim": len(forcas) - 1, "q": sob["q"]}]


def linha_tipo(n, nl):
    f = P.fmt
    return (f"  anchor{n} = type: 3 fa: {FA[nl['fa']]} sp: {f(nl['sp'])} cap: {f(nl['cap'])} pc: {f(nl['pc'])} "
            f"bst: {1 if nl.get('bs_mat') else 0} bs: {f(nl['bs'])}")


def linha_suporte(i, p1, p2):
    f = P.fmt
    return (f"  {i} x1: {f(p1[0])} y1: {f(p1[1])} x2: {f(p2[0])} y2: {f(p2[1])}  material: anchor1 "
            f"group_id: -1 index_in_group: -1")


def ler_suportes(sli):
    tipos, sups = {}, []
    for ln in C._bloco(sli, "anchor types").splitlines():
        m = re.match(r"\s*anchor(\d+) = (.*)$", ln)
        if m:
            tipos[int(m.group(1))] = {k: float(v) for k, v in re.findall(r"(\w+): (\S+)", m.group(2))}
    for ln in C._bloco(sli, "anchors").splitlines():
        m = re.match(r"\s*(\d+) x1: (\S+) y1: (\S+) x2: (\S+) y2: (\S+)\s+material: anchor(\d+)", ln)
        if m:
            sups.append({"p1": (float(m.group(2)), float(m.group(3))), "p2": (float(m.group(4)), float(m.group(5))),
                         "tipo": int(m.group(6))})
    bonds = {}
    mb = re.search(r"(?ms)^bond strengths:\n(.*?)(?=^\S)", sli)
    if mb:
        atual = None
        for ln in mb.group(1).splitlines():
            m1 = re.match(r"\s*anchor(\d+):", ln)
            m2 = re.match(r"\s*soil(\d+) = (\S+)", ln)
            if m1:
                atual = int(m1.group(1))
                bonds[atual] = {}
            elif m2 and atual:
                bonds[atual][int(m2.group(1))] = float(m2.group(2))
    return tipos, sups, bonds


def _grampos(sli, caso, reg):
    nl = caso["nail"]
    sli = re.sub(r"(?m)^  anchor1 = type:.*$", linha_tipo(1, nl), sli, count=1)
    sli = re.sub(r"(?ms)^bond strengths:\n.*?(?=^tension crack properties:)", "", sli)
    if nl.get("bs_mat"):
        bl = "  anchor1:\n" + "\n".join(f"    soil{k} = {P.fmt(v)}" for k, v in sorted(nl["bs_mat"].items()))
        sli, nb = re.subn(r"(?m)^tension crack properties:", lambda m: "bond strengths:\n" + bl
                          + "\n\ntension crack properties:", sli, count=1)
        if nb != 1:
            raise ErroModelo("modelo-base sem 'tension crack properties' para pôr a aderência por material")
    gs = caso["grampos"]
    bloco = "anchors:\n" + "\n".join(linha_suporte(i, s["p1"], s["p2"]) for i, s in enumerate(gs, 1))
    sli = P.trocar_secao(sli, "anchors", bloco, "back analysis of support")
    sli = re.sub(r"(?m)^  Support (\d+)(    red:)",
                 lambda m: f"  {gs[int(m.group(1)) - 1]['nome']}{m.group(2)}" if int(m.group(1)) <= len(gs)
                 else m.group(0), sli)
    tipos, lidos, bonds = ler_suportes(sli)
    reg.conferir("número de grampos (Soil Nail)", len(gs), len(lidos))
    for s, l in zip(gs, lidos):
        reg.conferir(f"{s['nome']}: cabeça e ponta", [*s["p1"], *s["p2"]], [*l["p1"], *l["p2"]])
    t = tipos.get(1, {})
    esperado = {"type": 3, "fa": FA[nl["fa"]], "sp": nl["sp"], "cap": nl["cap"], "pc": nl["pc"], "bs": nl["bs"],
                "bst": 1 if nl.get("bs_mat") else 0}
    reg.conferir("Soil Nail: Force Application, Out-of-Plane Spacing, Tensile Capacity, Plate Capacity, Bond Strength",
                 esperado, {k: t.get(k) for k in esperado})
    if nl.get("bs_mat"):
        reg.conferir("Soil Nail: Bond Strength por material (kN/m)", nl["bs_mat"], bonds.get(1))
    return sli


def _sat(sli, mats, reg):
    """Saturated Unit Weight (peso abaixo do NA) em cada material: 'uwbwt: γsat' logo depois de 'uw:' (token lido pelo
    aslidew.exe do Slide 6.0; conferido variando γsat e vendo o FS mudar)."""
    def troca(m):
        k = int(m.group(1))
        mt = next((x for x in mats.values() if x["slot"] == k), None)
        if not mt:
            return m.group(0)
        linha = re.sub(r"\s*uwbwt: \S+", "", m.group(0))
        return linha.replace(f"uw: {P.fmt(mt['gamma'])}", f"uw: {P.fmt(mt['gamma'])} uwbwt: {P.fmt(mt['gamma_sat'])}", 1)
    return re.sub(r"(?m)^  soil(\d+) = type:.*$", troca, sli)


def gerar(caso, busca_nome, destino, reg: Registro | None = None, sat=True):
    reg = reg or Registro(caso["id"])
    busca = BUSCAS[busca_nome]
    regs = regioes(caso)
    if caso["nivel_agua"]:
        for p in (caso["nivel_agua"][0], caso["nivel_agua"][-1]):
            P.inserir_ponto_nos_aneis(regs, p)
    mats = materiais(caso)
    sec = {"regioes": {k: r for k, r in enumerate(regs, 1)}, "na": [], "cargas": [], "cota_real": None}
    geo = reg.tentar("geometria (slide2-automacao montar_secao)",
                     lambda: P.montar_secao(sec, {k: dict(v) for k, v in mats.items()}, "right to left"))
    for a in geo["avisos"]:
        reg.aviso(a)
    geo["na"] = _na_indices(geo, caso["nivel_agua"], caso, reg) if caso["nivel_agua"] else []
    geo["forcas"], geo["grupos"] = _cargas(caso)
    g = caso["grelha"]
    geo["grelha"] = (g[0], g[1], g[2], g[3], int(g[4]), int(g[5])) if busca["metodo"] == "grid" else None
    base_sli = C.membros(BASE_SLIM)[".sli"]
    sli = reg.tentar("gerar_sli (slide2-automacao)",
                     lambda: P.gerar_sli(base_sli, geo, mats, METODOS, {"tipo": busca["tipo"], "metodo": busca["metodo"]}))
    # γw, fatias e raios
    sli = reg.definir(sli, "Unit Weight of Water (gammaw)", r"(?m)(^\s*gammaw: )\S+()", P.fmt(caso["gamma_w"]),
                      ler=lambda t: re.search(r"(?m)^\s*gammaw: (\S+)", t).group(1))
    for bl in ("noncircular analysis", "circular analysis"):
        sli = reg.definir(sli, f"{bl}: slices", rf"(?m)(^{bl}:\n  slices: )\d+()", str(caso["fatias"]),
                          ler=lambda t, bl=bl: re.search(rf"(?m)^{bl}:\n  slices: (\d+)", t).group(1))
    sli = reg.definir(sli, "grid search: rinc (Radius Increment)", r"(?m)(^grid search:\n  rinc: )\d+()",
                      str(caso["raios"]), ler=lambda t: re.search(r"(?m)^grid search:\n  rinc: (\d+)", t).group(1))
    if sat:
        sli = _sat(sli, mats, reg)
    # profundidade mínima (Minimum Depth) no bloco da busca
    bloco = busca["bloco"]
    if caso["prof_min"] > 0:
        sli, n = re.subn(rf"(?m)^({re.escape(bloco)}:\n  [^\n]*\n)",
                         lambda m: m.group(1) + f"  depth: {P.fmt(caso['prof_min'])}\n", sli, count=1)
        if n != 1:
            raise ErroModelo(f"bloco '{bloco}' não encontrado para a profundidade mínima")
        lido = re.search(rf"(?m)^{re.escape(bloco)}:\n(?:  .*\n)*?  depth: (\S+)", sli)
        reg.conferir(f"{bloco}: Minimum Depth (m)", caso["prof_min"], float(lido.group(1)) if lido else None)
    if busca.get("otimizar"):
        sli = reg.definir(sli, "path search: optimize", r"(?m)(^path search:\n(?:  .*\n)*?  optimize: )\d+(\n)", 1,
                          ler=lambda t: int(re.search(r"(?m)^path search:\n(?:  .*\n)*?  optimize: (\d+)", t).group(1)))
    sli = _grampos(sli, caso, reg)
    # leitura de volta
    modelo = C.ler_modelo(sli)
    reg.conferir("direção", "right to left", modelo["direcao"])
    reg.conferir("busca: mode", 0 if busca["tipo"] == "circular" else 1, modelo["modo"])
    codigo = dict((k, c) for k, _, c in P.BUSCAS[busca["tipo"]])[busca["metodo"]]
    reg.conferir("busca: código", codigo, modelo["busca"])
    if geo["grelha"]:
        gl = geo["grelha"]
        reg.conferir("grelha de centros", (min(gl[0], gl[2]), min(gl[1], gl[3]), max(gl[0], gl[2]), max(gl[1], gl[3]),
                                           gl[4], gl[5]), modelo["grelhas"][0] if modelo["grelhas"] else None)
    mask = sum(v for k, _, v in P.METODOS if k in METODOS)
    reg.conferir("métodos (máscara)", mask, int(C._campo(sli, "methods")))
    for k, m in mats.items():
        lin = re.search(rf"(?m)^  soil{m['slot']} = .*$", sli).group(0)
        lido = {c: float(re.search(rf"\b{c}:\s*(\S+)", lin).group(1)) for c in ("c", "phi", "uw")}
        reg.conferir(f"material {m['nome']}", {"c": m["c"], "phi": m["phi"], "uw": m["gamma"]}, lido)
        if sat:
            uwb = re.search(r"\buwbwt:\s*(\S+)", lin)
            reg.conferir(f"material {m['nome']}: Saturated Unit Weight", m["gamma_sat"], float(uwb.group(1)) if uwb else None)
    lidos = {P.chave(q) for q in modelo["terreno"]}
    reg.conferir("terreno: pontos do perfil presentes no Slope", [True] * len(caso["terreno"]),
                 [P.chave(q) in lidos for q in caso["terreno"]])
    if caso["nivel_agua"]:
        reg.conferir("NA (nº de pontos)", len(caso["nivel_agua"]), len(modelo["na"]))
    if caso["sobrecarga"]:
        q_lido = [float(x) for x in re.findall(r"(?m)^\s*\d+ type: 0 .*? load: (\S+)", C._bloco(sli, "forces"))]
        reg.conferir("sobrecarga (kPa por trecho)", [caso["sobrecarga"]["q"]] * len(geo["forcas"]), q_lido)
        xy = [tuple(round(float(v), 4) for v in m) for m in
              re.findall(r"(?m)^\s*\d+ type: 0 x1: (\S+) y1: (\S+) x2: (\S+) y2: (\S+)", C._bloco(sli, "forces"))]
        reg.conferir("sobrecarga: trechos sobre o terreno atrás da crista (x1, y1, x2, y2)",
                     [tuple(round(fz[k], 4) for k in ("x1", "y1", "x2", "y2")) for fz in geo["forcas"]], xy)
        for fz in geo["forcas"]:
            if fz["x1"] < caso["xc"] - 1e-6 or abs(fz["y1"] - G.y_topo(caso["terreno"], fz["x1"])) > 1e-6:
                reg.erro(f"sobrecarga fora do terreno atrás da crista: {fz}")
    if reg.info["erros"]:
        raise ErroModelo("leitura de volta não confere: " + "; ".join(reg.info["erros"][:5]))
    P.gravar_slim(BASE_SLIM, Path(destino), sli)
    reg.info["aplicado"]["arquivo"] = str(destino)
    return reg
