"""Motor Slide 6.0: gera os .slim (busca circular e não circular), calcula com o aslidew.exe, lê o .s01 e
normaliza o resultado de um arranjo de grampos (usado por fluxo.py).

O caso só fica OK depois de conferir que o .s01 foi gravado depois do cálculo, que o FS foi lido para os métodos
pedidos e que houve superfícies válidas.
"""
from __future__ import annotations

import json
import math
import time
import traceback
from pathlib import Path

from .. import entrada as E
from . import modelo as MOD
from .registro import Registro

br = E.br
NOMES = {"ordinary/fellenius": "Fellenius", "bishop simplified": "Bishop simplificado",
         "janbu simplified": "Janbu simplificado", "janbu corrected": "Janbu corrigido", "spencer": "Spencer",
         "corp of eng#1": "Corps #1", "corp of eng#2": "Corps #2", "corps of engineers #1": "Corps #1",
         "corps of engineers #2": "Corps #2", "lowe-karafiath": "Lowe-Karafiath",
         "gle/morgenstern-price": "GLE / Morgenstern-Price"}
# Fellenius e Bishop simplificado só equilibram momentos em torno do centro de um círculo: numa superfície não
# circular o resultado não vale.
ROT = {"circular": "circular", "nao_circular": "não circular"}
SO_CIRCULAR = {"ordinary/fellenius", "bishop simplified"}


def ler(slim):
    m = MOD.C.membros(slim)
    if ".s01" not in m:
        raise RuntimeError(f"{slim}: sem resultado (.s01). O cálculo não rodou.")
    return MOD.C.ler_resultado(m[".s01"]), MOD.C.ler_modelo(m[".sli"])


