"""Croquis e gráficos do solo grampeado (PNG com matplotlib, estilo de estilo_fig.py).

Por arranjo escolhido:
  - seção em escala: camadas, NA, sobrecarga, face, paramento, grampos, cunha e círculo críticos do cálculo
    manual e a superfície que governa no programa;
  - forças nos grampos na superfície crítica (manual e, no PLAXIS, N máximo), com R_T e o modo que governa;
  - diagrama de capacidade ao longo do grampo (frente: R_F + B(t); atrás: B(L) − B(t); tração: R_T);
  - forças nas fatias do Bishop (com grampos);
  - FS por método e por busca no Slide; PLAXIS: deslocamento da face, N nos grampos e curva ΣMsf.
Gerais: FS × L/H, × S, × d, × i (triagem e programa) e custo × FS com a fronteira de Pareto.
"""
from __future__ import annotations

import math
from pathlib import Path

from . import estilo_fig as EF
from .entrada import br


def _salvar(fig, arq):
    fig.tight_layout()
    fig.savefig(arq, dpi=170)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return str(arq)


# ---------------------------------------------------------------------- seção
def secao(p, item, res, arq, titulo=""):
    plt = EF.plt()
    from matplotlib.patches import Polygon as Poly
    from . import geometria as G
    g = item["geo"]
    xmin, ymin, xmax, ymax = g["contorno"]
    H = g["H"]
    x0, x1 = max(xmin, -0.8 * H), min(xmax, g["x_ponta"] + 0.8 * H)
    y0 = max(ymin, -1.7 * H)
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for r in G.regioes(g):
        k = int(r["material"][1:]) - 1
        ax.add_patch(Poly(r["pts"], closed=True, facecolor=EF.CORES_CAMADAS[k % len(EF.CORES_CAMADAS)],
                          edgecolor=EF.CINZA, lw=0.4))
    for c in g["camadas"]:
        yt = min(c["y_topo"], 0)
        if yt > y0:
            ax.text(x1 - 0.3, yt - 0.25, c["nome"], ha="right", va="top", fontsize=7)
    tx, ty = zip(*g["terreno"])
    ax.plot(tx, ty, color=EF.PRETO, lw=1.2)
    (xa, ya), (xb, yb) = (0.0, -H), (g["xc"], 0.0)
    ax.plot([xa, xb], [ya, yb], color=EF.CINZA_ESC, lw=3.0, solid_capstyle="butt", label="paramento")
    if g["nivel_agua"]:
        nx, ny = zip(*g["nivel_agua"])
        ax.plot(nx, ny, color=EF.AZUL, lw=1.2, ls="--", label="NA")
    sob = g["sobrecarga"]
    if sob:
        for xq in [sob["x1"] + (sob["x2"] - sob["x1"]) * i / 8 for i in range(9)]:
            if xq <= x1:
                yq = G.y_terreno(g, xq)
                ax.annotate("", xy=(xq, yq), xytext=(xq, yq + 0.08 * H),
                            arrowprops=dict(arrowstyle="->", color=EF.VERMELHO, lw=0.8))
        ax.text(min((sob["x1"] + sob["x2"]) / 2, x1 - 1.5), G.y_terreno(g, sob["x1"]) + 0.1 * H,
                f"q = {br(sob['q'], 0)} kPa", ha="center", fontsize=8, color=EF.VERMELHO)
    m = item["manual"]["lem"]
    forcas = {}
    crit = m.get("critica") or {}
    for gg in crit.get("grampos") or []:
        forcas[gg["nome"]] = gg
    for gr in g["grampos"]:
        (cx, cy), (px, py) = gr["cabeca"], gr["ponta"]
        ax.plot([cx, px], [cy, py], color=EF.ROSA, lw=1.6)
        ax.plot([cx], [cy], "s", color=EF.CINZA_ESC, ms=4)
        f = forcas.get(gr["nome"])
        txt = gr["nome"] + (f": {br(f['T'], 1)} kN" if f else "")
        ax.text(px + 0.15, py, txt, fontsize=6.5, va="center", color=EF.ROSA)
        if f:
            ax.plot([f["x"]], [f["y"]], "o", color=EF.ROSA, ms=3, mfc="white")
    cu = m.get("cunha")
    if cu:
        ax.plot([cu["xe"], cu["xs"][0]], [cu["ye"], cu["xs"][1]], color=EF.VERMELHO, lw=1.4,
                label=f"cunha plana (manual): θ = {br(cu['theta'], 1)}°, FS = {br(cu['FS'], 3)}")
    ci = m.get("circulo")
    if ci and ci.get("superficie"):
        sx, sy = zip(*ci["superficie"])
        ax.plot(sx, sy, color=EF.VERDE, lw=1.4, label=f"Bishop com grampos (manual): FS = {br(ci['FS'], 3)}")
    for k, h in enumerate(res or []):
        s = h["res"].get("superficie")
        if s:
            sx, sy = zip(*s)
            ax.plot(sx, sy, color=EF.CORES[(k + 3) % len(EF.CORES)], lw=1.6,
                    label=f"{h.get('variante') or 'programa'}: {h['res'].get('governa', '')} FS = {br(h['v']['FS'], 3)}")
    ax.annotate("", xy=(-0.5, -H), xytext=(-0.5, 0), arrowprops=dict(arrowstyle="<->", lw=0.6))
    ax.text(-0.7, -H / 2, f"H = {br(H, 1)} m", rotation=90, ha="right", va="center", fontsize=8)
    a = g["alt"]
    ax.text(-0.3, -H - 0.35, f"L = {br(a['L'], 2)} m · S_v' = {br(g['linhas']['Sv_real'], 2)} m · "
            f"S_h = {br(a['Sh'], 2)} m · φ{a['d']:g} mm · i = {br(a['i'], 0)}°", fontsize=7, va="top", ha="right")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, max(ymax, 0) + 0.25 * H)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(True)
    ax.legend(loc="lower right", fontsize=6.5)
    ax.set_title(titulo, fontsize=8.5)
    return _salvar(fig, arq)


