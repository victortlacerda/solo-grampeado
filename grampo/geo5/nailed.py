"""GEO5 Nailed Slope: verificação do solo grampeado como estrutura (estabilidade interna, verificação como muro de
gravidade e capacidade de carga da base), com o arranjo do app.

O Nailed Slope não importa XML. Passos (por mensagens do Windows e teclado, ver driver.py):

1. Sheeting Check: importa o GEO5 XML do perfil (perfil_xml.py) e Edit > Copy data;
2. Nailed Slope: Edit > Paste data into new project (solos, perfil, sobrecarga, água, terreno);
3. Geometry: espessura do paramento (Thickness of concrete cover) e a face: o ponto 2 da tabela (Edit No. 2)
   vai para a profundidade H e x = H·tan β;
4. Nail types: um tipo por grampo (ou por grupo de grampos iguais), com Rt, Tp e Rf do app ("input");
5. Nails geometry: inclinação, e cada grampo (Add): tipo, profundidade h, distância até a berma he (até o grampo
   de baixo; o último, até o fundo), comprimento e espaçamento S_h;
6. Analysis: Internal stability, Verification e Bearing cap.; o relatório sai em texto (File > Print document).
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

from .. import entrada as E
from .. import terreno as T
from . import perfil_xml as PX
from .driver import ErroGeo5, Geo5

ANALISES = (("internal", "Internal stability", 1), ("verification", "Verification", 2))
FRAMES = {"geometry": 3, "nail_types": 4, "nails_geometry": 5}      # posição no menu Input (Project = 1)


# ------------------------------------------------------------------ dados do app
def caso_nailed(p, g, capacidades):
    """Dados do Nailed Slope a partir do caso geométrico do app (geometria.caso) e das capacidades
    (verificacoes.capacidades: t_adm por camada, barra, paramento)."""
    t_adm, barra, par = capacidades
    H = g["H"]
    avisos = []
    if T.tipo_de(p) != T.HORIZONTAL:
        avisos.append(f"terreno atrás da crista ({T.descricao(p)}): o Nailed Slope recebe o terreno horizontal")
    zw = 1e3
    if g.get("nivel_agua"):
        zw = max(-max(y for _, y in g["nivel_agua"]), 0.0)
        avisos.append(f"NA horizontal na profundidade {E.br(zw)} m (o ponto mais alto do NA do app)")
    sob = g.get("sobrecarga")
    if sob and (sob["x1"] > g["xc"] + 1e-6 or sob["x2"] < g["contorno"][2] - 1e-6):
        avisos.append("sobrecarga em faixa no app; no Nailed Slope ela entra em todo o terreno")
    z, cams = 0.0, []
    for i, cm in enumerate(p["camadas"]):
        Ek, _ = E.E_camada(cm, E.N_sondagem(z, z + cm["espessura"], p.get("sondagem")))
        nu = cm["nu"]
        cams.append({"nome": cm["nome"], "espessura": cm["espessura"], "gamma": cm["gamma"],
                     "gamma_sat": cm["gamma_sat"], "phi": cm["phi"], "c": cm["c"], "nu": nu,
                     "Eoed": Ek * (1 - nu) / ((1 + nu) * (1 - 2 * nu)), "z_topo": z, "z_base": z + cm["espessura"]})
        z += cm["espessura"]
    alt = g["alt"]
    zs = [gr["z"] for gr in g["grampos"]]
    tipos, grampos = [], []
    for k, gr in enumerate(g["grampos"]):
        z1, z2 = gr["z"], gr["z"] + gr["L"] * math.sin(math.radians(gr["i"]))
        cruza = [i for i, c in enumerate(cams) if c["z_topo"] < z2 and c["z_base"] > z1] or [len(cams) - 1]
        Tp = min(t_adm[i] for i in cruza)
        chave = (round(barra["R_T"], 2), round(Tp, 2), round(par["R_F"], 2))
        if chave not in [t["chave"] for t in tipos]:
            tipos.append({"chave": chave, "nome": f"Grampo {len(tipos) + 1}", "Rt": barra["R_T"], "Tp": Tp,
                          "Rf": par["R_F"], "camadas": [cams[i]["nome"] for i in cruza]})
        it = [t["chave"] for t in tipos].index(chave)
        # junta do paramento: o Nailed Slope exige a junta abaixo de cada grampo acima do grampo seguinte; fica a
        # meia distância entre as linhas (o app não modela as juntas) e, na última linha, no fundo da escavação
        he = (zs[k + 1] - gr["z"]) / 2 if k + 1 < len(zs) else (H - gr["z"])
        grampos.append({"nome": gr["nome"], "h": gr["z"], "he": he, "L": gr["L"], "b": alt["Sh"], "tipo": it})
    return {"R_base": p.get("q_ult_base") or None, "H": H, "beta": g["beta"], "xc": g["xc"], "h_par": p["h_par"], "i": alt["i"], "tipos": tipos,
            "grampos": grampos, "avisos": avisos,
            "perfil": {"nome": "solo grampeado", "camadas": cams, "q": p["q"] if sob else 0.0, "zw": zw,
                       "L": max(H, zw if zw < 1e3 else H), "H": H}}


# ------------------------------------------------------------------ tela do Nailed Slope
def _visivel(ns, classe, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        for w in ns.app.windows():
            try:
                if w.is_visible() and w.class_name() == classe:
                    return w
            except Exception:  # noqa: BLE001
                pass
        time.sleep(0.3)
    return None


def _frame(ns, nome):
    if not ns._menu(["%i"], ns._popup_aberto):
        raise ErroGeo5("O menu Input do Nailed Slope não abriu")
    ns.main.type_keys("{DOWN}" * FRAMES[nome] + "{ENTER}", set_foreground=True)
    time.sleep(1.5)


def _botao(janela, texto):
    bs = [c for c in janela.descendants() if c.class_name() == "TEnvButton" and c.is_visible()]
    b = [c for c in bs if c.window_text().replace("&", "").strip() == texto] or \
        [c for c in bs if c.window_text().replace("&", "").startswith(texto)]
    if not b:
        raise ErroGeo5(f"Botão '{texto}' não encontrado")
    return b[0]


def _campos(janela):
    return sorted([c for c in janela.descendants() if c.class_name() == "TEnvTextInputControl" and c.is_visible()],
                  key=lambda c: (c.rectangle().top, c.rectangle().left))


def _digitar(campo, valor):
    txt = f"{valor:.2f}".replace(".", ",") if isinstance(valor, (int, float)) else str(valor)
    campo.click()
    campo.type_keys("^a{BACKSPACE}" + PX_escape(txt) + "{TAB}", set_foreground=True, with_spaces=True)
    time.sleep(0.3)


def PX_escape(s):
    return "".join("{" + ch + "}" if ch in "+^%~(){}[]" else ch for ch in s)


def _dropdown(janela, k, posicao):
    """Escolhe o item 'posicao' (0 = primeiro) da k-ésima lista (de cima para baixo) pelo teclado."""
    dds = sorted([c for c in janela.descendants() if c.class_name() == "TEnvDropDown" and c.is_visible()],
                 key=lambda c: c.rectangle().top)
    dd = dds[k]
    dd.set_focus()
    time.sleep(0.2)
    dd.type_keys("{HOME}" + "{DOWN}" * posicao, set_foreground=False)
    time.sleep(0.8)


def _responder_sim(ns, timeout=5):
    q = _visivel(ns, "TMsgBox", timeout)
    if q is not None:
        txt = " ".join(c.window_text() for c in q.descendants())
        b = [c for c in q.descendants() if c.class_name() == "TEnvButton" and "Yes" in c.window_text()]
        if b:
            b[0].click()
            time.sleep(1)
        else:
            _botao(q, "OK").click()
            raise ErroGeo5(f"Nailed Slope: {txt.strip()[:200]}")


def _erro_aberto(ns):
    for w in ns.app.windows():
        if w.is_visible() and w.class_name() == "TMsgBox" and "rror" in w.window_text():
            txt = " ".join(c.window_text() for c in w.descendants()).strip()
            _botao(w, "OK").click()
            return txt or "erro"
    return None


def geometria(ns, cs):
    _frame(ns, "geometry")
    campo = [c for c in _campos(ns.main) if c.rectangle().top > 395]
    _digitar(campo[0], cs["h_par"])                                   # Thickness of concrete cover
    grid = [c for c in ns.main.descendants() if c.class_name() == "TEnvSelectionGrid" and c.is_visible()][0]
    grid.set_focus()
    grid.send_keystrokes("{HOME}{DOWN}")
    time.sleep(0.8)
    try:
        _botao(ns.main, "Edit No. 2").click()
    except ErroGeo5:
        grid.send_keystrokes("{DOWN}")
        time.sleep(0.8)
        _botao(ns.main, "Edit No. 2").click()
    dlg = _visivel(ns, "THrebZ_Dlg_1TvarKce")
    if dlg is None:
        raise ErroGeo5("O quadro Edit point (geometria da face) não abriu")
    f = _campos(dlg)
    _digitar(f[0], cs["H"])
    _digitar(f[1], cs["xc"])
    _botao(dlg, "OK").click()
    time.sleep(1)
    e = _erro_aberto(ns)
    if e:
        raise ErroGeo5(f"Geometry: {e}")


def tipos(ns, cs):
    _frame(ns, "nail_types")
    for t in cs["tipos"]:
        _botao(ns.main, "Add").click()
        dlg = _visivel(ns, "TGE_Dlg_1_TypHrebu")
        if dlg is None:
            raise ErroGeo5("O quadro New nail type não abriu")
        _dropdown(dlg, 2, 0)                     # Pull out resistance: input
        f = _campos(dlg)                         # nome, Rt, Tp, Rf
        if len(f) != 4:
            raise ErroGeo5(f"New nail type: esperava 4 campos e achei {len(f)}")
        _digitar(f[0], t["nome"])
        _digitar(f[1], t["Rt"])
        _digitar(f[2], t["Tp"])
        _digitar(f[3], t["Rf"])
        _botao(dlg, "Add").click()
        time.sleep(1)
        e = _erro_aberto(ns)
        if e:
            raise ErroGeo5(f"Nail types: {e}")
        if _visivel(ns, "TGE_Dlg_1_TypHrebu", 1):
            _botao(dlg, "Cancel").click()
            time.sleep(0.5)


def grampos(ns, cs):
    _frame(ns, "nails_geometry")
    campo = [c for c in _campos(ns.main) if c.rectangle().top > 395]
    _digitar(campo[0], cs["i"])                                        # Inclination of nails
    grid = [c for c in ns.main.descendants() if c.class_name() == "TEnvSelectionGrid" and c.is_visible()][0]
    grid.set_focus()
    grid.send_keystrokes("^a")
    time.sleep(0.8)
    grid.send_keystrokes("{DELETE}")
    _responder_sim(ns)
    for gr in cs["grampos"]:
        _botao(ns.main, "Add").click()
        dlg = _visivel(ns, "TGE_Dlg_1_Hrebik")
        if dlg is None:
            raise ErroGeo5("O quadro New nail não abriu")
        _dropdown(dlg, 0, gr["tipo"] + 1)        # a lista começa com "(not assigned)"
        f = _campos(dlg)                         # h, he, l, b
        for c, v in zip(f, (gr["h"], gr["he"], gr["L"], gr["b"])):
            _digitar(c, v)
        _botao(dlg, "Add").click()
        time.sleep(1)
        e = _erro_aberto(ns)
        if e:
            raise ErroGeo5(f"Nails geometry ({gr['nome']}): {e}")
        if _visivel(ns, "TGE_Dlg_1_Hrebik", 1):
            _botao(dlg, "Cancel").click()
            time.sleep(0.5)


INTERNAS = (("cunha plana", 0, True), ("superfície quebrada", 1, True), ("capacidade dos grampos", 2, False))


def _abrir_analise(ns, k):
    if not ns._menu(["%a"], ns._popup_aberto):
        raise ErroGeo5("O menu Analysis do Nailed Slope não abriu")
    ns.main.type_keys("{DOWN}" * k + "{ENTER}", set_foreground=True)
    time.sleep(3)


def _calcular(ns, nome):
    _botao(ns.main, "Analyze").click()
    time.sleep(3)
    ns._esperar_pronto()
    e = _erro_aberto(ns)
    if e:
        raise ErroGeo5(f"{nome}: {e}")


def analisar(ns, foto=None, cs=None):
    """Internal stability: uma análise por tipo (cunha plana e superfície quebrada, ambas com Optimization of slip
    surface; capacidade dos grampos), cada uma criada pelo botão + de Analysis; depois Verification."""
    _abrir_analise(ns, 1)
    sub = [c for c in ns.main.descendants() if c.is_visible() and c.class_name() == "TSubForm_VnitrStab"][0]
    for n, (nome, pos, otimiza) in enumerate(INTERNAS):
        if n:
            sub.click(coords=(171, 11))          # botão + de "Analysis" (sem janela própria)
            time.sleep(1.5)
        _dropdown(ns.main, 0, pos)
        time.sleep(1)
        if otimiza:
            cb = [c for c in ns.main.descendants() if c.is_visible() and c.class_name() == "TEnvCheckBox"
                  and "Optimization" in c.window_text()]
            if cb:
                cb[0].set_focus()
                cb[0].send_keystrokes(" ")
                time.sleep(0.5)
        _calcular(ns, f"Internal stability ({nome})")
        if foto:
            foto(ns.main.handle, f"interna_{n + 1}")
    _abrir_analise(ns, 2)
    time.sleep(2)
    ns._esperar_pronto()
    e = _erro_aberto(ns)
    if e:
        raise ErroGeo5(f"Verification: {e}")
    base(ns, cs.get("R_base") if cs else None)


def _radio(janela, inicio):
    r = [c for c in janela.descendants() if c.is_visible() and c.class_name() == "TEnvRadioButton"
         and c.window_text().replace("&", "").startswith(inicio)]
    if not r:
        raise ErroGeo5(f"Opção '{inicio}' não encontrada")
    r[0].click()
    time.sleep(0.5)
    r[0].set_focus()
    r[0].send_keystrokes(" ")
    time.sleep(1)


def base(ns, R):
    """Bearing cap.: com a capacidade última R informada pelo usuário, 'Input bearing capacity of foundation soil'
    (o GEO5 compara a tensão na base com R / FS da configuração); sem R, 'Do not calculate'."""
    _abrir_analise(ns, 3)
    ns._esperar_pronto()
    if R:
        _radio(ns.main, "Input bearing capacity")
        campo = [c for c in ns.main.descendants() if c.is_visible() and c.class_name() == "TEnvTextInputControl"
                 and c.is_enabled() and c.rectangle().top > 395]
        campo = sorted(campo, key=lambda c: c.rectangle().top)
        if not campo:
            raise ErroGeo5("Bearing cap.: campo R não encontrado")
        _digitar(campo[0], R)
    else:
        _radio(ns.main, "Do not calculate")
    time.sleep(1)
    e = _erro_aberto(ns)
    if e:
        raise ErroGeo5(f"Bearing cap.: {e}")


# ------------------------------------------------------------------ relatório
def _f(s):
    return float(s.strip().replace(",", "."))


def _num(pad, txt):
    m = re.search(pad + r"\s*=\s*(-?[\d.,]+)", txt)
    return _f(m.group(1)) if m else None


def _fs(bloco):
    m = re.search(r"(?:Factor of safety|Safety factor)\s*=\s*([\d.,]+)\s*([<>])\s*([\d.,]+)", bloco or "")
    return (_f(m.group(1)), _f(m.group(3))) if m else (None, None)


def ler_relatorio(txt):
    """Resultados do relatório em texto do Nailed Slope: estabilidade interna (cunha plana) e o bloco grampeado
    verificado como muro (tombamento e deslizamento)."""
    out = {}
    i = txt.find("\nInternal stability")
    v = txt.find("\nVerification No.")
    b = txt.find("\nBearing capacity of foundation soil")
    if i >= 0:
        partes = re.split(r"\nAnalysis No\. \d+ *", txt[i:v if v > i else None])[1:]
        for k, parte in enumerate(partes):      # na ordem de INTERNAS: cunha plana, quebrada, grampos
            if "Verification of nails bearing capacity" in parte:
                linhas = re.findall(r"\n(\d+)\t([\d.,]+)\t([^\t]+)\t([\d.,]+)\t([\d.,]+)\t([^\n]+)", parte)
                gs = [{"n": int(n), "h": _f(h), "tipo": t, "R": _f(r), "T": _f(f), "ok": "is satisfactory" in ok}
                      for n, h, t, r, f, ok in linhas]
                m = re.search(r"kn = ([\d.,]+)", parte)
                out["grampos"] = {"linhas": gs, "kn": _f(m.group(1).rstrip(".")) if m else None,
                                  "uso_max": max((g["T"] / g["R"] for g in gs if g["R"]), default=None),
                                  "ok": "Bearing capacity of nails is SATISFACTORY" in parte}
                continue
            chave = "quebrada" if k == 1 or "roken" in parte else "interna"
            if "has not been found" in parte:
                out[chave] = {"FS": None, "aviso": parte.strip().splitlines()[0]}
                continue
            fs, req = _fs(parte)
            out[chave] = {"FS": fs, "FS_req": req, "angulo": _num(r"Slip surface angle", parte),
                          "z_origem": _num(r"Origin of slip surface at a depth of", parte),
                          "W": _num(r"Gravity force", parte),
                          "T_grampos": _num(r"Overall force carried by nails behind slip surf\.", parte),
                          "otimizada": "after optimization" in parte,
                          "ok": "Stability of slip surface is SATISFACTORY" in parte}
    if v >= 0:
        bloco = txt[v:b if b > v else None]
        o = bloco.find("Check for overturning")
        s = bloco.find("Check for slip")
        tomb, desl = bloco[o:s], bloco[s:]
        out["tombamento"] = dict(zip(("FS", "FS_req"), _fs(tomb)), M_res=_num(r"Mres", tomb), M_tomb=_num(r"Movr", tomb),
                                 ok="Wall for overturning is SATISFACTORY" in tomb)
        out["deslizamento"] = dict(zip(("FS", "FS_req"), _fs(desl)), H_res=_num(r"Hres", desl), H_at=_num(r"Hact", desl),
                                   ok="Wall for slip is SATISFACTORY" in desl)
        m = re.search(r"Weight - reinforced soil\t[^\t]*\t[^\t]*\t([\d.,]+)", bloco)
        out["W_bloco"] = _f(m.group(1)) if m else None
        m = re.search(r"Active pressure\t([\d.,]+)\t[^\t]*\t([\d.,]+)", bloco)
        out["P_ativo"] = (_f(m.group(1)), _f(m.group(2))) if m else None
    if b >= 0:
        bloco = txt[b:]
        fs, req = _fs(bloco[bloco.find("Verification of bearing capacity"):])
        out["base"] = {"sigma": _num(r"Max\. stress at footing bottom\s+σ", bloco),
                       "Rd": _num(r"Allowable bearing capacity of foundation soil\s+Rd", bloco),
                       "e": _num(r"Max\. eccentricity of normal force\s+e", bloco), "FS": fs, "FS_req": req,
                       "ok": "Bearing capacity of foundation soil is SATISFACTORY" in bloco}
    return out


# ------------------------------------------------------------------ rodada completa
def rodar_nailed(cs, dest, pasta_exe, log):
    dest = Path(dest)
    xml = PX.gerar_xml(cs["perfil"], dest / "nailed_slope_perfil.xml")
    sc = Geo5("sheeting_check", pasta_exe, log=lambda *a: None).abrir()
    try:
        sc.importar_xml(xml)
        sc.copiar_dados()
    finally:
        sc.fechar()
    ns = Geo5("nailed_slope", pasta_exe, log=lambda *a: None).abrir()
    try:
        ns.colar_dados_novo()
        geometria(ns, cs)
        tipos(ns, cs)
        grampos(ns, cs)
        analisar(ns, cs=cs)
        arq = ns.exportar_relatorio(dest / "nailed_slope_relatorio.txt")
        try:
            ns.salvar_como(dest / "nailed_slope.ghr")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .ghr: {e})")
    finally:
        ns.fechar()
    texto = Path(arq).read_text(encoding="utf-8-sig")
    return ler_relatorio(texto)
