"""Monta, calcula e salva um arranjo de solo grampeado no PLAXIS 2D a partir de um caso (montar_caso).

Comandos herdados do app da cortina atirantada (projeto, unidades, contorno, soilmat MC, polygon, waterlevel, mesh,
gotostages, phase, Safety, SumMsf, save e ativação dos clusters na fase inicial: validados no PLAXIS 2D 2024.2
real). [não testado] no PLAXIS real, para o solo grampeado: HS, placa do paramento em trechos, interfaces,
embedded beam row com resistência linear e desativação dos clusters de escavação. Cada comando tenta as grafias
conhecidas e grava no log qual funcionou.

Modelagem (Guia de dimensionamento do autor; FERNANDES; FERNANDES; PORTO, 2024): grampo = embedded beam row
(Lspacing = S_h, E equivalente aço + calda, Diameter = D do furo, T_skin linear igual ao t_adm médio ao longo do
grampo, sem resistência de ponta, lateral ilimitada); paramento = placa elástica (EA, EI e w do concreto projetado).
Fases: K0 procedure no terreno antes da escavação, sobrecarga, e para cada linha de grampos uma escavação até meia
distância abaixo da linha seguida da instalação do grampo e do trecho de paramento; escavação final até o pé;
Safety (redução c-φ).
"""
from __future__ import annotations

import json
import math
import os
import time

from .. import geometria as G
from .. import verificacoes as V
from .api import ErroPlaxis, achar, ativar, definir, desativar, nome_de, opcional, tentar, valor


def etapas(g):
    """Cotas de escavação: até z_k + S_v'/2 abaixo de cada linha (sem passar do pé) e a escavação final até −H.
    Cada etapa leva os grampos cuja cabeça ficou acima da cota."""
    H, zs = g["H"], g["linhas"]["z"]
    sv = g["linhas"]["Sv_real"]
    cotas, out = [], []
    for k, z in enumerate(zs):
        y = -min(z + sv / 2, H)
        if not cotas or y < cotas[-1] - 1e-6:
            cotas.append(round(y, 6))
            out.append({"cota": round(y, 6), "grampos": [g["grampos"][k]["nome"]]})
        else:
            out[-1]["grampos"].append(g["grampos"][k]["nome"])
    if cotas[-1] > -H + 1e-6:
        out.append({"cota": -H, "grampos": []})
    return out


def montar_caso(p, item, der, modelo_solo, ident):
    g = item.get("geo") or G.caso(p, item["alt"])
    a = g["alt"]
    cams = []
    for c in g["camadas"]:
        d = der["camadas"][c["i"]]
        cams.append(dict(c, E=d["E"], psi=d["psi"], nu=p["camadas"][c["i"]]["nu"], Rinter=p["R_inter"]))
    t_adm, barra, par = V.capacidades(p, a)
    from ..lem import Grampos
    gro = Grampos(g, t_adm, barra["R_T"], par["R_F"], a["Sh"])
    gramp = []
    for x, gl in zip(g["grampos"], gro.lista):
        Bt = float(gl["B"][-1])                        # aderência total do grampo (kN)
        gramp.append({"nome": x["nome"], "p1": x["cabeca"], "p2": x["ponta"], "L": x["L"], "Tskin": Bt / x["L"],
                      "s": a["Sh"]})
    et = etapas(g)
    tb = math.tan(math.radians(g["beta"]))
    face = [(round((g["H"] + e["cota"]) * tb, 6), e["cota"]) for e in et]
    return {"id": ident, "descricao": item.get("descricao", ""), "modelo_solo": modelo_solo, "H": g["H"], "xc": g["xc"],
            "beta": g["beta"], "contorno": g["contorno"], "terreno": g["terreno"], "camadas": cams,
            "nivel_agua": g["nivel_agua"], "sobrecarga": g["sobrecarga"], "gamma_w": g["gamma_w"],
            "etapas": et, "cortes_y": [e["cota"] for e in et[:-1]], "face": [(round(g["xc"], 6), 0.0)] + face,
            "grampos": gramp, "E_eq": der["E_eq"][a["d"]], "D_furo": p["D_furo"], "placa": der["placa"],
            "R_T": barra["R_T"], "Sh": a["Sh"],
            "HS": {"fator_Eoed": p["hs_fator_Eoed"], "fator_Eur": p["hs_fator_Eur"], "m": p["hs_m"],
                   "pref": p["hs_pref"], "nu_ur": p["hs_nu_ur"]}}


def regioes(caso):
    g = {"contorno": caso["contorno"], "terreno": caso["terreno"], "camadas": caso["camadas"], "xc": caso["xc"]}
    return G.regioes(g, caso["cortes_y"], incluir_escavado=True)


