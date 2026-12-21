"""Geometria de um arranjo de solo grampeado: face, terreno, linhas de grampos, NA, camadas, contorno do modelo,
regiões (para o Slide e o PLAXIS) e quantidades para o custo.

Convenções (iguais às de entrada.py): pé da face em (0, −H), crista em (x_c, 0) com x_c = H·tan β, escavação em
y = −H para x < 0, terreno contido à direita da crista (horizontal, ou subindo com ω até h_ω e depois horizontal).
Camadas horizontais com profundidade z a partir da cota da crista; o talude acima da crista é da camada 1.
Cada grampo sai da face na profundidade z, com inclinação i abaixo da horizontal: direção (cos i, −sen i).
"""
from __future__ import annotations

import math

from . import entrada as E
from .entrada import br


def caso(p, alt):
    """Tudo o que o cálculo manual, o Slide e o PLAXIS precisam de um arranjo.
    alt = {L, Sv, Sh, d, i} (L em m, espaçamentos em m, d em mm, i em graus)."""
    H = p["H"]
    tb = math.tan(math.radians(p["beta_face"]))
    xc = H * tb
    lin = E.linhas(p, alt["Sv"])
    ia = math.radians(alt["i"])
    grampos = []
    for k, z in enumerate(lin["z"], 1):
        x0, y0 = (H - z) * tb, -z
        grampos.append({"nome": f"G{k}", "z": z, "cabeca": (round(x0, 6), round(y0, 6)),
                        "ponta": (round(x0 + alt["L"] * math.cos(ia), 6), round(y0 - alt["L"] * math.sin(ia), 6)),
                        "L": alt["L"], "i": alt["i"]})
    x_ponta = max(g["ponta"][0] for g in grampos)
    xmin = round(-p["k_frente"] * H, 3)
    xmax = round(x_ponta + p["k_tras"] * H, 3)
    ymin = round(-(H + p["k_fundo"] * H), 3)
    terreno = [(xmin, -H), (0.0, -H), (round(xc, 6), 0.0)]
    ytopo = 0.0
    if p.get("omega", 0) > 0:
        h = p["h_omega"]
        xo = xc + h / math.tan(math.radians(p["omega"]))
        if xo < xmax - 1e-6:
            terreno += [(round(xo, 6), round(h, 6)), (xmax, round(h, 6))]
            ytopo = h
        else:      # o talude acima continua até o contorno
            yx = (xmax - xc) * math.tan(math.radians(p["omega"]))
            terreno += [(xmax, round(yx, 6))]
            ytopo = yx
    else:
        terreno.append((xmax, 0.0))
    cams, z = [], 0.0
    for i, cm in enumerate(p["camadas"]):
        cams.append({"chave": f"C{i + 1}", "i": i, "nome": cm["nome"], "y_topo": -z if i else max(ytopo, 0.0),
                     "y_base": -(z + cm["espessura"]), "c": cm["c"], "phi": cm["phi"], "gamma": cm["gamma"],
                     "gamma_sat": cm["gamma_sat"]})
        z += cm["espessura"]
    cams = [c for c in cams if c["y_topo"] > ymin + 1e-6]
    cams[-1]["y_base"] = ymin
    na = nivel_agua(p, terreno, xc) if p.get("na_modo") == "com NA" else None
    if na and max(y for _, y in na) < ymin + 1e-6:
        na = None
    sob = None
    if p["q"] > 0 and xc + p["q_x1"] < xmax - 1e-6:
        sob = {"x1": round(xc + p["q_x1"], 6), "x2": round(min(xc + p["q_x2"], xmax), 6), "q": p["q"]}
    return {"H": H, "xc": xc, "beta": p["beta_face"], "contorno": (xmin, ymin, xmax, max(ytopo, 0.0)),
            "terreno": terreno, "camadas": cams, "nivel_agua": na, "sobrecarga": sob, "gamma_w": p["gamma_w"],
            "grampos": grampos, "linhas": lin, "alt": dict(alt), "x_ponta": x_ponta,
            "perfil": {"pts": [(0.0, -H), (round(xc, 6), 0.0)], "L": xc}}


