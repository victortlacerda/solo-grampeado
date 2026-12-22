"""Arquivo GEO5 XML só com o perfil (solos, camadas, sobrecarga e nível d'água), para levar ao Nailed Slope.

O Nailed Slope não importa XML. O caminho é: o Sheeting Check importa este XML (File > Import > GEO5 XML file
into data), copia os dados (Edit > Copy data) e o Nailed Slope cola num projeto novo (Edit > Paste data into new
project), que leva Project, Settings, Soils, Surcharge, Earthquake, Profile, Assign, Terrain e Water.

O arquivo parte de modelos/sheeting_check_brasil.xml, exportado do próprio GEO5 2024 com o conjunto de
configurações "Brasil". A parede e o módulo kh do modelo não vão para o Nailed Slope."""
from __future__ import annotations

import copy
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

COMPRIMENTO_INICIAL = 5.0     # comprimento da parede num projeto novo do Earth Pressures (m)
MODELO = Path(__file__).resolve().parent / "modelos" / "sheeting_check_brasil.xml"

SOLO_NAO_COESIVO = "{84BCBB38-8265-46BA-BC75-F152554A0131}"
AGUA_NENHUMA = "{A3F291EC-3AAA-405B-83AF-47C27E8A7EE9}"
AGUA_ATRAS_E_FRENTE = "{F1A31325-F3B6-4E9F-8FCA-94EBA41F6482}"
P = {"nome": "{33027492-63DC-4DF8-B6F6-32E8684791DF}", "gamma": "{A50F5DE8-A901-4678-85BB-65CAEC97423A}",
     "phi": "{78DEC8FD-F834-49DD-9691-6E142E273EBC}", "c": "{43BE2714-22C7-41CE-BA21-41F8BCD5915E}",
     "delta": "{25723172-C57E-476F-9954-BCA9955F58A4}", "tipo": "{84DC9D28-B755-43BC-A165-362E8299E705}",
     "nu": "{809AD64F-A0F3-4E71-AC98-7C4D33CE606A}", "gamma_sat": "{06F4DC89-878F-4044-BED5-0587E7881493}",
     "recalque": "{E02BC29B-02A9-4435-A76F-FEC32416B9E1}", "Eoed": "{9EFDD245-438C-4E78-9F2C-096096EE0B68}"}
RECALQUE_EOED = "{CC5AB7A5-DDAE-4431-8A62-A67879398EBC}"   # Settlement analysis: input Eoed


def num(v, unidade=None, casas=2):
    s = f"{v:.{casas}f}".replace(".", ",")
    return f"{s}[{unidade}]" if unidade else s


def numE(v, unidade):
    return f"{v:.3E}".replace(".", ",") + f"[{unidade}]"


def guid():
    return "{" + str(uuid.uuid4()).upper() + "}"


def _val(e, tag, valor):
    x = e.find(tag)
    if x is None:
        raise KeyError(f"{e.tag}/{tag} não existe no modelo do GEO5")
    x.set("Value", valor)


