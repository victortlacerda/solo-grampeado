"""Vista 3D (axonométrica) de uma contenção para a memória de cálculo: o corte 2D extrudado fora do plano, com as
camadas, o paramento, as cabeças e os elementos (grampos, tirantes) dentro do solo. Par de interface/vista3d.js e,
como ele, sem nada específico do solo grampeado: serve aos outros apps mudando só o modelo.

    figura(modelo, arquivo, titulo="")
    modelo = {terreno: [(x, y), ...] (da esquerda para a direita, passando pela face), fundo: y_min,
              camadas: [{"y_topo", "y_base", "cor"}], paramento: [(x0, y0), (x1, y1)],
              elementos: [((x1, y1), (x2, y2)), ...], espacamento: S_h, colunas: 5}

do_caso(g, cores) monta o modelo a partir do caso geométrico do solo grampeado (geometria.caso).
"""
from __future__ import annotations

from . import estilo_fig as EF


def _faixa(pol, yb, yt):
    """Polígono recortado à faixa yb ≤ y ≤ yt (Sutherland–Hodgman)."""
    def corta(pts, dentro, cruza):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            if dentro(a):
                out.append(a)
            if dentro(a) != dentro(b):
                out.append(cruza(a, b))
        return out
    em = lambda y0: (lambda a, b: (a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0))
    r = corta(pol, lambda q: q[1] >= yb - 1e-9, em(yb))
    return corta(r, lambda q: q[1] <= yt + 1e-9, em(yt)) if r else r


def do_caso(g, colunas=5):
    """Modelo da vista 3D a partir de geometria.caso: trecho de 0,6·H à frente até 0,4·H atrás das pontas."""
    H, xc = g["H"], g["xc"]
    xp = max([gr["ponta"][0] for gr in g["grampos"]] + [xc])
    xmin, xmax = -0.6 * H, xp + 0.4 * H
    ter = [(x, y) for x, y in g["terreno"] if xmin < x < xmax]
    from .geometria import y_topo
    ter = [(xmin, -H)] + ter + [(xmax, y_topo(g["terreno"], xmax))]
    fundo = min(-1.25 * H, min(gr["ponta"][1] for gr in g["grampos"]) - 0.5)
    ytopo = max(y for _, y in ter)
    cams = []
    for k, c in enumerate(g["camadas"]):
        cams.append({"y_topo": ytopo + 1 if k == 0 else c["y_topo"], "y_base": max(c["y_base"], fundo),
                     "cor": EF.CORES_CAMADAS[k % len(EF.CORES_CAMADAS)]})
    cams[-1]["y_base"] = fundo
    return {"terreno": ter, "fundo": fundo, "camadas": cams, "paramento": [(0.0, -H), (xc, 0.0)],
            "elementos": [(gr["cabeca"], gr["ponta"]) for gr in g["grampos"]], "espacamento": g["alt"]["Sh"],
            "colunas": colunas}


def figura(m, arq, titulo="", azim=-128, elev=22):
    plt = EF.plt()
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    Z = m["colunas"] * m["espacamento"]
    ter, yb = m["terreno"], m["fundo"]
    xmin, xmax = ter[0][0], ter[-1][0]
    solo = ter + [(xmax, yb), (xmin, yb)]
    fig = plt.figure(figsize=(8.0, 5.6))
    ax = fig.add_subplot(projection="3d")
    # eixos do matplotlib: x = corte, y = fora do plano, z = para cima
    P = lambda x, y, z: (x, z, y)
    faces, cores, bordas = [], [], []
    for z in (0.0, Z):
        for c in m["camadas"]:
            pol = _faixa(solo, max(c["y_base"], yb), c["y_topo"])
            if len(pol) >= 3:
                faces.append([P(x, y, z) for x, y in pol]); cores.append(c["cor"]); bordas.append("#7a6a4a")
    par = m.get("paramento")
    for a, b in zip(ter, ter[1:]):
        e_par = par and abs(a[0] - par[0][0]) < 1e-6 and abs(a[1] - par[0][1]) < 1e-6 and \
            abs(b[0] - par[1][0]) < 1e-6 and abs(b[1] - par[1][1]) < 1e-6
        faces.append([P(a[0], a[1], 0), P(b[0], b[1], 0), P(b[0], b[1], Z), P(a[0], a[1], Z)])
        cores.append("#b9bcc2" if e_par else "#e8d89a"); bordas.append("#e53935" if e_par else "#9a8a5a")
    for quad in ([(xmax, ter[-1][1]), (xmax, yb)], [(xmin, yb), (xmax, yb)], [(xmin, ter[0][1]), (xmin, yb)]):
        (x0, y0), (x1, y1) = quad
        faces.append([P(x0, y0, 0), P(x1, y1, 0), P(x1, y1, Z), P(x0, y0, Z)]); cores.append("#cdbb9a"); bordas.append("#7a6a4a")
    linhas, cab = [], []
    for (x1, y1), (x2, y2) in m["elementos"]:
        for k in range(m["colunas"]):
            z = (k + 0.5) * m["espacamento"]
            linhas.append([P(x1, y1, z), P(x2, y2, z)])
            cab.append(P(x1 - 0.03, y1, z))
    ax.computed_zorder = False      # solo semitransparente por baixo, grampos e cabeças por cima
    ax.add_collection3d(Poly3DCollection(faces, facecolors=cores, edgecolors=bordas, linewidths=0.5, alpha=0.5,
                                         zorder=1))
    ax.add_collection3d(Line3DCollection(linhas, colors="#c2185b", linewidths=1.1, zorder=2))
    xs, ys, zs = zip(*cab)
    ax.scatter(xs, ys, zs, s=10, color="#0d1b7a", depthshade=False, zorder=3)
    ytop = max(y for _, y in ter)
    ax.set_xlim(xmin, xmax); ax.set_ylim(0, Z); ax.set_zlim(yb, ytop)
    ax.set_box_aspect((xmax - xmin, Z, ytop - yb))
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("x (m)", fontsize=7); ax.set_ylabel("fora do plano (m)", fontsize=7); ax.set_zlabel("y (m)", fontsize=7)
    ax.tick_params(labelsize=6)
    if titulo:
        ax.set_title(titulo, fontsize=9)
    fig.savefig(arq, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return str(arq)