# ---------------------------------------------------------------------- grampos
def grafico_forcas(item, res, arq):
    """Força em cada grampo na superfície crítica (manual) e N máximo do PLAXIS, com R_T."""
    plt = EF.plt()
    man = item["manual"]
    crit = man["lem"].get("critica") or {}
    nomes = [g["nome"] for g in item["geo"]["grampos"]]
    T = {g["nome"]: g for g in crit.get("grampos") or []}
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    xs = list(range(len(nomes)))
    cores = {"arrancamento": EF.CORES[0], "tração": EF.CORES[1], "frente (cabeça + aderência)": EF.CORES[2]}
    usados = set()
    for k, n in enumerate(nomes):
        f = T.get(n)
        if not f:
            continue
        lab = f["modo"] if f["modo"] not in usados else None
        usados.add(f["modo"])
        ax.bar(k - 0.18, f["T"], width=0.36, color=cores.get(f["modo"], EF.CINZA), label=lab)
        ax.text(k - 0.18, f["T"], br(f["T"], 1), ha="center", va="bottom", fontsize=6.5)
    for h in res or []:
        Nk = h["res"].get("N_grampos")
        if Nk:
            ax.bar([k + 0.18 for k in xs], [Nk.get(n, 0) for n in nomes], width=0.36, color=EF.CORES[4],
                   label=f"N máx no PLAXIS ({h.get('variante')})")
            break
    ax.axhline(man["barra"]["R_T"], color=EF.VERMELHO, ls="--", lw=1, label=f"R_T = {br(man['barra']['R_T'], 1)} kN")
    ax.axhline(man["paramento"]["T0"], color=EF.CINZA_ESC, ls=":", lw=1, label=f"T0 = {br(man['paramento']['T0'], 1)} kN")
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{n}\nz = {br(g['z'], 2)} m" for n, g in zip(nomes, item["geo"]["grampos"])], fontsize=7)
    ax.set_ylabel("força por grampo (kN)")
    ax.grid(True, axis="y")
    ax.legend(fontsize=6.5)
    ax.set_title(f"Forças nos grampos na superfície crítica do cálculo manual ({crit.get('tipo', '')}, "
                 f"FS = {br(crit.get('FS'), 3)})", fontsize=8.5)
    return _salvar(fig, arq)


