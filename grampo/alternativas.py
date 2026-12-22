"""Arranjos de grampos: combinação das listas (L/H, S, d, i), triagem pelo cálculo manual (cunhas planas e
Bishop simplificado com os grampos, deslizamento, paramento), seleção para o programa (fronteira de Pareto
custo × FS), correção dos reprovados e ranking."""
from __future__ import annotations

import csv
import math

from . import entrada as E
from . import geometria as G
from . import lem
from . import verificacoes as V
from .entrada import br


def ident(alt):
    def f(v):
        return f"{v:g}".replace(".", "p")
    return f"L{f(alt['L'])}_S{f(alt['Sv'])}x{f(alt['Sh'])}_d{f(alt['d'])}_i{f(alt['i'])}"


def avaliar(p, alt, fs_min):
    """Cálculo manual de um arranjo: estabilidade global (com e sem grampos), deslizamento, paramento,
    deslocamento estimado e custo."""
    g = G.caso(p, alt)
    t_adm, barra, par = V.capacidades(p, alt)
    gro = lem.Grampos(g, t_adm, barra["R_T"], par["R_F"], alt["Sh"])
    r = lem.analisar(p, g, gro)
    crit = r.get("critica") or {}
    gramp = []
    if crit:
        det = crit.get("grampos") or []
        gramp = det
    T_max = max([x["T"] for x in gramp], default=barra["R_T"])
    des = V.deslizamento(p, g)
    pa = V.paramento(p, g, T_max)
    dl = V.deslocamento(p, g)
    c = G.custo(p, g)
    fs = r["FS"]
    motivos = []
    if not fs:
        motivos.append("sem superfície válida")
    elif fs < fs_min:
        motivos.append("FS global manual abaixo do mínimo")
    if des["FS"] is not None and des["FS"] < p["FS_deslizamento"]:
        motivos.append("deslizamento")
    if not pa["ok_p"]:
        motivos.append("punção do paramento")
    if not pa["ok_f"]:
        motivos.append("flexão do paramento")
    if p.get("u_max_mm") and dl["dh_mm"] > p["u_max_mm"]:
        motivos.append("deslocamento estimado")
    rob = [(fs or 0) / fs_min]
    if des["FS"]:
        rob.append(des["FS"] / p["FS_deslizamento"])
    man = {"FS": fs, "FS_sem": r["FS_sem"], "custo": c, "lem": r, "robustez": min(rob), "ok": not motivos,
           "motivos": motivos, "avisos": r.get("avisos", []), "deslizamento": des, "paramento": pa,
           "deslocamento": dl, "barra": barra, "t_adm": t_adm, "R_F": par["R_F"], "T_max": T_max}
    item = {"alt": dict(alt, id=ident(alt)), "geo": g, "manual": man}
    item["descricao"] = G.descrever(item["alt"], g)
    return item


def combinacoes(p, grade):
    if p.get("modo") == E.UNICA:
        return [{"L": grade["L"][0], "Sv": grade["S"][0], "Sh": grade["Sh"], "d": grade["d"][0], "i": grade["i"][0]}]
    out, vistas = [], set()
    for LH in grade["LH"]:
        L = E.L_de(p, LH)
        for S in grade["S"]:
            for Sh in grade.get("Sh_lista") or [S]:
                for d in grade["d"]:
                    for i in grade["i"]:
                        k = (L, S, Sh, d, i)
                        if k not in vistas:
                            vistas.add(k)
                            out.append({"L": L, "Sv": S, "Sh": Sh, "d": d, "i": i})
    return out


def triagem(p, grade, fs_min, log=print, avanco=None):
    import time
    combs = combinacoes(p, grade)
    itens, t0 = [], time.time()
    for k, alt in enumerate(combs, 1):
        it = avaliar(p, alt, fs_min)
        itens.append(it)
        m = it["manual"]
        log(f"  {it['alt']['id']}: FS = {br(m['FS'], 3) if m['FS'] else '—'} ({(m['lem'].get('critica') or {}).get('tipo', '')})"
            f" | desliz. {br(m['deslizamento']['FS'], 2)} | R$ {br(m['custo']['total'], 0)}/m"
            f" | {'fecha' if m['ok'] else 'não fecha: ' + ', '.join(m['motivos'])}")
        if avanco:
            avanco(k, len(combs), time.time() - t0)
    return itens, len(combs)


def pareto(itens):
    ordem = sorted(itens, key=lambda x: (x["manual"]["custo"]["total"], -x["manual"]["robustez"]))
    front, melhor = [], -1e9
    for x in ordem:
        if x["manual"]["robustez"] > melhor + 1e-9:
            front.append(x)
            melhor = x["manual"]["robustez"]
    return front


