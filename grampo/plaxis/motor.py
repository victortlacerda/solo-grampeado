"""Motor PLAXIS 2D: monta, calcula, extrai e normaliza o resultado de um arranjo de grampos (usado por fluxo.py)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from .. import entrada as E
from . import modelo as MOD

br = E.br
RAIZ = Path(__file__).resolve().parents[2]


def ler_senha(p):
    if p.get("plaxis_senha"):
        return p["plaxis_senha"]
    if os.environ.get("PLAXIS_PASSWORD"):
        return os.environ["PLAXIS_PASSWORD"]
    arq = RAIZ / "windows" / "senha_plaxis.txt"
    if arq.exists():
        return arq.read_text(encoding="utf-8").strip()
    raise RuntimeError("Falta a senha do servidor de scripts do PLAXIS: digite na tela, crie windows\\senha_plaxis.txt "
                       "ou defina PLAXIS_PASSWORD")


class MotorPlaxis:
    nome = "plaxis"
    rotulo = "PLAXIS 2D"
    descricao_metodo = ("elementos finitos em deformação plana: fase inicial K0 procedure no terreno antes da escavação, "
                        "sobrecarga e, para cada linha, escavação até meia distância abaixo da linha seguida da "
                        "instalação do grampo (embedded beam row) e do trecho de paramento (placa); FS pela redução "
                        "de c-φ (Safety, ΣMsf) na geometria final; deslocamento do paramento e força axial nos "
                        "grampos lidos do Output.")
    limitacoes = ["PLAXIS: drenado, poropressão freática (sem fluxo); o NA da geometria final vale em todas as fases.",
                  "PLAXIS: a embedded beam row tem uma aderência só por grampo (T_skin = aderência total / L, a média "
                  "das camadas que o grampo cruza) e não rompe à tração: a força axial é comparada com R_T.",
                  "PLAXIS: cada fase escava uma faixa e já ativa o concreto projetado e os grampos dela; a "
                  "estabilidade da faixa escavada antes da instalação (corte livre) não é verificada pelo PLAXIS."]

    def __init__(self):
        self.con = None
        self.progresso = lambda txt: None

    def abrir(self, p, log):
        pasta = p.get("plaxis_python")
        if pasta and Path(pasta).exists() and pasta not in sys.path:
            # mpl_toolkits é pacote de namespace: importado depois, o mplot3d viria do matplotlib da distribuição do
            # PLAXIS (outra versão) e quebraria a vista 3D da memória
            import mpl_toolkits.mplot3d  # noqa: F401
            sys.path.append(pasta)
        from .api import conectar
        self.senha = ler_senha(p)
        self.porta = int(p["plaxis_porta"])
        log(f"Conectando no PLAXIS Input (porta {self.porta})...")
        self.con = conectar(self.porta, self.senha)

    def fechar(self):
        self.con = None

    @staticmethod
    def assinatura(x):
        a = x["alt"]
        return tuple(round(a[k], 4) for k in ("L", "Sv", "Sh", "d", "i"))

    def premissas(self, p, der):
        pl = der.get("placa") or {}
        return [
            ["Programa", "PLAXIS 2D (2024.2), deformação plana (Plane strain), elementos de 15 nós (15-Noded)", "padrão"],
            ["Contorno (Model contour)", f"{br(p['k_frente'])}·H à frente do pé, {br(p['k_tras'])}·H atrás da ponta do "
             f"grampo mais longo, fundo {br(p['k_fundo'])}·H abaixo do pé", "seção 13"],
            ["Malha (Mesh)", p["malha"], "seção 12"],
            ["Modelos de solo (Soil model)", ", ".join(E.MODELOS_SOLO[p["modelos_solo"]]), "seção 12"],
            ["Hardening Soil", f"E50,ref = E; Eoed,ref = {br(p['hs_fator_Eoed'])}·E50,ref; Eur,ref = "
             f"{br(p['hs_fator_Eur'])}·E50,ref; m = {br(p['hs_m'])}; pref = {br(p['hs_pref'], 0)} kPa; "
             f"ν_ur = {br(p['hs_nu_ur'])}", "seção 12"] if "HS" in E.MODELOS_SOLO[p["modelos_solo"]] else None,
            ["Dilatância (Dilatancy angle ψ)", "ψ = máx(φ' − 30°; 0) em cada camada", "Bolton (1986)"],
            ["Módulo E (Eref)", "da tabela de solos ou E = α · K · N_SPT (Teixeira e Godoy, 1996)", "seção 3"],
            ["Grampo (Embedded beam row)", f"Lspacing = S_h; Diameter = D = {br(p['D_furo'], 3)} m; E = E_eq do aço + "
             "calda (seção 3); gamma = 0; Axial skin resistance Linear com T_skin,start = T_skin,end = aderência "
             "admissível total do grampo / L; F_max = 0; lateral Unlimited", "Guia de dimensionamento"],
            ["Paramento (Plate, Elastic)", f"EA = {br(pl.get('EA'), 0)} kN/m; EI = {br(pl.get('EI'), 1)} kN·m²/m; "
             f"w = {br(pl.get('w'), 3)} kN/m/m; ν = 0,2; um trecho por etapa de escavação", "seção 3"],
            ["Interface (Interface)", f"no lado do solo do paramento, Rinter = {br(p['R_inter'], 2)}", "seção 12"],
            ["Fase inicial (Initial phase)", "K0 procedure no terreno antes da escavação", "padrão"],
            ["Etapas (Staged construction)", "sobrecarga; para cada linha: escavação até z + S_v'/2 (sem passar do "
             "pé) e instalação do grampo e do trecho de paramento; escavação final até o pé; Safety", "geometria"],
            ["Água", "NA freático (Water level) da seção 5, sem fluxo" if p["na_modo"] == "com NA" else "sem NA",
             "seção 5"],
            ["Unit weight of water", f"{br(p['gamma_w'])} kN/m³", "seção 5"],
            ["FS", "redução de c-φ (Safety) com deslocamentos zerados; FS = ΣMsf no fim da fase", "padrão"],
        ]

    def rodar(self, item, p, der, pasta, log):
        from .extrair import extrair_caso
        s_i, g_i = self.con
        saida = []
        for ms in E.MODELOS_SOLO[p["modelos_solo"]]:
            ident = f"{item['alt']['id']}_{ms}"
            caso = MOD.montar_caso(p, item, der, ms, ident)
            dest = pasta / ident
            res = _ler(dest / "resultados.json")
            if res is None:
                info = _ler(dest / "modelo_info.json")
                if not (info and info.get("ok")):
                    t0 = time.time()
                    self.progresso(f"{ident}: montando o modelo e calculando as fases no PLAXIS ({ms})")
                    info = MOD.rodar_caso(s_i, g_i, caso, str(pasta), malha=E.MALHAS[p["malha"]])
                    log(f"    {ident}: cálculo {'OK' if info['ok'] else 'FALHOU'} em {time.time() - t0:.0f} s | FS = {info.get('FS')}")
                    if not info["ok"]:
                        log(f"    {info.get('erro', '')[:300]}")
                        saida.append(None)
                        continue
                try:
                    self.progresso(f"{ident}: lendo resultados e exportando imagens no Output")
                    res = extrair_caso(s_i, g_i, self.senha, str(dest))
                except Exception as e:  # noqa: BLE001
                    log(f"    extração falhou: {type(e).__name__}: {str(e)[:300]}")
                    saida.append(None)
                    continue
            else:
                log(f"    {ident}: já calculado")
            n = normalizar(res)
            n.update({"id": ident, "variante": ms, "principal": ms == E.MODELOS_SOLO[p["modelos_solo"]][0]})
            bm = item.get("manual") or {}
            n["linhas_memoria"] = []
            if bm.get("FS") and n.get("FS"):
                n["linhas_memoria"].append(["FS: cálculo manual (cunha/Bishop) × PLAXIS (redução c-φ)",
                                            f"{br(bm['FS'], 3)} × {br(n['FS'], 3)}",
                                            f"diferença {br((bm['FS'] - n['FS']) / n['FS'] * 100, 1)} %", "conferência"])
            saida.append(n)
        return saida


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def normalizar(res):
    """resultados.json do PLAXIS → FS, deslocamento máximo da face, recalque da crista e a curva ΣMsf."""
    fases = [f for f in res.get("fases", []) if "safety" not in f["nome"].lower()]
    fin = fases[-1] if fases else {}
    out = {"FS": res.get("FS"), "motivos": [], "avisos": []}
    face = fin.get("face") or {}
    out["u_max_mm"] = max(abs(u) for u in face["utot"]) * 1000 if face.get("utot") else None
    cr = fin.get("crista") or {}
    out["recalque_mm"] = max([-u for u in cr.get("uy", [])] + [0.0]) * 1000 if cr.get("uy") else None
    out["levantamento_mm"] = fin["levantamento_pe"] * 1000 if fin.get("levantamento_pe") is not None else None
    out["curva_msf"] = res.get("curva_msf")
    if face.get("y"):
        out["curva"] = {"y": face["y"], "utot_mm": [abs(u) * 1000 for u in face["utot"]],
                        "ux_mm": [abs(u) * 1000 for u in face["ux"]]}
    gr = fin.get("grampos") or {}
    if gr:
        out["N_grampos"] = {k: abs(v["N_max"]) for k, v in gr.items()}
        out["N_max_kN"] = max(out["N_grampos"].values())
        out["N_ao_longo"] = {k: (v["t"], [abs(x) for x in v["N"]]) for k, v in gr.items()}
    out["fases_crista"] = [(f["nome"], f["crista"]["x"], f["crista"]["uy"]) for f in fases if f.get("crista")]
    out["prints"] = res.get("prints") or []
    out["faltou"] = res.get("faltou", [])
    if out["faltou"]:
        out["avisos"].append(f"{len(out['faltou'])} resultado(s) não lido(s) do Output (ver resultados.json)")
    cm = out["curva_msf"]
    if cm and len(cm["msf"]) >= 4:
        fim = cm["msf"][-3:]
        if (max(fim) - min(fim)) / max(fim) > 0.01:
            out["avisos"].append("curva ΣMsf × deslocamento sem patamar claro no fim da fase Safety: aumente os "
                                 "passos (Max steps) e confira o FS")
    elif out["FS"]:
        out["avisos"].append("curva ΣMsf × deslocamento não lida: o patamar do FS não foi conferido")
    return out