def diagrama_capacidade(item, arq):
    """Diagrama de capacidade do grampo (LAZARTE et al., 2015): ao longo de t, a força máxima que o grampo leva
    se a superfície cruzar ali = mín(R_F + B(t); R_T; B(L) − B(t))."""
    plt = EF.plt()
    import numpy as np
    from . import lem
    from . import verificacoes as V
    g = item["geo"]
    a = g["alt"]
    t_adm, barra, par = V.capacidades_de(item) if hasattr(V, "capacidades_de") else V.capacidades(item["_p"], a)
    gro = lem.Grampos(g, t_adm, barra["R_T"], par["R_F"], a["Sh"])
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for k, gr in enumerate(gro.lista):
        ts = np.linspace(0, gr["L"], 120)
        fr = [par["R_F"] + gro.B(gr, t) for t in ts]
        at = [gr["B"][-1] - gro.B(gr, t) for t in ts]
        cap = [min(f, barra["R_T"], b) for f, b in zip(fr, at)]
        ax.plot(ts, cap, color=EF.CORES[k % len(EF.CORES)], lw=1.3, ls=EF.LINHAS[k % 6], label=gr["nome"])
    ax.axhline(barra["R_T"], color=EF.VERMELHO, ls="--", lw=1, label=f"R_T = {br(barra['R_T'], 1)} kN")
    ax.axhline(par["R_F"], color=EF.CINZA_ESC, ls=":", lw=1, label=f"R_F = {br(par['R_F'], 1)} kN")
    ax.set_xlabel("distância da cabeça t (m)")
    ax.set_ylabel("capacidade (kN por grampo)")
    ax.grid(True)
    ax.legend(fontsize=6.5, ncol=2)
    ax.set_title("Diagrama de capacidade dos grampos: mín(R_F + B(t); R_T; B(L) − B(t))", fontsize=8.5)
    return _salvar(fig, arq)


# ---------------------------------------------------------------------- fatias
def forcas_fatias(item):
    m = item["manual"]["lem"].get("circulo")
    if not m or not m.get("fatias"):
        return []
    f, FS = m["fatias"], m["FS"]
    out = []
    for i in range(len(f["x"])):
        b = f["b"]
        W, Q, u, c, tp, a, Tv = (f[k][i] for k in ("W", "Q", "u", "c", "tphi", "alfa", "Tv"))
        ma = math.cos(a) + math.sin(a) * tp / FS
        S = (c * b + max(W + Q + Tv - u * b, 0) * tp) / ma
        N_ef = (W + Q + Tv - u * b - c * b * math.tan(a) / FS) / ma
        lb = b / math.cos(a)
        out.append({"x": f["x"][i], "b": b, "W": W + Q, "T": (W + Q) * math.sin(a), "S": S, "u": u,
                    "alfa": math.degrees(a), "sigma_ef": N_ef / lb, "N_ef": N_ef, "ma": ma, "Tv": Tv})
    return out


def grafico_fatias(item, arq):
    plt = EF.plt()
    ff = forcas_fatias(item)
    if not ff:
        return None
    x = [f["x"] for f in ff]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 6.2), sharex=True)
    w = ff[0]["b"] * 0.8
    a1.bar(x, [f["W"] for f in ff], width=w, color=EF.CINZA_CL, edgecolor=EF.CINZA, label="peso W (+ sobrecarga)")
    a1.plot(x, [f["T"] for f in ff], color=EF.VERMELHO, marker="o", ms=3, label="força que instabiliza W·sen α")
    a1.plot(x, [f["S"] for f in ff], color=EF.VERDE, marker="s", ms=3, label="resistência do solo /mα")
    if any(f["Tv"] for f in ff):
        a1.bar(x, [f["Tv"] for f in ff], width=w * 0.5, color=EF.ROSA, label="componente vertical dos grampos")
    a1.axhline(0, color=EF.PRETO, lw=0.6)
    a1.set_ylabel("força por fatia (kN/m)")
    a1.legend(fontsize=7)
    a1.grid(True)
    m = item["manual"]["lem"]["circulo"]
    a1.set_title(f"Fatias do círculo crítico com grampos (Bishop simplificado, FS = {br(m['FS'], 3)}; momento dos "
                 f"grampos / R = {br(m.get('MT', 0), 1)} kN/m)", fontsize=8)
    a2.plot(x, [f["u"] for f in ff], color=EF.AZUL, marker="v", ms=3, label="poropressão u")
    a2.plot(x, [f["sigma_ef"] for f in ff], color=EF.CORES[3], marker="^", ms=3, label="tensão normal efetiva σ'")
    a2.set_ylabel("kPa")
    a2.set_xlabel("x da fatia (m)")
    a2.grid(True)
    ax3 = a2.twinx()
    ax3.plot(x, [f["alfa"] for f in ff], color=EF.CINZA, ls=":", label="inclinação da base α")
    ax3.set_ylabel("α (°)")
    h1, l1 = a2.get_legend_handles_labels()
    h2, l2 = ax3.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=7)
    return _salvar(fig, arq)


