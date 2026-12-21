"""Cálculo manual (triagem) da estabilidade global com os grampos: cunhas planas e Bishop simplificado.

Força de um grampo que cruza a superfície (LAZARTE et al., 2015; ROCSCIENCE, Soil Nail): a menor de três,

    T = mín( B(L) − B(t*) ;  R_T ;  R_F + B(t*) )         [kN por grampo]   → T / S_h  [kN/m]

com t* a distância da cabeça ao ponto em que o grampo cruza a superfície, B(t) = ∫₀ᵗ t_adm ds a aderência
admissível acumulada ao longo do grampo (t_adm = π·D·q_s / FS_arranc. da camada em cada trecho), R_T a tração
admissível da barra e R_F a capacidade admissível da cabeça (paramento). A força age no ponto de cruzamento, na
direção do grampo, (cos i, −sen i), puxando a massa para dentro do maciço (força ativa, método A do Slide).

Cunha plana pela face (Guia de dimensionamento, eq. 11): massa acima de um plano com ângulo θ com a horizontal que
sai na face na cota y_e:

    FS = [Σ c'·l + (W·cos θ + T·sen(θ + i) − U) · tan φ'_méd] / [W·sen θ − T·cos(θ + i)]

com W o peso da cunha mais a sobrecarga, U a resultante da poropressão no plano, Σ c'·l a coesão integrada ao longo
do plano e tan φ'_méd a média de tan φ' ponderada pelo comprimento em cada camada (como no exemplo do guia).

Bishop simplificado com forças externas (grampos): em cada fatia, W' = W + Q + Σ T·sen i (componente vertical dos
grampos que cruzam a base da fatia) e

    FS = Σ [c'·b + (W' − u·b)·tan φ'] / m_α  /  [Σ (W + Q)·sen α − Σ M_T / R],   m_α = cos α + sen α · tan φ' / FS

em que M_T = (x_P − x_c)·F_y − (y_P − y_c)·F_x é o momento de cada força de grampo em torno do centro (positivo
quando resiste). Superfície inválida: m_α ≤ 0,2 em alguma fatia (Whitman e Bailey, 1967).
"""
from __future__ import annotations

import math

import numpy as np

from . import entrada as E

MALPHA_MIN = 0.2


def grelha(p, g):
    """(x1, y1, x2, y2, nx, ny) da grelha de centros."""
    H, xc = g["H"], g["xc"]
    if p.get("grelha_modo", "regra do app") == "personalizada":
        n = int(p["grelha_n"])
        return (p["grelha_x1_H"] * H, p["grelha_y1_H"] * H, xc + p["grelha_x2_H"] * H, p["grelha_y2_H"] * H, n, n)
    return (-1.5 * H, 0.0, xc + 1.0 * H, 2.0 * H, 20, 20)