class GrampoPlaxis:
    def __init__(self, s_i, g_i, malha=0.05, max_passos=1000):
        self.s_i, self.g_i = s_i, g_i
        self.malha, self.max_passos = malha, max_passos
        self.log = []
        self.nomes = {}

    def _solo(self, m, modelo, HSp):
        g, log = self.g_i, self.log
        hs = modelo == "HS"
        mat = g.soilmat()
        definir(log, mat, "Identification", f"{m['chave']}_{'HS' if hs else 'MC'}")
        if hs:
            tentar(log, "SoilModel HS", lambda: mat.setproperties("SoilModel", 3),
                   lambda: mat.setproperties("SoilModel", "Hardening soil"))
        else:
            tentar(log, "SoilModel MC", lambda: mat.setproperties("SoilModel", 2))
        definir(log, mat, "DrainageType", "Drained")
        definir(log, mat, "gammaUnsat", m["gamma"])
        definir(log, mat, "gammaSat", m["gamma_sat"])
        if hs:
            e50 = m["E"]
            definir(log, mat, "E50ref", e50, ("E50Ref",))
            definir(log, mat, "EoedRef", e50 * HSp["fator_Eoed"], ("Eoedref", "EOedRef"))
            definir(log, mat, "EurRef", e50 * HSp["fator_Eur"], ("Eurref", "EURRef"))
            definir(log, mat, "powerm", HSp["m"], ("m", "Powerm"))
            opcional(log, "nuUR", lambda: definir(log, mat, "nuUR", HSp["nu_ur"], ("nu_ur", "NuUR")))
            opcional(log, "pRef", lambda: definir(log, mat, "pRef", HSp["pref"], ("Pref", "pref")))
        else:
            definir(log, mat, "ERef", m["E"], ("Eref",))
            definir(log, mat, "nu", m["nu"])
        definir(log, mat, "cRef", max(m["c"], 0.1), ("cref",))
        definir(log, mat, "phi", m["phi"])
        definir(log, mat, "psi", m["psi"])
        if m["Rinter"] < 1:
            opcional(log, f"Rinter {m['chave']}",
                     lambda: (definir(log, mat, "InterfaceStrengthDetermination", "Manual",
                                      ("InterfaceStrength", "Strength")),
                              definir(log, mat, "Rinter", m["Rinter"])))
        return mat

    def _placa_mat(self, p):
        g, log = self.g_i, self.log
        pm = g.platemat()
        definir(log, pm, "Identification", "Paramento")
        opcional(log, "MaterialType placa", lambda: definir(log, pm, "MaterialType", "Elastic", ("PlateType",)))
        opcional(log, "isotrópica", lambda: definir(log, pm, "IsIsotropic", True, ("Isotropic",)))
        definir(log, pm, "EA1", p["EA"], ("EA",))
        definir(log, pm, "EI", p["EI"])
        definir(log, pm, "w", p["w"])
        opcional(log, "nu placa", lambda: definir(log, pm, "StructNu", p["nu"], ("nu", "Nu", "StructNu12")))
        return pm

    def _grampo_mat(self, t, caso):
        g, log = self.g_i, self.log
        bm = tentar(log, "material embedded beam", lambda: g.embeddedbeammat(), lambda: g.embeddedbeamrowmat())
        definir(log, bm, "Identification", f"Grampo_{t['nome']}")
        opcional(log, "MaterialType grampo", lambda: definir(log, bm, "MaterialType", "Elastic"))
        definir(log, bm, "E", caso["E_eq"], ("Eref", "E1"))
        definir(log, bm, "gamma", 0.0, ("Gamma", "w"))
        definir(log, bm, "Lspacing", t["s"], ("LSpacing",))
        definir(log, bm, "Diameter", caso["D_furo"], ("D",))
        opcional(log, "atrito linear", lambda: definir(log, bm, "AxialSkinResistance", "Linear",
                                                        ("SkinResistance", "Distribution")))
        definir(log, bm, "TSkinStartMax", t["Tskin"], ("TskinStartMax", "Tskinstartmax"))
        definir(log, bm, "TSkinEndMax", t["Tskin"], ("TskinEndMax", "Tskinendmax"))
        opcional(log, "lateral ilimitada", lambda: definir(log, bm, "LateralResistance", "Unlimited"))
        opcional(log, "Fmax = 0", lambda: definir(log, bm, "Fmax", 0.0, ("FbaseMax", "Fbasemax")))
        return bm

    def construir(self, caso):
        g, log = self.g_i, self.log
        self.s_i.new()
        tentar(log, "plane strain / 15 nós",
               lambda: g.setproperties("ModelType", "Plane strain", "ElementType", "15-Noded"),
               lambda: (setattr(g.Project, "ModelType", "Plane strain"), setattr(g.Project, "ElementType", "15-Noded")))
        tentar(log, "unidades", lambda: g.setproperties("UnitForce", "kN", "UnitLength", "m", "UnitTime", "day",
                                                        "WaterWeight", caso["gamma_w"]))
        opcional(log, "título", lambda: g.setproperties("Title", caso["id"]))
        xmin, ymin, xmax, ymax = caso["contorno"]
        g.SoilContour.initializerectangular(xmin, ymin, xmax, ymax)
        mats = {c["chave"]: self._solo(c, caso["modelo_solo"], caso["HS"]) for c in caso["camadas"]}

        g.gotostructures()
        self.solos_esc = {}
        for r in regioes(caso):
            solo = achar(g.polygon(*r["pts"]), "Soil")
            tentar(log, "atribuir material", lambda s=solo, n=r["material"]: s.setproperties("Material", mats[n]),
                   lambda s=solo, n=r["material"]: g.setmaterial(s, mats[n]))
            if r["escavado"]:
                self.solos_esc.setdefault(r["etapa"], []).append(solo)
        self.nomes["solos_escavacao"] = {k: [nome_de(s) for s in v] for k, v in sorted(self.solos_esc.items())}

        # paramento: um trecho de placa por etapa de escavação (da crista para baixo)
        pm = self._placa_mat(caso["placa"])
        self.placas, self.interfaces = [], {}
        for k, (a, b) in enumerate(zip(caso["face"], caso["face"][1:])):
            pl = achar(g.plate(a, b), "Plate")
            tentar(log, "material placa", lambda pl=pl: pl.setproperties("Material", pm),
                   lambda pl=pl: setattr(pl, "Material", pm))
            self.placas.append(pl)
            itf = opcional(log, "interface do lado do solo", lambda a=a, b=b: achar(g.neginterface(a, b), "Interface"))
            if itf is not None:
                self.interfaces[k] = itf
        self.nomes["placas"] = [nome_de(x) for x in self.placas]
        self.nomes["interfaces"] = {k: nome_de(v) for k, v in self.interfaces.items()}

        self.grampos = {}
        for t in caso["grampos"]:
            bm = self._grampo_mat(t, caso)
            emb = achar(tentar(log, "embedded beam", lambda t=t: g.embeddedbeam(t["p1"], t["p2"]),
                               lambda t=t: g.embeddedbeamrow(t["p1"], t["p2"])), "Embedded")
            tentar(log, f"material {t['nome']}", lambda e=emb, m=bm: e.setproperties("Material", m),
                   lambda e=emb, m=bm: setattr(e, "Material", m))
            opcional(log, f"cabeça rígida na placa {t['nome']}",
                     lambda e=emb: definir(log, e, "Connection", "Rigid", ("ConnectionType",)))
            self.grampos[t["nome"]] = emb
        self.nomes["grampos"] = {k: nome_de(v) for k, v in self.grampos.items()}

        sc = caso.get("sobrecarga")
        self.carga = None
        if sc and sc["q"]:
            ya, yb = (G.y_topo(caso["terreno"], x) for x in (sc["x1"], sc["x2"]))
            self.carga = achar(g.lineload((sc["x1"], ya), (sc["x2"], yb)), "LineLoad")
            tentar(log, "qy da sobrecarga", lambda: definir(log, self.carga, "qy_start", -sc["q"], ("qy_start_ref", "qy")))
            opcional(log, "qy_end", lambda: definir(log, self.carga, "qy_end", -sc["q"], ("qy_end_ref",)))
            self.nomes["sobrecarga"] = nome_de(self.carga)

        wl = None
        if caso.get("nivel_agua"):
            g.gotoflow()
            wl = g.waterlevel(*caso["nivel_agua"])
            if isinstance(wl, (list, tuple)):
                wl = wl[0]

        g.gotomesh()
        tentar(log, "gerar malha", lambda: g.mesh(self.malha), lambda: g.mesh())

        g.gotostages()
        fi = g.InitialPhase
        definir(log, fi, "DeformCalcType", "K0 procedure", ("CalculationType",))

        def _ativar_solos():   # validado no 2024.2: clusters criados por script nascem inativos
            solos = list(g.Soils)
            if not solos:
                raise ErroPlaxis("g.Soils vazio")
            for s_ in solos:
                g.activate(s_, fi)
            return len(solos)
        self.nomes["solos_ativados"] = tentar(log, "ativar solos na fase inicial", _ativar_solos,
                                              lambda: g.activate(g.Soils, fi))
        if wl is not None:
            tentar(log, "NA global",
                   lambda: g.Water.GlobalWaterLevel.__setitem__(fi, wl),
                   lambda: g.setglobalwaterlevel(wl, fi),
                   lambda: g.makeglobal(wl),
                   lambda: setattr(g.Water, "GlobalWaterLevel", wl))
        fases = []

        def nova(anterior, ident, reset=False):
            f = g.phase(anterior)
            opcional(log, f"nome {ident}", lambda: definir(log, f, "Identification", ident))
            opcional(log, "iter manual", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
            opcional(log, "max passos", lambda: f.Deform.setproperties("MaxSteps", self.max_passos))
            if reset:
                opcional(log, "zerar deslocamentos", lambda: f.Deform.setproperties("ResetDisplacementsToZero", True))
            fases.append((ident, f))
            return f

        f, n = fi, 1
        if self.carga is not None:
            f = nova(f, f"F{n:02d}_sobrecarga")
            n += 1
            ativar(log, g, self.carga, f, "sobrecarga")
        # cada etapa numa fase só: escava a faixa e instala o concreto projetado e os grampos dela. Com o corte
        # livre numa fase à parte, a faixa sem contenção desaba no PLAXIS quando a altura passa da crítica do solo
        # (ex.: c' = 5 kPa, φ' = 25°, q = 10 kPa: ≈ 0,7 m), e o modelo não chega à geometria final
        for k, et in enumerate(caso["etapas"]):
            rot = "_".join(et["grampos"]) or "paramento"
            f = nova(f, f"F{n:02d}_escavacao_{abs(et['cota']):.2f}m_{rot}",
                     reset=(n == 1 or (k == 0 and self.carga is not None)))
            n += 1
            for s_ in self.solos_esc.get(k, []):
                desativar(log, g, s_, f, f"cluster de escavação {k + 1}")
            ativar(log, g, self.placas[k], f, f"paramento trecho {k + 1}")
            if k in self.interfaces:
                opcional(log, "ativar interface", lambda i=self.interfaces[k], f=f: ativar(log, g, i, f))
            for nome in et["grampos"]:
                ativar(log, g, self.grampos[nome], f, f"grampo {nome}")
        fs = nova(f, f"F{n:02d}_safety", reset=True)
        definir(log, fs, "DeformCalcType", "Safety", ("CalculationType",))
        opcional(log, "passos safety", lambda: fs.Deform.setproperties("MaxSteps", self.max_passos))
        opcional(log, "passos guardados safety", lambda: fs.setproperties("MaxStepsStored", 250),
                 lambda: setattr(fs, "MaxStepsStored", 250))
        self.fases = fases
        self.nomes["fases"] = [i for i, _ in fases]
        return fases

    def calcular(self):
        t0 = time.time()
        tentar(self.log, "calcular", lambda: self.g_i.calculate())
        res = []
        for ident, f in self.fases:
            r = {"fase": ident, "resultado": str(valor(getattr(f, "CalculationResult", None)))}
            try:
                r["LogInfo"] = str(valor(f.LogInfo))
            except Exception:  # noqa: BLE001
                pass
            if ident.endswith("safety"):
                r["SumMsf"] = opcional(self.log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            res.append(r)
        return res, round(time.time() - t0, 1)


def rodar_caso(s_i, g_i, caso, pasta_resultados, malha=0.05):
    pasta = os.path.join(pasta_resultados, caso["id"])
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p2dx"))
    m = GrampoPlaxis(s_i, g_i, malha=malha)
    info = {"id": caso["id"], "caso": caso, "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        m.construir(caso)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["fases_calc"], info["t_calc_s"] = m.calcular()
        tentar(m.log, "salvar resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
        fs = [r.get("SumMsf") for r in info["fases_calc"] if r.get("SumMsf")]
        info["FS"] = fs[-1] if fs else None
        ruins = [r for r in info["fases_calc"] if r["resultado"] not in ("1", "OK", "True")]
        info["ok"] = not ruins
        if ruins:
            r0 = ruins[0]
            info["erro"] = (f"fase {r0['fase']} não calculou (resultado {r0['resultado']}, LogInfo {r0.get('LogInfo')}); "
                            f"{len(ruins)} fase(s) sem resultado")
    except Exception as e:  # noqa: BLE001
        info["ok"] = False
        info["erro"] = f"{type(e).__name__}: {e}"[:2000]
    info["nomes"] = m.nomes
    info["log_api"] = m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
