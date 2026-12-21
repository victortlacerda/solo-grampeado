"""Extrai do PLAXIS 2D Output os resultados de um caso calculado e grava <pasta>/resultados.json.

Por fase: deslocamentos dos nós no paramento (face da escavação), na crista e no fundo, o deslocamento total
máximo e a força axial ao longo de cada grampo (embedded beam row: o Output dá força por metro de largura; vezes
Lspacing = S_h dá a força por grampo). Da fase Safety: FS = ΣMsf e a curva ΣMsf × deslocamento. [não testado] no
PLAXIS real para o solo grampeado. Cada leitura tenta
as grafias conhecidas, falha sozinha (o resto continua) e registra o que faltou.
"""
from __future__ import annotations

import json
import os
import time

from .api import conectar, nome_de, opcional, tentar, valor


def _lista(x):
    x = valor(x)
    if isinstance(x, str):   # elemento inativa na fase: o Output devolve texto, não números
        raise ValueError(f"sem resultado numérico ({x[:40]!r})")
    try:
        return [float(valor(v)) for v in x]
    except TypeError:
        return [float(x)]


class Extrator:
    def __init__(self, g_i, g_o, log):
        self.g_i, self.g_o, self.log = g_i, g_o, log
        self.RT = g_o.ResultTypes

    def tipo(self, grupo, *nomes):
        G = tentar(self.log, f"grupo {grupo}", *[lambda n=n: getattr(self.RT, n) for n in
                                                  (grupo if isinstance(grupo, tuple) else (grupo,))])
        return tentar(self.log, f"{grupo}.{nomes[0]}", *[lambda n=n: getattr(G, n) for n in nomes])

    def ler(self, obj, fase, tipo, loc="node"):
        g = self.g_o
        if obj is None:
            return _lista(tentar(self.log, "getresults solo", lambda: g.getresults(fase, tipo, loc)))
        return _lista(tentar(self.log, "getresults objeto", lambda: g.getresults(obj, fase, tipo, loc),
                             lambda: g.getresults(obj, fase, tipo)))

    def objetos(self, colecoes, base):
        for col in colecoes:
            try:
                itens = list(getattr(self.g_o, col))
            except Exception:  # noqa: BLE001
                continue
            achados = [it for it in itens if nome_de(it) == base or nome_de(it).startswith(base + "_")]
            if achados:
                return achados
        return []

    # ---------------------------------------------------------------- nós do solo
    def nos(self, fase):
        cols = {k: self.ler(None, fase, self.tipo("Soil", k)) for k in ("X", "Y", "Ux", "Uy", "Utot")}
        return list(zip(cols["X"], cols["Y"], cols["Ux"], cols["Uy"], cols["Utot"]))


def _dist_perfil(x, y, pts):
    import math
    d = 1e9
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy or 1e-12)))
        d = min(d, math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)))
    return d


def resumo_fase(nos, caso):
    """Da lista de nós de uma fase: deslocamentos no paramento (nós sobre a face já escavada), recalque e
    deslocamento horizontal na crista (terreno atrás da face, x ≥ x_crista), levantamento no fundo e |u| máximo."""
    H, xc = caso["H"], caso["xc"]
    perfil = [(0.0, -H), (xc, 0.0)]
    face = [(x, y, ux, uy, ut) for x, y, ux, uy, ut in nos if _dist_perfil(x, y, perfil) < 1e-3]
    crista = [(x, y, ux, uy, ut) for x, y, ux, uy, ut in nos
              if x >= xc - 1e-3 and abs(y - _y_terreno(caso, x)) < 1e-3]
    pe = [(x, y, ux, uy, ut) for x, y, ux, uy, ut in nos if abs(y + H) < 1e-3 and x <= 1e-3]
    r = {"utot_max": max((n[4] for n in nos), default=None)}
    if face:
        face.sort(key=lambda n: n[1])
        r["face"] = {"x": [n[0] for n in face], "y": [n[1] for n in face], "ux": [n[2] for n in face],
                     "uy": [n[3] for n in face], "utot": [n[4] for n in face]}
    if crista:
        crista.sort(key=lambda n: n[0])
        r["crista"] = {"x": [n[0] for n in crista], "ux": [n[2] for n in crista], "uy": [n[3] for n in crista]}
    if pe:
        r["levantamento_pe"] = max([n[3] for n in pe] + [0.0])
    return r