# ---------------------------------------------------------------------- grampos
class Grampos:
    """Aderência acumulada B(t) de cada grampo e a força que ele leva numa superfície."""

    def __init__(self, g, t_adm, R_T, R_F, Sh):
        self.g, self.R_T, self.R_F, self.Sh = g, R_T, R_F, Sh
        self.lista = []
        for gr in g["grampos"]:
            (x0, y0), (x1, y1) = gr["cabeca"], gr["ponta"]
            L = math.hypot(x1 - x0, y1 - y0)
            u = ((x1 - x0) / L, (y1 - y0) / L)
            ts = [0.0, L]          # cortes nas divisas das camadas
            for c in g["camadas"][:-1]:
                yb = c["y_base"]
                if (y0 - yb) * (y1 - yb) < 0:
                    ts.append((yb - y0) / u[1])
            ts = sorted(set(round(t, 9) for t in ts))
            Bs, tadm = [0.0], []
            for a, b in zip(ts, ts[1:]):
                ym = y0 + u[1] * (a + b) / 2
                k = next((j for j, c in enumerate(g["camadas"]) if ym > c["y_base"]), len(g["camadas"]) - 1)
                ta = t_adm[g["camadas"][k]["i"]]
                tadm.append(ta)
                Bs.append(Bs[-1] + ta * (b - a))
            self.lista.append({"nome": gr["nome"], "p0": (x0, y0), "u": u, "L": L, "ts": np.array(ts),
                               "B": np.array(Bs), "z": gr["z"], "i": math.radians(gr["i"]), "trechos": tadm})

    def B(self, gr, t):
        return float(np.interp(t, gr["ts"], gr["B"]))

    def forca(self, gr, t):
        """(T por grampo, modo) para um cruzamento a t da cabeça."""
        atras = gr["B"][-1] - self.B(gr, t)
        frente = self.R_F + self.B(gr, t)
        m = min((atras, "arrancamento"), (self.R_T, "tração"), (frente, "frente (cabeça + aderência)"))
        return m[0], m[1]

    def no_circulo(self, xc, yc, R):
        """Cruzamentos com um círculo: [(x, y, T/S_h, Fx, Fy, nome, t, modo)]. A massa está dentro do círculo."""
        out = []
        for gr in self.lista:
            (x0, y0), (ux, uy) = gr["p0"], gr["u"]
            dx, dy = x0 - xc, y0 - yc
            if dx * dx + dy * dy >= R * R:      # cabeça fora da massa
                continue
            b = dx * ux + dy * uy
            cc = dx * dx + dy * dy - R * R
            t = -b + math.sqrt(b * b - cc)      # saída do círculo
            if t >= gr["L"]:                    # grampo inteiro dentro da massa: não segura
                continue
            T, modo = self.forca(gr, t)
            Tm = T / self.Sh
            out.append((x0 + ux * t, y0 + uy * t, Tm, Tm * math.cos(gr["i"]), -Tm * math.sin(gr["i"]), gr["nome"],
                        t, modo, T))
        return out

    def no_plano(self, xe, ye, th):
        """Cruzamentos com o plano que passa por (xe, ye) com ângulo th (rad): massa acima do plano."""
        out = []
        st, ct = math.sin(th), math.cos(th)
        for gr in self.lista:
            (x0, y0), (ux, uy) = gr["p0"], gr["u"]
            f0 = (y0 - ye) * ct - (x0 - xe) * st        # > 0: acima do plano
            if f0 <= 1e-9:
                continue
            df = uy * ct - ux * st
            if df >= 0:
                continue
            t = -f0 / df
            if t >= gr["L"]:
                continue
            T, modo = self.forca(gr, t)
            out.append((x0 + ux * t, y0 + uy * t, T / self.Sh, gr["nome"], t, modo, T))
        return out