def selecionar(itens, n_max, ja=(), assinatura=None, faixa=0.9):
    """Até n_max arranjos para o programa: pontos da fronteira de Pareto entre os que têm robustez ≥ faixa
    (o programa pode dar um pouco mais que a triagem), começando pelo mais barato que fecha."""
    cand = [x for x in itens if x["alt"]["id"] not in ja and x["manual"]["robustez"] >= faixa]
    if not cand:
        cand = [x for x in itens if x["alt"]["id"] not in ja]
    if not cand:
        return []
    assinatura = assinatura or (lambda x: x["alt"]["id"])
    vistas = {assinatura(x) for x in itens if x["alt"]["id"] in ja}
    escolhidos = {}

    def pega(x):
        if x is None or x["alt"]["id"] in escolhidos or len(escolhidos) >= n_max:
            return
        s = assinatura(x)
        if s in vistas:
            return
        vistas.add(s)
        escolhidos[x["alt"]["id"]] = x

    ok = sorted((x for x in cand if x["manual"]["ok"]), key=lambda x: x["manual"]["custo"]["total"])
    pega(ok[0] if ok else None)
    front = pareto(cand)
    pega(front[0])
    pega(front[-1])
    resto = n_max - len(escolhidos)
    if resto >= len(front):
        for x in front:
            pega(x)
    elif resto > 0 and len(front) > 2:
        passo = max(len(front) / (resto + 1), 1)
        for k in range(1, resto + 1):
            pega(front[min(int(round(k * passo)), len(front) - 1)])
    for x in sorted(cand, key=lambda x: x["manual"]["custo"]["total"]):
        pega(x)
    return list(escolhidos.values())


def corrigir(p, item, FS, fs_min):
    """Reprovado no programa com FS < FS_min: r = FS_min / FS.
    (1) L' = L·r arredondado para cima no passo de L (pelo menos um passo a mais);
    (2) S' = S / √r arredondado para baixo em 0,05 m, nunca abaixo de 1,00 m (a força dos grampos por m² de face
        varia com 1/S²)."""
    if not FS or FS >= fs_min:
        return []
    r = fs_min / FS
    a = item["alt"]
    passo = p["passo_L"]
    L2 = max(math.ceil(a["L"] * r / passo - 1e-9) * passo, a["L"] + passo)
    base = {k: a[k] for k in ("L", "Sv", "Sh", "d", "i")}
    out = [avaliar(p, dict(base, L=round(L2, 4)), fs_min)]
    if p.get("linhas_modo") == E.LIN_N:     # linhas pelo número: (2) uma linha a mais, mesmo S_h
        n = len(item["geo"]["linhas"]["z"])
        vao = p["H"] - p["z1"] - p["z_fundo"]
        if vao / n >= 1.0 - 1e-9:
            out.append(avaliar(p, dict(base, Sv=E.Sv_de_n(p, n + 1)), fs_min))
    else:
        S2 = max(math.floor(a["Sv"] / math.sqrt(r) / 0.05 + 1e-9) * 0.05, 1.0)
        if S2 < a["Sv"] - 1e-9:
            out.append(avaliar(p, dict(base, Sv=round(S2, 3), Sh=round(S2 * a["Sh"] / a["Sv"], 3)), fs_min))
    for x in out:
        x["corrigida_de"] = a["id"]
        x["razao"] = r
    return out


# ---------------------------------------------------------------------- ranking
def _aprovadas_distintas(linhas):
    vistas = {}
    for x in sorted((x for x in linhas if x.get("aprovado")), key=lambda x: (-(x["margem_min"] or 0), x["custo"])):
        vistas.setdefault(x.get("assinatura") or x["id_alt"], x)
    return list(vistas.values())


def ranking(linhas):
    """Três escolhas diferentes entre os aprovados: mais econômico, mais conservador (maior margem) e equilibrado
    (mais perto do ponto ideal custo × margem)."""
    ap = _aprovadas_distintas(linhas)
    if not ap:
        return {}
    c0, c1 = min(x["custo"] for x in ap), max(x["custo"] for x in ap)
    m0, m1 = min(x["margem_min"] or 0 for x in ap), max(x["margem_min"] or 0 for x in ap)

    def nota(x):
        dc = (x["custo"] - c0) / (c1 - c0) if c1 > c0 else 0
        dm = (m1 - (x["margem_min"] or 0)) / (m1 - m0) if m1 > m0 else 0
        return math.hypot(dc, dm)
    econ = min(ap, key=lambda x: x["custo"])
    out = {"mais_economica": econ}
    resto = [x for x in ap if x is not econ]
    if resto:
        out["mais_conservadora"] = max(resto, key=lambda x: (x["margem_min"] or 0, -x["custo"]))
        resto = [x for x in resto if x is not out["mais_conservadora"]]
    if resto:
        out["equilibrada"] = min(resto, key=nota)
    return {k: v["id_alt"] for k, v in out.items()}


def gravar_csv(caminho, linhas, campos):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for x in linhas:
            w.writerow({k: (f"{v:.3f}".replace(".", ",") if isinstance(v, float) else v) for k, v in x.items()})


def linha_triagem(item):
    a, m = item["alt"], item["manual"]
    r = m["lem"]
    return {"id": a["id"], "L": a["L"], "Sv": item["geo"]["linhas"]["Sv_real"], "Sh": a["Sh"], "d": a["d"], "i": a["i"],
            "linhas": len(item["geo"]["grampos"]), "FS_cunha": (r.get("cunha") or {}).get("FS"),
            "FS_bishop": (r.get("circulo") or {}).get("FS"), "FS": m["FS"], "FS_sem_grampos": m["FS_sem"],
            "FS_deslizamento": m["deslizamento"]["FS"], "T0": m["paramento"]["T0"],
            "custo": m["custo"]["total"], "fecha": "sim" if m["ok"] else "não: " + ", ".join(m["motivos"]),
            "descricao": item["descricao"]}


CAMPOS_TRIAGEM = ["id", "L", "Sv", "Sh", "d", "i", "linhas", "FS_cunha", "FS_bishop", "FS", "FS_sem_grampos",
                  "FS_deslizamento", "T0", "custo", "fecha", "descricao"]