def _y_em(pol, x):
    for (x0, y0), (x1, y1) in zip(pol, pol[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9:
            return y0 if x1 - x0 < 1e-12 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pol[0][1] if x < pol[0][0] else pol[-1][1]


def y_topo(pol, x):
    """Cota mais alta do terreno em x (na face vertical, x = 0 tem o pé e a crista: vale a crista)."""
    ys = [y0 if x1 - x0 < 1e-12 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
          for (x0, y0), (x1, y1) in zip(pol, pol[1:]) if x0 - 1e-9 <= x <= x1 + 1e-9]
    ys += [y for xx, y in pol if abs(xx - x) < 1e-9]
    return max(ys) if ys else _y_em(pol, x)


def y_terreno(g, x):
    return y_topo(g["terreno"], x)


def nivel_agua(p, terreno, xc):
    """NA: horizontal na escavação (−H − z_pé) até o pé, reta até a crista (−z_w), horizontal atrás.
    Onde a reta ficaria acima do terreno, o NA segue o terreno."""
    H = p["H"]
    xmin, xmax = terreno[0][0], terreno[-1][0]
    reta = [(xmin, -(H + p["zw_pe"])), (0.0, -(H + p["zw_pe"])), (max(xc, 1e-3), -p["zw_crista"]),
            (xmax, -p["zw_crista"])]
    xs = sorted({round(x, 9) for x, _ in reta + terreno if xmin - 1e-9 <= x <= xmax + 1e-9})
    pts = []
    for xa, xb in zip(xs, xs[1:]):
        da = _y_em(reta, xa) - _y_em(terreno, xa)
        db = _y_em(reta, xb) - _y_em(terreno, xb)
        pts.append((xa, min(_y_em(reta, xa), _y_em(terreno, xa))))
        if da * db < -1e-12:
            t = da / (da - db)
            xi = xa + t * (xb - xa)
            pts.append((xi, _y_em(terreno, xi)))
    pts.append((xs[-1], min(_y_em(reta, xs[-1]), _y_em(terreno, xs[-1]))))
    limpo = [pts[0]]
    for q in pts[1:]:
        if abs(q[0] - limpo[-1][0]) < 1e-6:
            continue
        if len(limpo) >= 2:
            (x0, y0), (x1, y1) = limpo[-2], limpo[-1]
            if abs((y1 - y0) * (q[0] - x1) - (q[1] - y1) * (x1 - x0)) < 1e-9:
                limpo[-1] = q
                continue
        limpo.append(q)
    return [(round(x, 6), round(y, 6)) for x, y in limpo]


def quantidades(p, g):
    """Quantidades por metro de contenção para o custo."""
    a = g["alt"]
    n = len(g["grampos"])
    por_m = n / a["Sh"]
    A = math.pi * (a["d"] / 1000) ** 2 / 4
    kg = por_m * a["L"] * A * E.GAMMA_ACO * 1000 / 9.81
    face = g["H"] / math.cos(math.radians(g["beta"]))
    return {"grampos_m": por_m, "perfuracao_m": por_m * a["L"], "aco_kg": kg, "paramento_m2": face, "linhas": n}


def custo(p, g):
    q = quantidades(p, g)
    a = g["alt"]
    itens = [[f"Perfuração e injeção ({q['linhas']} linhas · L = {br(a['L'], 1)} m / S_h = {br(a['Sh'], 2)} m)",
              q["perfuracao_m"], "m/m", p["pr_perfuracao_m"]],
             [f"Aço φ{a['d']:g} mm (7850 kg/m³)", q["aco_kg"], "kg/m", p["pr_aco_kg"]],
             ["Cabeças (placa e porca)", q["grampos_m"], "un/m", p["pr_cabeca_un"]],
             ["Paramento (comprimento da face × 1 m)", q["paramento_m2"], "m²/m", p["pr_paramento_m2"]]]
    for it in itens:
        it.append(it[1] * it[3])
    return {"itens": itens, "total": sum(it[4] for it in itens), "quant": q}


def descrever(alt, g):
    lin = g["linhas"]
    return (f"{len(lin['z'])} linhas de grampos, L = {br(alt['L'], 2)} m (L/H = {br(alt['L'] / g['H'], 2)}), "
            f"S_v' = {br(lin['Sv_real'], 2)} m × S_h = {br(alt['Sh'], 2)} m, barra φ{alt['d']:g} mm, i = {br(alt['i'], 0)}°")


def regioes(g, cortes_y=(), incluir_escavado=False):
    """Polígonos sem sobreposição do domínio, cortados nas camadas (e nas cotas cortes_y, para as etapas de
    escavação do PLAXIS). Cada um: {material, pts, escavado (bool), etapa (índice da faixa escavada ou None)}.
    incluir_escavado=False: só o solo que fica (geometria final, Slide)."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import polygonize, unary_union
    xmin, ymin, xmax, ymax = g["contorno"]
    solo = Polygon([(xmin, ymin)] + g["terreno"] + [(xmax, ymin)])
    if incluir_escavado:       # terreno antes da escavação: cota da crista (e o talude acima) dos dois lados
        ter0 = [(xmin, 0.0)] + [q for q in g["terreno"] if q[0] >= g["xc"] - 1e-9]
        dom = Polygon([(xmin, ymin)] + ter0 + [(xmax, ymin)])
    else:
        dom = solo
    linhas = [LineString(list(dom.exterior.coords))]
    linhas += [LineString([(xmin, c["y_base"]), (xmax, c["y_base"])]) for c in g["camadas"][:-1]]
    if incluir_escavado:
        linhas.append(LineString(g["terreno"]))
        linhas += [LineString([(xmin, y), (g["xc"] + 1e-9, y)]) for y in cortes_y]
    saida = []
    for pol in polygonize(unary_union(linhas)):
        if pol.area < 1e-9 or not dom.buffer(1e-7).contains(pol):
            continue
        pt = pol.representative_point()
        mat = next((c["chave"] for c in g["camadas"] if pt.y > c["y_base"]), g["camadas"][-1]["chave"])
        esc = not solo.buffer(1e-7).contains(pol)
        etapa = None
        if esc:
            ys = sorted([0.0] + list(cortes_y), reverse=True)
            etapa = next((k for k in range(len(ys)) if pt.y > (ys[k + 1] if k + 1 < len(ys) else -1e9)), 0)
        pts = [(round(x, 9), round(y, 9)) for x, y in pol.exterior.coords[:-1]]
        saida.append({"material": mat, "pts": pts, "escavado": esc, "etapa": etapa})
    area = sum(Polygon(r["pts"]).area for r in saida)
    if abs(area - dom.area) > 1e-6 * dom.area:
        raise RuntimeError(f"as regiões não cobrem o domínio ({area:.4f} x {dom.area:.4f})")
    return saida
