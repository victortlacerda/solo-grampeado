"""Verificações de um arranjo além da estabilidade global: capacidades do grampo, deslizamento do bloco grampeado,
paramento (punção e flexão) e deslocamento estimado. Cada resultado traz a conta escrita, para a memória.

Referências: LAZARTE et al. (2015) = FHWA GEC-7; Guia de dimensionamento de solo grampeado (eq. 12 a 20).
"""
from __future__ import annotations

import math

from . import entrada as E
from . import terreno as T
from .entrada import br


def capacidades(p, alt):
    """t_adm por camada, R_T da barra e R_F da cabeça para o arranjo."""
    t_adm = {}
    for i, cm in enumerate(p["camadas"]):
        qs, _ = E.qs_camada(p, cm)
        t_adm[i] = math.pi * p["D_furo"] * qs / p["FS_arrancamento"]
    barra = E.capacidade_barra(p, alt["d"])
    lin = E.linhas(p, alt["Sv"])
    par = E.paramento_grampo(p, alt["Sh"], lin["Sv_real"])
    return t_adm, barra, par


def _camada_em(g, y):
    return next((c for c in g["camadas"] if y > c["y_base"]), g["camadas"][-1])


def deslizamento(p, g):
    """Bloco grampeado como muro de gravidade (eq. 12 a 14 do guia): largura B = projeção horizontal do grampo
    da linha mais baixa até a ponta mais à direita; empuxo ativo de Rankine na altura H1 = H + B·tan ω (limitado ao
    talude acima), com K_a e c', φ' da camada da base do bloco (como no exemplo do guia); coesão desprezada no
    empuxo, a favor da segurança."""
    H = g["H"]
    B = g["x_ponta"]
    yb = -H
    base = _camada_em(g, yb - 1e-6)
    phi = math.radians(base["phi"])
    # terreno qualquer (terreno.py): ω equivalente = inclinação média entre a crista e o fundo do bloco (x = B);
    # descida atrás da crista: ω = 0 e H1 = H (a favor da segurança)
    om_g, y_B = T.omega_equivalente(p, g["xc"], B, [q for q in g["terreno"] if q[0] > g["xc"] + 1e-9])
    om_g = min(max(om_g, 0.0), base["phi"] - 0.5)
    om = math.radians(om_g)
    H1 = H + max(y_B, 0.0)
    if om > 0:      # Rankine com terreno inclinado: Ka = cos ω (cos ω − √(cos²ω − cos²φ)) / (cos ω + √(...))
        r = math.sqrt(max(math.cos(om) ** 2 - math.cos(phi) ** 2, 0.0))
        Ka = math.cos(om) * (math.cos(om) - r) / (math.cos(om) + r)
        ka_txt = (f"Rankine com ω equivalente = {br(om_g, 1)}° (inclinação média do terreno da crista até x = B): "
                  f"K_a = cos ω (cos ω − √(cos²ω − cos²φ')) / (cos ω + √(...)) = {br(Ka, 3)}")
    else:
        Ka = math.tan(math.pi / 4 - phi / 2) ** 2
        ka_txt = f"K_a = tan²(45° − φ'/2) = tan²(45° − {br(base['phi'], 1)}°/2) = {br(Ka, 3)}"
    # peso do bloco: solo entre a face, a vertical x = B e o fundo (pelas camadas, γ natural/saturado)
    from shapely.geometry import Polygon, box
    xmin, ymin, xmax, ymax = g["contorno"]
    solo = Polygon([(xmin, ymin)] + g["terreno"] + [(xmax, ymin)])
    bloco = solo.intersection(box(0.0, yb, B, ymax + 1))
    W = 0.0
    for i, c in enumerate(g["camadas"]):
        topo = ymax + 1 if i == 0 else c["y_topo"]
        W += c["gamma"] * bloco.intersection(box(xmin, c["y_base"], xmax, topo)).area
    gmed = W / bloco.area * 1.0 if bloco.area else 0.0
    sob = g.get("sobrecarga")
    Q = sob["q"] * max(0.0, min(B, sob["x2"]) - max(0.0, sob["x1"])) if sob else 0.0
    q_atras = sob["q"] if sob and sob["x2"] > B else 0.0
    Pa = 0.5 * gmed * H1 ** 2 * Ka + q_atras * Ka * H1
    Ph = Pa * math.cos(om)
    Pv = Pa * math.sin(om)
    R = base["c"] * B + (W + Q + Pv) * math.tan(phi)
    FS = R / Ph if Ph > 0 else None
    return {"B": B, "H1": H1, "Ka": Ka, "W": W, "Q": Q, "gamma_med": gmed, "Pa": Pa, "Ph": Ph, "Pv": Pv, "R": R,
            "FS": FS, "camada_base": base["nome"], "c_b": base["c"], "phi_b": base["phi"], "q_atras": q_atras,
            "conta": (f"B = {br(B, 2)} m (projeção do grampo até a ponta); W = {br(W, 1)} kN/m (γ médio "
                      f"{br(gmed, 2)} kN/m³); Q = {br(Q, 1)} kN/m; {ka_txt}; P_a = ½·γ·H1²·K_a + q·K_a·H1 = ½ · "
                      f"{br(gmed, 2)} · {br(H1, 2)}² · {br(Ka, 3)} + {br(q_atras, 1)} · {br(Ka, 3)} · {br(H1, 2)} = "
                      f"{br(Pa, 1)} kN/m; R = c'_b·B + (W + Q + P_a·sen ω)·tan φ'_b = {br(base['c'], 1)} · {br(B, 2)} + "
                      f"({br(W, 1)} + {br(Q, 1)} + {br(Pv, 1)}) · tan {br(base['phi'], 1)}° = {br(R, 1)} kN/m; "
                      f"FS = R / (P_a·cos ω) = {br(R, 1)} / {br(Ph, 1)} = {br(FS, 2)}")}