def rodar_caso(caso, aslide, timeout, pasta):
    """Gera, calcula e lê as duas buscas. Grava modelo_info.json e resultados.json."""
    pasta.mkdir(parents=True, exist_ok=True)
    reg = Registro(caso["id"])
    out = {"id": caso["id"], "caso": caso, "buscas": {}}
    try:
        for busca in MOD.BUSCAS:
            slim = pasta / f"modelo_{busca}.slim"
            MOD.gerar(caso, busca, slim, reg)
            dt = MOD.C.calcular(Path(aslide), slim, timeout)
            res, mod = ler(slim)
            faltam = [m for m in MOD.METODOS_PEDIDOS if m not in res["minimos"]]
            if faltam:
                reg.erro(f"{busca}: FS não lido para {faltam}")
            sem_validas = [m for m, (ok, _) in res["contadores"].items() if ok == 0]
            if sem_validas:
                reg.aviso(f"{busca}: nenhuma superfície válida em {sem_validas}")
            metodos = {}
            for m, v in res["minimos"].items():
                if v["fs"] <= 0 or (busca != "circular" and m in SO_CIRCULAR):
                    continue
                sup = []
                for x, y in res["fatias"].get(m, []):
                    if not sup or math.hypot(x - sup[-1][0], y - sup[-1][1]) > 1e-9:
                        sup.append((x, y))
                av = MOD.C.conferir(mod, v)
                metodos[m] = {"nome": NOMES.get(m, m), "FS": v["fs"], "superficie": sup, "avisos": av,
                              "circulo": {k: v[k] for k in ("xc", "yc", "r") if k in v},
                              "contadores": res["contadores"].get(m)}
            out["buscas"][busca] = {"segundos": round(dt, 1), "metodos": metodos}
        reg.info["status"] = "OK" if not reg.info["erros"] else "FALHOU"
    except Exception as e:  # noqa: BLE001
        reg.erro(f"{type(e).__name__}: {e}")
        reg.info["traceback"] = traceback.format_exc()[-3000:]
        reg.info["status"] = "FALHOU"
    reg.gravar(pasta)
    out["status"], out["erros"], out["avisos"] = reg.info["status"], reg.info["erros"], reg.info["avisos"]
    (pasta / "resultados.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return out


def governa(out):
    g = None
    for busca, b in out["buscas"].items():
        for chave in MOD.METODOS_RIGOROSOS:
            m = b["metodos"].get(chave)
            if m and (g is None or m["FS"] < g["FS"]):
                g = {"busca": busca, "metodo": chave, "FS": m["FS"], "dados": m}
    return g


class MotorSlide:
    nome = "slide"
    rotulo = "Slide"
    descricao_metodo = ("equilíbrio limite: governa o menor FS entre Spencer e GLE/Morgenstern-Price (métodos "
                        "rigorosos, com equilíbrio de forças e momentos), nas buscas circular (Grid Search) e não "
                        "circular (Path Search + Optimize); Bishop, Janbu e os demais métodos aparecem como "
                        "informação (Fellenius e Bishop simplificado só na busca circular, porque só valem para "
                        "círculo). Os grampos entram como Soil Nail (força ativa, limitada pela aderência atrás e à frente da "
                        "superfície, pela capacidade da barra e pela capacidade da cabeça). O Slide não calcula deslocamento.")
    limitacoes = ["Slide: o equilíbrio limite não calcula deslocamento nem considera a sequência de escavação; a "
                  "verificação de cada etapa de escavação (grampo ainda não instalado) fica para o PLAXIS."]

    def abrir(self, p, log):
        self.aslide = p["slide_aslide"]
        if not str(self.aslide).endswith(".py") and not Path(self.aslide).exists():
            raise RuntimeError(f"Não achei o motor do Slide: {self.aslide} (ajuste na seção 10)")
        log(f"Motor do Slide: {self.aslide}")

    def fechar(self):
        pass

    @staticmethod
    def assinatura(x):
        a = x["alt"]
        return tuple(round(a[k], 4) for k in ("L", "Sv", "Sh", "d", "i"))

    def premissas(self, p, der):
        gr = ("x de (pé − 1,5·H) a (crista + 1,0·H), y da crista a crista + 2·H, 20 × 20 (regra do app)"
              if p["grelha_modo"] == "regra do app" else
              f"x de {br(p['grelha_x1_H'])}·H a crista + {br(p['grelha_x2_H'])}·H, y de {br(p['grelha_y1_H'])}·H a "
              f"{br(p['grelha_y2_H'])}·H, {p['grelha_n']} × {p['grelha_n']}")
        ad = ("Material Dependent: t_adm de cada camada (seção 3)" if p["slide_aderencia"].startswith("por material")
              else "única: a menor t_adm das camadas (seção 3)")
        return [
            ["Programa", "Slide 6.0 pelo aslidew.exe (arquivo .slim gerado pelo programa)", "slide2-automacao"],
            ["Métodos", "9 do Slide 6.0; governa o menor entre Spencer e GLE/Morgenstern-Price (half-sine)", "padrão"],
            ["Busca circular (Grid Search)", f"grelha de centros {gr}; Radius Increment = {p['raios']}", "seção 10"],
            ["Busca não circular", "Path Search com Optimize Surfaces", "padrão"],
            ["Profundidade mínima (Minimum Depth)", f"{br(E.prof_minima(p)[0])} m nas duas buscas ({E.prof_minima(p)[1]})", "seção 10"],
            ["Fatias (Slices)", str(p["fatias"]), "seção 10"],
            ["Direção", "right to left (terreno contido à direita, escavação à esquerda)", "geometria"],
            ["Materiais", "Mohr-Coulomb; Unit Weight = γ natural acima do NA e Saturated Unit Weight = γ saturado "
             "abaixo", "seção 3"],
            ["Grampos (Support Type)", "Soil Nail, um por linha, da cabeça (na face) à ponta", "LAZARTE et al. (2015)"],
            ["Force Application", "Active (método A)" if p["slide_forca"] == "ativa" else "Passive", "seção 12"],
            ["Out-of-Plane Spacing", "S_h do arranjo", "seção 6"],
            ["Tensile Capacity", "R_T = f_yk·A_ef / FS_t da barra do arranjo", "seção 6"],
            ["Plate Capacity", "R_F = mín(R_FP; R_FF) / FS_par do paramento", "seção 7"],
            ["Bond Strength", ad, "seção 6"],
            ["Água", "Water Table (Hu = 1, u = γw · altura vertical até o NA)" if p["na_modo"] == "com NA" else
             "sem NA", "seção 5"],
            ["Unit Weight of Water", f"{br(p['gamma_w'])} kN/m³", "seção 5"],
            ["Sobrecarga", f"Distributed Load de {br(p['q'], 0)} kPa de crista + {br(p['q_x1'])} m a crista + "
             f"{br(p['q_x2'])} m" if p["q"] > 0 else "nenhuma", "seção 2"],
            ["Contorno (External Boundary)", f"{br(p['k_frente'])}·H à frente do pé, {br(p['k_tras'])}·H atrás da "
             f"ponta do grampo mais longo, fundo {br(p['k_fundo'])}·H abaixo do pé", "seção 13"],
        ]

    def rodar(self, item, p, der, pasta, log):
        ident = item["alt"]["id"]
        caso = MOD.montar_caso(p, item, ident)
        dest = pasta / ident
        out = None
        try:
            out = json.loads((dest / "resultados.json").read_text(encoding="utf-8"))
            if out.get("status") != "OK":
                out = None
            else:
                log(f"    {ident}: já calculado")
        except (OSError, ValueError):
            pass
        if out is None:
            t0 = time.time()
            getattr(self, "progresso", lambda t: None)(f"{ident}: buscas circular e não circular no Slide")
            out = rodar_caso(caso, self.aslide, int(p["slide_timeout"]), dest)
            log(f"    {ident}: {out['status']} em {time.time() - t0:.0f} s")
            if out["status"] != "OK":
                log("    " + "; ".join(out["erros"])[:300])
                return [None]
        g = governa(out)
        n = {"id": ident, "variante": "Slide", "principal": True, "FS": g["FS"] if g else None, "motivos": [],
             "avisos": list(out.get("avisos", []))}
        if not g:
            n["motivos"].append("sem superfície válida")
            return [n]
        n["governa"] = f"{NOMES.get(g['metodo'])}, busca {ROT[g["busca"]]}"
        n["superficie"] = g["dados"]["superficie"]
        for a in g["dados"].get("avisos") or []:
            n["avisos"].append(f"{n['governa']}: {a}")
        bis = (out["buscas"].get("circular") or {}).get("metodos", {}).get("bishop simplified")
        n["FS_bishop_slide"] = bis["FS"] if bis else None
        n["linhas_memoria"] = [["Superfície que governa", n["governa"], "", ""]]
        n["fs_metodos"] = [[ROT[bu], NOMES.get(m, m), v["FS"]] for bu, b in out["buscas"].items()
                           for m, v in b["metodos"].items()]
        n["contadores"] = {ROT[bu]: {NOMES.get(m, m): v.get("contadores") for m, v in b["metodos"].items()}
                           for bu, b in out["buscas"].items()}
        for busca, b in out["buscas"].items():
            fs = {NOMES.get(m, m): v["FS"] for m, v in b["metodos"].items()}
            if fs:
                n["linhas_memoria"].append([f"FS por método, busca {ROT[busca]}",
                                            "; ".join(f"{k} {br(v, 3)}" for k, v in sorted(fs.items(), key=lambda x: x[1])),
                                            "", "informação"])
        ci = ((item.get("manual") or {}).get("lem") or {}).get("circulo") or {}
        if bis and ci.get("FS"):
            dif = (ci["FS"] - bis["FS"]) / bis["FS"] * 100
            n["linhas_memoria"].append(["Bishop simplificado com grampos: cálculo manual × Slide (busca circular)",
                                        f"{br(ci['FS'], 3)} × {br(bis['FS'], 3)}", f"diferença {br(dif, 1)} %",
                                        "conferência"])
        return [n]