# ---------------------------------------------------------------------- programa
def grafico_metodos(h, arq):
    plt = EF.plt()
    linhas = list(h["res"].get("fs_metodos", []))
    if not linhas:
        return None
    buscas = sorted({l[0] for l in linhas})
    metodos = list(dict.fromkeys(l[1] for l in linhas))
    fig, ax = plt.subplots(figsize=(8, 3.8))
    larg = 0.8 / len(buscas)
    for k, bu in enumerate(buscas):
        d = {l[1]: l[2] for l in linhas if l[0] == bu}
        xs = [i + k * larg for i, m in enumerate(metodos) if m in d]
        ax.bar(xs, [d[m] for m in metodos if m in d], width=larg, label=f"busca {bu}", color=EF.CORES[k])
    ax.axhline(h["fs_min"], color=EF.VERMELHO, ls="--", lw=1, label=f"FS mínimo = {br(h['fs_min'], 2)}")
    ax.set_xticks([i + larg * (len(buscas) - 1) / 2 for i in range(len(metodos))])
    ax.set_xticklabels(metodos, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("FS")
    lo = min(l[2] for l in linhas)
    ax.set_ylim(max(0, min(lo, h["fs_min"]) - 0.2), None)
    ax.grid(True, axis="y")
    ax.legend(fontsize=7)
    ax.set_title("FS por método de equilíbrio limite (Slide)", fontsize=9)
    return _salvar(fig, arq)


def graficos_plaxis(h, arq_base):
    plt = EF.plt()
    out = []
    r = h["res"]
    c = r.get("curva")
    if c:
        fig, ax = plt.subplots(figsize=(4.5, 4.5))
        ax.plot(c["ux_mm"], c["y"], color=EF.CORES[0], marker="o", ms=2, label="u_x")
        if c.get("utot_mm"):
            ax.plot(c["utot_mm"], c["y"], color=EF.CORES[1], ls="--", label="|u|")
        ax.set_xlabel("deslocamento do paramento (mm)")
        ax.set_ylabel("cota y (m)")
        ax.grid(True)
        ax.legend(fontsize=7)
        ax.set_title(f"Paramento na escavação final ({h.get('variante')})", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_face.png"), "Deslocamento do paramento na última fase de escavação (PLAXIS 2D)."))
    ng = r.get("N_ao_longo") or {}
    if ng:
        fig, ax = plt.subplots(figsize=(7, 3.8))
        for k, (nome, (ts, Ns)) in enumerate(sorted(ng.items())):
            ax.plot(ts, Ns, color=EF.CORES[k % len(EF.CORES)], ls=EF.LINHAS[k % 6], label=nome)
        ax.set_xlabel("distância da cabeça (m)")
        ax.set_ylabel("N (kN por grampo)")
        ax.grid(True)
        ax.legend(fontsize=7)
        ax.set_title("Força axial ao longo dos grampos (PLAXIS 2D, escavação final)", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_N.png"), "Força axial ao longo dos grampos (PLAXIS 2D)."))
    cm = r.get("curva_msf")
    if cm and cm.get("msf"):
        fig, ax = plt.subplots(figsize=(5.5, 3.5))
        ax.plot(cm["u_mm"], cm["msf"], color=EF.CORES[1], marker=".")
        ax.axhline(h["fs_min"], color=EF.VERMELHO, ls="--", lw=1, label="FS mínimo")
        ax.set_xlabel("|u| no ponto de controle (mm)")
        ax.set_ylabel("ΣMsf")
        ax.grid(True)
        ax.legend(fontsize=7)
        ax.set_title("Curva ΣMsf × deslocamento (Safety)", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_msf.png"), "Curva ΣMsf × deslocamento da fase Safety (PLAXIS 2D)."))
    return out


def figuras_alternativa(p, fs_min, item, res, pasta, prefixo="alt"):
    pasta = Path(pasta)
    out = []
    pr = [h for h in res if h.get("principal", True)] or res
    out.append((secao(p, item, pr, pasta / f"{prefixo}_secao.png", item["descricao"]),
                "Seção em escala: camadas, sobrecarga, paramento, grampos e superfícies críticas (as forças nos "
                "grampos são as da superfície crítica do cálculo manual)."))
    from . import vista3d
    out.append((vista3d.figura(vista3d.do_caso(item["geo"]), pasta / f"{prefixo}_3d.png"),
                f"Vista 3D do arranjo: trecho com 5 colunas de grampos fora do plano (S_h = {br(item['alt']['Sh'], 2)} m), "
                "paramento em cinza com as cabeças e grampos dentro do solo."))
    out.append((grafico_forcas(item, res, pasta / f"{prefixo}_forcas.png"),
                "Forças nos grampos na superfície crítica e modo de ruptura que governa cada uma."))
    item = dict(item, _p=p)
    out.append((diagrama_capacidade(item, pasta / f"{prefixo}_capacidade.png"),
                "Diagrama de capacidade dos grampos ao longo do comprimento."))
    a = grafico_fatias(item, pasta / f"{prefixo}_fatias.png")
    if a:
        out.append((a, "Forças, poropressão e tensão normal efetiva nas fatias do círculo crítico com grampos."))
    for h in res:
        h = dict(h, fs_min=fs_min)
        if h["res"].get("fs_metodos"):
            arq = grafico_metodos(h, pasta / f"{prefixo}_{h['variante']}_metodos.png")
            if arq:
                out.append((arq, "FS por método e por busca no Slide."))
        if h["res"].get("curva") or h["res"].get("curva_msf") or h["res"].get("N_ao_longo"):
            out += graficos_plaxis(h, str(pasta / f"{prefixo}_{h['variante']}"))
    return out


# ---------------------------------------------------------------------- gerais
VARS = (("LH", "comprimento relativo L/H", ""), ("Sv", "espaçamento S", " (m)"), ("d", "diâmetro da barra d", " (mm)"),
        ("i", "inclinação do grampo i", " (°)"))


def graficos_gerais(p, fs_min, itens, analisadas, por_id, pasta):
    plt = EF.plt()
    pasta = Path(pasta)
    out = []
    prog = {h["id_alt"]: h["v"]["FS"] for h in analisadas if h.get("principal", True) and h["v"]["FS"]}
    todos = {x["alt"]["id"]: x for x in itens}
    todos.update(por_id)
    lista = list(todos.values())

    def val(x, k):
        return x["alt"]["L"] / x["geo"]["H"] if k == "LH" else x["alt"][k]
    for chave, rot, un in VARS:
        vals = sorted({round(val(x, chave), 4) for x in lista})
        if len(vals) < 2:
            continue
        outras = [k for k, _, _ in VARS if k != chave]
        grupos = {}
        for x in lista:
            grupos.setdefault(tuple(round(val(x, k), 4) for k in outras), []).append(x)
        fig, ax = plt.subplots(figsize=(6.5, 4))
        k = 0
        for gk, xs in sorted(grupos.items()):
            xs = sorted(xs, key=lambda x: val(x, chave))
            if len(xs) < 2:
                continue
            nome = ", ".join(f"{o} = {br(v, 2)}" for o, v in zip(outras, gk))
            cor = EF.CORES[k % len(EF.CORES)]
            ax.plot([val(x, chave) for x in xs], [x["manual"]["FS"] for x in xs], color=cor, ls="--",
                    marker=EF.MARCAS[k % 6], ms=4, mfc="white", label=f"manual: {nome}")
            pp = [(val(x, chave), prog[x["alt"]["id"]]) for x in xs if x["alt"]["id"] in prog]
            if pp:
                ax.plot(*zip(*pp), color=cor, ls="-", marker=EF.MARCAS[k % 6], ms=5, label=f"programa: {nome}")
            k += 1
        if k == 0:
            plt.close(fig)
            continue
        ax.axhline(fs_min, color=EF.VERMELHO, lw=1, ls=":", label=f"FS mínimo = {br(fs_min, 2)}")
        ax.set_xlabel(rot + un)
        ax.set_ylabel("FS global")
        ax.grid(True)
        ax.legend(fontsize=6, ncol=2)
        ax.set_title(f"Variação do FS com {rot}", fontsize=9)
        out.append((_salvar(fig, pasta / f"geral_FS_x_{chave}.png"),
                    f"Variação do FS global com {rot}: tracejado = cálculo manual; cheio = programa."))
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    from .alternativas import pareto
    ax.scatter([x["manual"]["custo"]["total"] for x in lista], [x["manual"]["FS"] or 0 for x in lista], s=14,
               color=EF.CINZA, label="triagem (manual)")
    fr = pareto(lista)
    ax.plot([x["manual"]["custo"]["total"] for x in fr], [x["manual"]["FS"] for x in fr], color=EF.CINZA_ESC, lw=0.8,
            label="fronteira de Pareto (triagem)")
    pp = [(todos[i]["manual"]["custo"]["total"], fs) for i, fs in prog.items() if i in todos]
    if pp:
        ax.scatter(*zip(*pp), s=30, marker="s", color=EF.CORES[0], label="programa")
    ax.axhline(fs_min, color=EF.VERMELHO, lw=1, ls=":", label="FS mínimo")
    ax.set_xlabel("custo (R$/m de contenção)")
    ax.set_ylabel("FS global")
    ax.grid(True)
    ax.legend(fontsize=7)
    ax.set_title("Custo × FS de todos os arranjos", fontsize=9)
    out.append((_salvar(fig, pasta / "geral_custo_x_FS.png"), "Custo × FS de todos os arranjos."))
    return out