def paramento(p, g, T_max):
    """T0 = T_max·[0,6 + 0,2·(S_máx − 1)] (Clouterre, em LAZARTE et al., 2015) contra punção e flexão / FS."""
    a = g["alt"]
    Sv = g["linhas"]["Sv_real"]
    par = E.paramento_grampo(p, a["Sh"], Sv)
    Smax = max(a["Sh"], Sv)
    T0 = T_max * (0.6 + 0.2 * (Smax - 1))
    fs = p["FS_paramento"]
    return dict(par, T_max=T_max, Smax=Smax, T0=T0, ok_p=par["R_FP"] / fs >= T0, ok_f=par["R_FF"] / fs >= T0,
                FS_p=par["R_FP"] / T0 if T0 > 0 else None, FS_f=par["R_FF"] / T0 if T0 > 0 else None,
                conta_T0=(f"T0 = T_máx · [0,6 + 0,2 · (S_máx − 1)] = {br(T_max, 1)} · [0,6 + 0,2 · ({br(Smax, 2)} − 1)] = "
                          f"{br(T0, 1)} kN"))


def deslocamento(p, g):
    i0, Cc = E.DESLOC[p["desloc_solo"]]
    H, b = g["H"], math.radians(g["beta"])
    dh = i0 * H
    Dd = Cc * (1 - math.tan(b)) * H
    return {"dh_mm": dh * 1000, "D_def": Dd, "i0": i0, "C": Cc,
            "conta": (f"δh = (δh/H)_i · H = {br(i0, 4)} · {br(H)} = {br(dh * 1000, 1)} mm; D_DEF = C · (1 − tan β) · H "
                      f"= {br(Cc, 2)} · (1 − tan {br(g['beta'], 1)}°) · {br(H)} = {br(Dd, 2)} m ({p['desloc_solo']}; "
                      "LAZARTE et al., 2015)")}