# ---------------------------------------------------------------------- Bishop
class Bishop:
    def __init__(self, g, fatias=25, prof_min=1.0, grampos=None):
        self.g = g
        self.nf = int(fatias)
        self.prof_min = prof_min
        t = np.array(g["terreno"], float)
        self.tx, self.ty = t[:, 0], t[:, 1]
        na = g.get("nivel_agua")
        self.na = (np.array([x for x, _ in na]), np.array([y for _, y in na])) if na else None
        self.cams = g["camadas"]
        self.gw = g["gamma_w"]
        xmin, ymin, xmax, _ = g["contorno"]
        self.lim = (xmin, ymin, xmax)
        self.sob = g.get("sobrecarga")
        self.xs = np.linspace(xmin, xmax, 1201)
        self.gs = np.interp(self.xs, self.tx, self.ty)
        self.gr = grampos

    def terreno(self, x):
        return np.interp(x, self.tx, self.ty)

    def y_na(self, x):
        if self.na is None:
            return np.full_like(np.asarray(x, float), -1e9)
        return np.interp(x, *self.na)

    def limites(self, xc, yc, R):
        dx = self.xs - xc
        dentro = np.abs(dx) < R
        if not dentro.any():
            return None
        arco = np.where(dentro, yc - np.sqrt(np.maximum(R * R - dx * dx, 0)), np.inf)
        d = self.gs - arco
        pos = d > 1e-9
        if not pos.any():
            return None
        idx = np.flatnonzero(np.diff(np.r_[0, pos.astype(int), 0]))
        melhor, area = None, 0.0
        for a, b in zip(idx[::2], idx[1::2]):
            ar = float(np.sum(d[a:b]))
            if ar > area:
                melhor, area = (a, b - 1), ar
        a, b = melhor
        if a == 0 or b == len(self.xs) - 1:
            return None
        xs = self.xs     # raiz por interpolação linear de d = terreno − arco entre os dois pontos da malha (Δx ≈ L/1200)
        x1 = xs[a - 1] + (xs[a] - xs[a - 1]) * (0 - d[a - 1]) / (d[a] - d[a - 1]) if np.isfinite(d[a - 1]) else xs[a]
        x2 = xs[b] + (xs[b + 1] - xs[b]) * d[b] / (d[b] - d[b + 1]) if np.isfinite(d[b + 1]) else xs[b]
        return float(x1), float(x2)

    def fatias(self, xc, yc, R, x1, x2):
        n = self.nf
        b = (x2 - x1) / n
        xm = x1 + (np.arange(n) + 0.5) * b
        yb = yc - np.sqrt(np.maximum(R * R - (xm - xc) ** 2, 0))
        yt = self.terreno(xm)
        ywa = self.y_na(xm)
        W = np.zeros(n)
        c = np.zeros(n)
        tphi = np.zeros(n)
        for cm in self.cams:
            top, bot = cm["y_topo"], cm["y_base"]
            sup = np.minimum(yt, top if cm is not self.cams[0] else 1e9)
            inf = np.maximum(yb, bot)
            esp = np.clip(sup - inf, 0, None)
            sat = np.minimum(np.clip(np.minimum(sup, ywa) - inf, 0, None), esp)
            W += b * (cm["gamma"] * (esp - sat) + cm["gamma_sat"] * sat)
            na_base = (yb <= (top if cm is not self.cams[0] else 1e9) + 1e-9) & (yb > bot - 1e-9)
            c = np.where(na_base, cm["c"], c)
            tphi = np.where(na_base, math.tan(math.radians(cm["phi"])), tphi)
        Q = np.zeros(n)
        if self.sob:
            a = np.clip(np.minimum(xm + b / 2, self.sob["x2"]) - np.maximum(xm - b / 2, self.sob["x1"]), 0, None)
            Q = self.sob["q"] * a
        u = self.gw * np.clip(ywa - yb, 0, None)
        alfa = np.arcsin(np.clip((xm - xc) / R, -1, 1))
        return {"b": b, "x": xm, "yb": yb, "yt": yt, "W": W, "Q": Q, "u": u, "c": c, "tphi": tphi, "alfa": alfa,
                "Tv": np.zeros(n)}

    def fs(self, f, MT=0.0):
        Wt = f["W"] + f["Q"]
        mov = float(np.sum(Wt * np.sin(f["alfa"]))) - MT
        if mov <= 1e-6:
            return None
        Wn = Wt + f["Tv"]
        F = 1.0
        for _ in range(100):
            ma = np.cos(f["alfa"]) + np.sin(f["alfa"]) * f["tphi"] / F
            if np.any(ma <= MALPHA_MIN):
                return None
            res = float(np.sum((f["c"] * f["b"] + np.maximum(Wn - f["u"] * f["b"], 0) * f["tphi"]) / ma))
            novo = res / mov
            if novo <= 0:
                return None
            if abs(novo - F) < 1e-4:
                return novo
            F = novo
        return F

    def circulo(self, xc, yc, R, detalhe=False, com_grampos=True):
        lim = self.limites(xc, yc, R)
        if lim is None:
            return None
        x1, x2 = lim
        if x2 - x1 < 0.3 or yc - R < self.lim[1] - 1e-6:
            return None
        f = self.fatias(xc, yc, R, x1, x2)
        if float(np.max(f["yt"] - f["yb"])) < self.prof_min:
            return None
        MT, cruz = 0.0, []
        if com_grampos and self.gr:
            cruz = self.gr.no_circulo(xc, yc, R)
            for (xp, yp, Tm, Fx, Fy, *_r) in cruz:
                MT += ((xp - xc) * Fy - (yp - yc) * Fx) / R
                k = int(np.clip((xp - x1) / f["b"], 0, self.nf - 1))
                f["Tv"][k] += -Fy
        F = self.fs(f, MT)
        if F is None:
            return None
        out = {"FS": F, "xc": xc, "yc": yc, "R": R, "x1": x1, "x2": x2, "tipo": "círculo"}
        if detalhe:
            out["fatias"] = f
            out["grampos"] = [{"nome": c[5], "x": c[0], "y": c[1], "T_m": c[2], "T": c[8], "t": c[6], "modo": c[7]}
                              for c in cruz]
            out["MT"] = MT
        return out

    def raios(self, xc, yc, nr):
        pts = np.column_stack([self.tx, self.ty])
        dmin = min(_dist_seg((xc, yc), pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        rmax = yc - self.lim[1]
        if rmax <= dmin:
            return []
        rs = list(np.linspace(dmin, rmax, nr + 1)[1:])
        rs.append(math.hypot(xc, yc + self.g["H"]))       # círculo pelo pé (0, −H)
        return [r for r in rs if dmin < r <= rmax + 1e-9]

    def buscar(self, gr, nr, com_grampos=True):
        x1, y1, x2, y2, nx, ny = gr
        melhor, validos, total = None, 0, 0
        for xc in np.linspace(x1, x2, nx + 1):
            for yc in np.linspace(y1, y2, ny + 1):
                for R in self.raios(xc, yc, nr):
                    total += 1
                    r = self.circulo(float(xc), float(yc), float(R), com_grampos=com_grampos)
                    if r:
                        validos += 1
                        if melhor is None or r["FS"] < melhor["FS"]:
                            melhor = r
        return melhor, validos, total


def _dist_seg(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(ax + t * dx - p[0], ay + t * dy - p[1])


# ---------------------------------------------------------------------- cunhas planas
class Cunhas:
    def __init__(self, g, grampos=None):
        from shapely.geometry import Polygon, box
        self.g, self.gr = g, grampos
        xmin, ymin, xmax, ymax = g["contorno"]
        self.solo = Polygon([(xmin, ymin)] + g["terreno"] + [(xmax, ymin)])
        self.faixas = []
        for c in g["camadas"]:
            topo = c["y_topo"] if c is not g["camadas"][0] else ymax + 1
            self.faixas.append((c, box(xmin, c["y_base"], xmax, topo)))
        self.na = g.get("nivel_agua")
        self.box = box

    def _peso(self, cunha):
        from shapely.geometry import Polygon
        W = 0.0
        if self.na:
            xmin, ymin, xmax, _ = self.g["contorno"]
            abaixo = Polygon([(xmin, ymin)] + list(self.na) + [(xmax, ymin)])
        for c, fx in self.faixas:
            parte = cunha.intersection(fx)
            if parte.is_empty:
                continue
            if self.na:
                sat = parte.intersection(abaixo).area
                W += c["gamma"] * (parte.area - sat) + c["gamma_sat"] * sat
            else:
                W += c["gamma"] * parte.area
        return W

    def plano(self, xe, ye, th, com_grampos=True, detalhe=False):
        from shapely.geometry import LineString, Polygon
        g = self.g
        xmin, ymin, xmax, ymax = g["contorno"]
        dx = (ymax + 1 - ye) / math.tan(th)
        if xe + dx > xmax:
            return None
        linha = LineString([(xe, ye), (xe + dx, ymax + 1)])
        ter = LineString(g["terreno"])
        corte = linha.intersection(ter)
        pts = [q for q in getattr(corte, "geoms", [corte]) if not q.is_empty and q.geom_type == "Point"]
        pts = [q for q in pts if q.x > xe + 1e-6]
        if not pts:
            return None
        sa = min(pts, key=lambda q: q.x)
        xs = (sa.x, sa.y)
        semi = Polygon([(xe, ye), (xe + dx, ymax + 1), (xmin - 1, ymax + 1), (xmin - 1, ye)])
        poly = self.solo.intersection(semi)
        if poly.is_empty or poly.area < 1e-6:
            return None
        if poly.geom_type != "Polygon":
            poly = max(poly.geoms, key=lambda q: q.area)
        W = self._peso(poly)
        Q = 0.0
        sob = g.get("sobrecarga")
        if sob:
            Q = sob["q"] * max(0.0, min(xs[0], sob["x2"]) - max(xe, sob["x1"]))
        Wt = W + Q
        lp = math.hypot(xs[0] - xe, xs[1] - ye)
        # coesão integrada e tan φ médio ao longo do plano; poropressão
        cl, tl, U = 0.0, 0.0, 0.0
        for c, fx in self.faixas:
            seg = LineString([(xe, ye), xs]).intersection(fx)
            if seg.is_empty:
                continue
            ln = seg.length
            cl += c["c"] * ln
            tl += math.tan(math.radians(c["phi"])) * ln
        tmed = tl / lp
        if self.na:
            n = 40
            for k in range(n):
                s = (k + 0.5) / n
                x, y = xe + (xs[0] - xe) * s, ye + (xs[1] - ye) * s
                U += g["gamma_w"] * max(0.0, float(np.interp(x, *zip(*self.na))) - y) * lp / n
        T_par, T_nor, cruz = 0.0, 0.0, []
        if com_grampos and self.gr:
            cruz = self.gr.no_plano(xe, ye, th)
            for c in cruz:
                ia = math.radians(self.g["alt"]["i"])
                T_par += c[2] * math.cos(th + ia)
                T_nor += c[2] * math.sin(th + ia)
        num = cl + max(Wt * math.cos(th) + T_nor - U, 0.0) * tmed
        den = Wt * math.sin(th) - T_par
        if den <= 1e-6:
            return None
        out = {"FS": num / den, "theta": math.degrees(th), "xe": xe, "ye": ye, "xs": xs, "tipo": "cunha plana"}
        if detalhe:
            out.update({"W": W, "Q": Q, "Wt": Wt, "lp": lp, "cl": cl, "tan_med": tmed, "U": U, "T_par": T_par,
                        "T_nor": T_nor, "num": num, "den": den, "poligono": list(poly.exterior.coords),
                        "grampos": [{"nome": c[3], "x": c[0], "y": c[1], "T_m": c[2], "T": c[6], "t": c[4],
                                     "modo": c[5]} for c in cruz]})
        return out

    def saidas(self):
        """Pontos de saída na face: o pé e o meio entre linhas consecutivas de grampos (e acima da 1.ª)."""
        g = self.g
        H, tb = g["H"], math.tan(math.radians(g["beta"]))
        zs = [gr["z"] for gr in g["grampos"]]
        cotas = [H] + [(a + b) / 2 for a, b in zip(zs, zs[1:])]
        return [((H - z) * tb, -z) for z in sorted(set(round(c, 6) for c in cotas), reverse=True)]

    def buscar(self, passo, phi_min, com_grampos=True):
        melhor = None
        th0 = max(phi_min, 10.0)
        th1 = min(89.0, 90.0 - self.g["beta"] - 0.5) if self.g["beta"] > 0 else 89.0   # mais íngreme que a face: no ar
        angs = np.arange(th0, th1 + 1e-9, passo)
        for xe, ye in self.saidas():
            for a in angs:
                r = self.plano(xe, ye, math.radians(a), com_grampos)
                if r and (melhor is None or r["FS"] < melhor["FS"]):
                    melhor = r
        return melhor


# ---------------------------------------------------------------------- análise completa
def analisar(p, g, gr_obj):
    """FS mínimo (cunhas e círculos), com e sem grampos, e as superfícies críticas com o detalhe das forças."""
    out = {"avisos": []}
    phi_min = min(c["phi"] for c in g["camadas"])
    cu = Cunhas(g, gr_obj)
    for chave, cg in (("cunha", True), ("cunha_sem", False)):
        m = cu.buscar(p["cunha_passo"], phi_min, cg)
        if m:
            m = cu.plano(m["xe"], m["ye"], math.radians(m["theta"]), cg, detalhe=True)
        out[chave] = m
    bp = Bishop(g, p["fatias"], E.prof_minima(p)[0], gr_obj)
    gl = grelha(p, g)
    for chave, cg in (("circulo", True), ("circulo_sem", False)):
        melhor, val, tot = bp.buscar(gl, int(p["raios"]), cg)
        if melhor is None:
            out[chave] = None
            continue
        x1, y1, x2, y2, nx, ny = gl
        dx, dy = (x2 - x1) / nx, (y2 - y1) / ny
        borda = (abs(melhor["xc"] - x1) < 1e-6 or abs(melhor["xc"] - x2) < 1e-6 or abs(melhor["yc"] - y1) < 1e-6
                 or abs(melhor["yc"] - y2) < 1e-6)
        fino = (melhor["xc"] - dx, melhor["yc"] - dy, melhor["xc"] + dx, melhor["yc"] + dy, 8, 8)
        m2, v2, t2 = bp.buscar(fino, 2 * int(p["raios"]), cg)
        if m2 is not None and m2["FS"] < melhor["FS"]:
            melhor = m2
        if borda and cg:
            out["avisos"].append("centro crítico do Bishop na borda da grelha: amplie a grelha (seção 10)")
        det = bp.circulo(melhor["xc"], melhor["yc"], melhor["R"], detalhe=True, com_grampos=cg)
        f = det["fatias"]
        det["superficie"] = [(float(x), float(det["yc"] - math.sqrt(max(det["R"] ** 2 - (x - det["xc"]) ** 2, 0))))
                             for x in np.linspace(det["x1"], det["x2"], 41)]
        det["fatias"] = {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in f.items()}
        det["validos"], det["total"], det["grelha"] = val + v2, tot + t2, gl
        out[chave] = det
    if out.get("circulo") and out["circulo"]["yc"] - out["circulo"]["R"] < g["contorno"][1] + 0.02 * g["H"]:
        out["avisos"].append("o círculo crítico chega ao fundo do modelo: aprofunde o contorno (seção 13)")
    cand = [x for x in (out.get("cunha"), out.get("circulo")) if x]
    out["critica"] = min(cand, key=lambda x: x["FS"]) if cand else None
    out["FS"] = out["critica"]["FS"] if out["critica"] else None
    sem = [x for x in (out.get("cunha_sem"), out.get("circulo_sem")) if x]
    out["FS_sem"] = min(x["FS"] for x in sem) if sem else None
    return out