def gerar_xml(c, destino):
    """c: caso normalizado (caso.normalizar). Uma etapa só, com o terreno da frente no topo (o Earth Pressures
    calcula um lado só; a frente vira um caso à parte, caso.frente)."""
    arv = ET.parse(MODELO)
    raiz = arv.getroot()
    solos = raiz.find("Soils")
    molde = solos.find("Soil")
    solos.clear()
    solos.set("Comment", f"Count: {len(c['camadas'])}")
    ids = []
    for cm in c["camadas"]:
        s = copy.deepcopy(molde)
        s.set("GUID", guid())
        ids.append(s.get("GUID"))
        pr = {x.get("GUID"): x for x in s.find("Params")}
        pr[P["nome"]].set("String", cm["nome"])
        pr[P["gamma"]].set("Float", numE(cm["gamma"], "Force_kN/Length_m^3"))
        pr[P["gamma_sat"]].set("Float", numE(cm["gamma_sat"], "Force_kN/Length_m^3"))
        pr[P["phi"]].set("Float", numE(cm["phi"], "Angle_deg"))
        pr[P["c"]].set("Float", numE(cm["c"], "Stress_kPa"))
        pr[P["delta"]].set("Float", numE(0.0, "Angle_deg"))       # parede lisa (δ = 0), como nos apps
        if "nu" in cm:
            pr[P["nu"]].set("Float", numE(cm["nu"], "Dimensionless"))
        pr[P["tipo"]].set("Enum", SOLO_NAO_COESIVO)                # repouso: K0 = 1 − sen φ
        pr[P["tipo"]].set("EnumComment", "cohesionless")
        # a configuração Brasil só importa o solo com o módulo oedométrico (erro E514 sem ele)
        prs = s.find("Params")
        i_tipo = list(prs).index(pr[P["tipo"]])
        for k, (chave, atrib) in enumerate(((P["recalque"], {"Comment": "Settlement analysis", "Enum": RECALQUE_EOED,
                                                              "EnumComment": "input E\\_oed\\-"}),
                                            (P["Eoed"], {"Comment": "Oedometric modulus",
                                                         "Float": numE(cm["Eoed"] / 1000.0, "Stress_MPa")}))):
            if chave not in pr:
                prs.insert(i_tipo + 1 + k, ET.Element("Param", {"GUID": chave, **atrib}))
        solos.append(s)
    stages = raiz.find("Stages")
    st = copy.deepcopy(stages.find("Stage"))
    stages.clear()
    stages.set("Comment", "Count: 1")
    st.set("Comment", "No. 1")
    st.set("GUID", guid())
    sc = st.find("Surcharges1D")
    s1 = sc.find("Surcharge1D")
    if c["q"] > 0:
        sc.set("Comment", "Stage: 1, Count: 1")
        s1.set("GUID", guid())
        _val(s1, "Name", "q")
        _val(s1, "Surcharge_Value_q1", num(c["q"], "Force_kN/Length_m^2"))
    else:
        sc.remove(s1)
        sc.set("Comment", "Stage: 1, Count: 0")
    an = st.find("Anchors1D")
    for x in list(an):
        an.remove(x)
    an.set("Comment", "Stage: 1, Count: 0")
    pf = st.find("Profile1D")
    mi = copy.deepcopy(pf[0])
    pf.clear()
    z = 0.0
    for cm, gid in zip(c["camadas"], ids):
        q = copy.deepcopy(mi)
        q.set("Z", num(z))
        q.set("Soil", gid)
        pf.append(q)
        z += cm["espessura"]
    w = st.find("Water1D")
    if c["zw"] >= c["L"]:
        w.find("Water1D_Type").set("InputType", AGUA_NENHUMA)
        w.find("Water1D_Type").set("Comment", "water_none")
    else:
        w.find("Water1D_Type").set("InputType", AGUA_ATRAS_E_FRENTE)
        w.find("Water1D_Type").set("Comment", "water_impermeable2")
        _val(w, "Water1D_DepthBehind", num(c["zw"], "Length_m"))
        # na frente, abaixo da ponta: o GEO5 mostra a água inteira do lado considerado (sem descontar a da frente)
        _val(w, "Water1D_DepthFront", num(max(c["L"], COMPRIMENTO_INICIAL), "Length_m"))
    _val(st.find("FrontFace1D"), "FrontFace1D_DepthTerrain", num(0.0, "Length_m"))
    for tag in ("Earthquake1D", "CalculationParamsPhase", "Terrain1D", "Water1D", "FrontFace1D", "PressureDetermPhase"):
        x = st.find(tag)
        if x is not None:
            x.set("Comment", "Stage: 1")
    for tag in ("AppliedForcesSheeting1D", "Supports1D", "Props1D"):
        x = st.find(tag)
        if x is not None:
            x.set("Comment", f"Stage: 1, Count: {len(x)}")
    st.attrib.pop("Name", None)
    stages.append(st)
    destino = Path(destino)
    arv.write(destino, encoding="utf-8", xml_declaration=True)
    return destino