def _y_terreno(caso, x):
    ter = caso["terreno"]
    for (x0, y0), (x1, y1) in zip(ter, ter[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ter[-1][1]


def forca_grampos(ex, fase, caso, nomes):
    """N ao longo de cada grampo (kN por grampo = N do Output × S_h) e o máximo de cada um."""
    import math
    out = {}
    for t in caso["grampos"]:
        base = (nomes.get("grampos") or {}).get(t["nome"])
        objs = ex.objetos(("EmbeddedBeams", "EmbeddedBeamRows"), base) if base else []
        if not objs:
            continue
        o = objs[0]
        X = ex.ler(o, fase, ex.tipo(("EmbeddedBeam", "EmbeddedBeamRow"), "X"))
        Y = ex.ler(o, fase, ex.tipo(("EmbeddedBeam", "EmbeddedBeamRow"), "Y"))
        N = ex.ler(o, fase, ex.tipo(("EmbeddedBeam", "EmbeddedBeamRow"), "N2D", "N", "Nx2D"))
        x0, y0 = t["p1"]
        pts = sorted((math.hypot(x - x0, y - y0), n * caso["Sh"]) for x, y, n in zip(X, Y, N))
        out[t["nome"]] = {"t": [a for a, _ in pts], "N": [b for _, b in pts], "N_max": max((b for _, b in pts), key=abs)}
    return out


def curva_msf(g_o, ex, caso, log):
    """Curva ΣMsf × deslocamento total na fase Safety: um ponto por passo guardado (MaxStepsStored).
    Ponto de controle: no solo logo atrás do topo do paramento (x_crista + 0,5 m; −0,5 m). [não testado no PLAXIS real]"""
    pt = (caso["xc"] + 0.5, -0.5)
    seg = [f for f in g_o.Phases if str(valor(f.Identification)).split(" [")[0].strip().endswith("safety")]
    if not seg:
        return None
    utot = ex.tipo("Soil", "Utot")
    curva = {"ponto": pt, "msf": [], "u_mm": []}
    passos = list(seg[-1].Steps)
    # o Output só tem resultado nos passos guardados (MaxStepsStored); nos outros o PLAXIS responde
    # "Invalid step or phase" e cada tentativa custa tempo. Para depois de 5 falhas seguidas (ou 60 s)
    # e lê só o último passo (o do FS).
    t0, falhas, lidos = time.time(), 0, set()

    def ler(st):
        try:
            u = float(g_o.getsingleresult(st, utot, pt))
        except Exception:  # noqa: BLE001
            return False
        msf = opcional(log, "ΣMsf do passo", lambda: float(valor(st.Reached.SumMsf)),
                       lambda: float(valor(st.Info.SumMsf)))
        if msf is None:
            return False
        curva["msf"].append(msf)
        curva["u_mm"].append(abs(u) * 1000)
        return True
    for k, st in enumerate(passos):
        if falhas >= 5 or time.time() - t0 > 60:
            log.append(f"curva ΣMsf: {len(curva['msf'])} de {len(passos)} passos lidos; os demais não foram "
                       "guardados pelo PLAXIS (leitura interrompida para não demorar)")
            break
        lidos.add(k)
        falhas = 0 if ler(st) else falhas + 1
    if passos and len(passos) - 1 not in lidos:
        ler(passos[-1])
    return curva if curva["msf"] else None


def _ordenar(d, chave):
    idx = sorted(range(len(d[chave])), key=lambda i: d[chave][i])
    return {k: [v[i] for i in idx] for k, v in d.items()}


def extrair_caso(s_i, g_i, senha, pasta, host="localhost"):
    info = json.load(open(os.path.join(pasta, "modelo_info.json"), encoding="utf-8"))
    caso, nomes, log = info["caso"], info["nomes"], []
    saida = {"id": info["id"], "caso": caso, "FS": info.get("FS"), "fases": [], "faltou": []}
    tentar(log, "abrir projeto", lambda: s_i.open(info["projeto"]))
    g_i.gotostages()
    fases_in = list(g_i.Phases)
    # FS lido de novo do Input
    for f in fases_in:
        if str(valor(f.Identification)).split(" [")[0].strip().endswith("safety"):
            fs = opcional(log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            if fs:
                saida["FS"] = fs
    # abre o Output na última fase CALCULADA (CalculationResult = 1); a Safety pode ter falhado
    calc = [f for f in fases_in[1:] if str(valor(getattr(f, "CalculationResult", ""))) in ("1", "OK", "True")]
    if not calc:
        raise RuntimeError("nenhuma fase calculada neste projeto: rode o cálculo de novo")
    porta = int(valor(tentar(log, "abrir Output", lambda: g_i.view(calc[-1]))))
    s_o, g_o = conectar(porta, senha, host)
    ex = Extrator(g_i, g_o, log)
    for f in g_o.Phases:
        # o Output devolve "F03_safety [Phase_3]": tira o sufixo antes de comparar
        ident = str(valor(f.Identification)).split(" [")[0].strip()
        if ident.lower().startswith("initial") or ident.endswith("safety"):
            continue
        try:
            reg = dict(resumo_fase(ex.nos(f), caso), nome=ident)
        except Exception as e:  # noqa: BLE001
            saida["faltou"].append(f"{ident} | nós do solo: {str(e)[:200]}")
            reg = {"nome": ident}
        try:
            reg["grampos"] = forca_grampos(ex, f, caso, nomes)
        except Exception as e:  # noqa: BLE001
            saida["faltou"].append(f"{ident} | grampos: {str(e)[:200]}")
        saida["fases"].append(reg)
    try:
        saida["curva_msf"] = curva_msf(g_o, ex, caso, log)
    except Exception as e:  # noqa: BLE001
        saida["faltou"].append(f"curva ΣMsf: {str(e)[:200]}")
    saida["prints"] = exportar_prints(g_o, pasta, log)
    saida["log_api"] = log
    with open(os.path.join(pasta, "resultados.json"), "w", encoding="utf-8") as fh:
        json.dump(saida, fh, ensure_ascii=False, indent=1)
    return saida




def exportar_prints(g_o, pasta, log):
    """Imagens do próprio Output (deslocamento total por fase e mecanismo na Safety). [não testado no PLAXIS real]

    Usa o gráfico aberto no Output (g_o.Plots): troca a fase e o tipo de resultado e exporta PNG. Cada passo tenta
    as grafias conhecidas; se nada funcionar, a memória fica só com os desenhos do programa."""
    destino = os.path.join(pasta, "figuras")
    os.makedirs(destino, exist_ok=True)
    plot = opcional(log, "gráfico do Output", lambda: g_o.Plots[-1], lambda: g_o.Plots[0], lambda: list(g_o.Plots)[0])
    if plot is None:
        return []
    fases = []
    for f in g_o.Phases:
        ident = str(valor(f.Identification)).split(" [")[0].strip()
        if not ident.lower().startswith("initial"):
            fases.append((ident, f))
    if not fases:
        return []
    normais = [x for x in fases if not x[0].endswith("safety")]
    seg = [x for x in fases if x[0].endswith("safety")]
    escolha = []
    if normais:
        idx = sorted({0, len(normais) // 2, len(normais) - 1})
        escolha += [(normais[i], ("Utot",), "deslocamento total |u|") for i in idx]
    if seg:
        escolha.append((seg[-1], ("dUtot", "IncrementalUtot", "Utot"), "incremento de deslocamento (mecanismo de ruptura)"))
    saida = []
    for (ident, f), nomes, rot in escolha:
        arq = os.path.join(destino, f"plaxis_output_{ident}.png")

        def _um(f=f, nomes=nomes, arq=arq):
            tentar(log, "fase do gráfico", lambda: setattr(plot, "Phase", f), lambda: plot.setproperties("Phase", f))
            rt = tentar(log, "tipo de resultado", *[lambda n=n: getattr(g_o.ResultTypes.Soil, n) for n in nomes])
            tentar(log, "resultado do gráfico", lambda: setattr(plot, "ResultType", rt),
                   lambda: plot.setproperties("ResultType", rt))
            tentar(log, "exportar imagem", lambda: plot.export(arq, 1600, 1000), lambda: plot.export(arq))
            if not os.path.exists(arq):
                raise RuntimeError("o Output não gravou a imagem")
            return arq
        if opcional(log, f"print {ident}", _um):
            saida.append({"arquivo": arq, "legenda": f"PLAXIS 2D Output, fase {ident}: {rot}"})
    return saida
