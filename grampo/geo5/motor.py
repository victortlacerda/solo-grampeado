"""Motor GEO5 2024 do solo grampeado: para cada arranjo escolhido, roda o GEO5 Slope Stability com os grampos
(Nails) e normaliza o resultado (fluxo.py).

O modelo é o mesmo do app (face, camadas, NA, sobrecarga e contorno). Cada linha de grampos entra como
Nail do GEO5, da cabeça na face, com o comprimento e a inclinação do arranjo, espaçamento S_h e as resistências do
app: Rt = R_T da barra, Tp = t_adm (aderência por metro; o GEO5 aceita um valor por grampo: a menor t_adm das camadas
que o grampo atravessa) e Rf = R_F do paramento. Duas análises de Spencer com a otimização do GEO5:
* superfície circular, partindo do círculo crítico (com grampos) do cálculo manual do app;
* superfície poligonal, partindo da cunha plana crítica do cálculo manual (9 pontos do pé da face à saída).
Governa o menor FS. Configuração "Brasil" do GEO5 (FS exigido 1,50).

O GEO5 não tem API: o programa gera o arquivo GEO5 XML, abre o Slope Stability, importa, calcula, exporta o
relatório em texto e salva o arquivo nativo (.gst) para conferir.
"""
from __future__ import annotations

import json
import math
import os
import time
import traceback
from pathlib import Path

from .. import entrada as E
from .. import geometria as G
from .. import verificacoes as V
from . import nailed as NL
from . import talude as TL
from .driver import PASTA_PADRAO, Geo5

br = E.br


def pasta_geo5(p):
    return p.get("geo5_pasta") or os.environ.get("GEO5_PASTA") or PASTA_PADRAO


def _y_terreno(ter, x):
    for (x1, y1), (x2, y2) in zip(ter, ter[1:]):
        if x1 - 1e-9 <= x <= x2 + 1e-9 and x2 > x1:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return ter[-1][1] if x > ter[-1][0] else ter[0][1]


def _x_cruza(ter, yb):
    """x onde o terreno (que sobe da esquerda para a direita) atinge a cota yb pela primeira vez num trecho em subida."""
    for (x1, y1), (x2, y2) in zip(ter, ter[1:]):
        if y2 > y1 and y1 - 1e-9 <= yb <= y2 + 1e-9:
            return x1 + (x2 - x1) * (yb - y1) / (y2 - y1)
    return None


def modelo_geo5(p, item):
    g = item.get("geo") or G.caso(p, item["alt"])
    xmin, ymin, xmax, _ = g["contorno"]
    X = lambda x: round(x - xmin, 4)            # noqa: E731  GEO5: x a partir da borda esquerda
    Z = lambda y: round(y - ymin, 4)            # noqa: E731  GEO5: z a partir do fundo do modelo
    ter = [(float(x), float(y)) for x, y in g["terreno"]]
    interfaces = [[(X(x), Z(y)) for x, y in ter]]
    y_pe = min(y for _, y in ter)
    atrib = []
    cams = g["camadas"]
    for k, c in enumerate(cams):
        yb = c["y_base"]
        if k < len(cams) - 1:
            if yb < y_pe - 1e-6:
                interfaces.append([(X(xmin), Z(yb)), (X(xmax), Z(yb))])
            else:
                xc = _x_cruza(ter, yb)
                if xc is not None:
                    interfaces.append([(X(xc), Z(yb)), (X(xmax), Z(yb))])
        ym = (c["y_topo"] + max(yb, ymin)) / 2
        atrib.append((X(xmax - 0.05 * (xmax - xmin)), Z(ym), k))
    agua = [(X(x), Z(y)) for x, y in g["nivel_agua"]] if g.get("nivel_agua") else None
    sob = []
    s = g.get("sobrecarga")
    if s and s["q"] > 0:
        sob.append({"x0": X(s["x1"]), "comprimento": s["x2"] - s["x1"], "q": s["q"]})
    t_adm, barra, par = V.capacidades(p, g["alt"])
    grampos = []
    for gr in g["grampos"]:
        (x1, y1), (x2, y2) = gr["cabeca"], gr["ponta"]
        cruza = [c["i"] for c in cams if c["y_base"] < max(y1, y2) and c["y_topo"] > min(y1, y2)]
        grampos.append({"nome": gr["nome"], "x": X(x1), "z": Z(y1), "L": gr["L"], "alfa": gr["i"], "s": g["alt"]["Sh"],
                        "Rt": barra["R_T"], "Tp": min(t_adm[i] for i in cruza), "Rf": par["R_F"]})
    lem = item["manual"]["lem"]["circulo"]
    xc, yc, R = lem["xc"], lem["yc"], lem["R"]
    x1, x2 = float(lem["x1"]), float(lem["x2"])
    a = [math.atan2(_y_terreno(ter, x) - yc, x - xc) for x in (x1, x2)]
    if a[0] > a[1]:
        a[0] -= 2 * math.pi
    pol = [(xc + R * math.cos(t), yc + R * math.sin(t)) for t in [a[0] + (a[1] - a[0]) * i / 8 for i in range(9)]]
    pol[0], pol[-1] = (x1, _y_terreno(ter, x1)), (x2, _y_terreno(ter, x2))   # pontas exatamente sobre o terreno
    cu = item["manual"]["lem"].get("cunha")
    if cu:            # poligonal: parte da cunha plana crítica do cálculo manual (pé da face até a saída na crista)
        (xa, ya), (xb, yb) = (cu["xe"], cu["ye"]), (cu["xs"][0], cu["xs"][1])
        pol = [(xa + (xb - xa) * i / 8, ya + (yb - ya) * i / 8) for i in range(9)]
    analises = [{"superficie": "circular", "metodo": "Spencer", "circulo": (X(xc), Z(yc), R)},
                {"superficie": "poligonal", "metodo": "Spencer", "pontos": [(round(X(x), 2), round(Z(y), 2))
                                                                           for x, y in pol]}]
    solos = [{"nome": c["nome"], "gamma": c["gamma"], "gamma_sat": c["gamma_sat"], "c": c["c"], "phi": c["phi"]}
             for c in cams]
    return {"solos": solos, "interfaces": interfaces, "atribuicoes": atrib, "agua": agua, "sobrecargas": sob,
            "tirantes": [], "estacas": [], "grampos": grampos, "analises": analises, "z_fundo": 0.0, "xmin": xmin, "ymin": ymin}


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def rodar_talude(modelo, dest, pasta_exe, log):
    xml = dest / "slope_stability.xml"
    TL.gerar_xml(modelo, xml)
    g = Geo5("slope_stability", pasta_exe, log=lambda *a: None).abrir()
    try:
        g.importar_xml(xml)
        g.abrir_analise_talude()
        for k in range(1, len(modelo["analises"]) + 1):
            g.analisar_talude(k)
        txt = g.exportar_relatorio(dest / "slope_stability_relatorio.txt")
        try:
            g.salvar_como(dest / "slope_stability.gst")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .gst: {e})")
    finally:
        g.fechar()
    return TL.ler_relatorio(Path(txt).read_text(encoding="utf-8-sig"))


class MotorGeo5:
    nome = "geo5"
    rotulo = "GEO5 2024"
    descricao_metodo = ("GEO5 Slope Stability, equilíbrio limite pelo método de Spencer (forças e momentos), com a "
                        "otimização do GEO5 em duas buscas: superfície circular e poligonal, as duas partindo do "
                        "círculo crítico do cálculo manual. Os grampos entram como Nails (força limitada pela "
                        "resistência da barra Rt, pelo arrancamento Tp e pela cabeça Rf). Governa o menor FS. "
                        "Configuração \"Brasil\" do GEO5. O Slope Stability não calcula deslocamento.")
    limitacoes = ["GEO5 Slope Stability: o equilíbrio limite não calcula deslocamento nem considera a sequência de "
                  "escavação.",
                  "GEO5 Nails: um único Tp por grampo (o app usa a menor t_adm das camadas que ele atravessa).",
                  "GEO5 Slope Stability: a otimização parte de uma superfície; com várias camadas fracas o mínimo "
                  "global pode estar longe dela (compare com o cálculo manual).",
                  "GEO5: sem API; o programa gera o GEO5 XML e opera a janela do GEO5 (não mexa no GEO5 enquanto roda)."]

    def __init__(self):
        self.progresso = lambda txt: None

    def abrir(self, p, log):
        self.pasta_exe = pasta_geo5(p)
        if not (Path(self.pasta_exe) / "SlopeStability_5_EN.exe").exists():
            raise RuntimeError(f"Não achei o GEO5 Slope Stability em {self.pasta_exe}. Indique a pasta com --geo5.")
        log(f"GEO5 2024 em {self.pasta_exe}")

    def fechar(self):
        pass

    @staticmethod
    def assinatura(x):
        a = x["alt"]
        return tuple(round(a[k], 4) for k in ("L", "Sv", "Sh", "d", "i"))

    def premissas(self, p, der):
        return [
            ["Programa", "GEO5 2024 Slope Stability, por arquivo GEO5 XML", "sem API oficial"],
            ["Configuração (Settings)", "\"Brasil\" do GEO5: situação permanente (o relatório do GEO5 compara com 1,50; o app aprova com o FS mínimo da entrada)", "GEO5"],
            ["Método", "Spencer; superfície circular e poligonal com otimização (Optimization)", "padrão"],
            ["Superfície inicial", "círculo crítico e cunha plana crítica, com grampos, do cálculo manual do app",
             "cálculo manual"],
            ["Grampos (Nails)", "um por linha, cabeça na face, comprimento e inclinação do arranjo; spacing = S_h",
             "seção 6"],
            ["Tension strength Rt", "R_T = f_yk·A_ef / FS_t da barra do arranjo", "seção 6"],
            ["Pull out resistance Tp", "t_adm por metro; um valor por grampo: a menor das camadas que ele atravessa",
             "seção 6"],
            ["Nail head strength Rf", "R_F = mín(R_FP; R_FF) / FS_par do paramento", "seção 7"],
            ["Materiais", "Mohr-Coulomb; γ acima do NA e γsat abaixo", "seção 3"],
            ["Água", "GWT na mesma linha do NA do app (o GEO5 usa o seu γw)" if p["na_modo"] == "com NA" else
             "sem NA", "seção 5"],
            ["Sobrecarga", f"Strip, permanente, {br(p['q'], 0)} kPa" if p["q"] > 0 else "nenhuma", "seção 2"],
            ["Contorno", "o mesmo do modelo do app", "seção 13"],
            ["GEO5 Nailed Slope", "mesmo arranjo, levado pelo Sheeting Check (Copy data / Paste data into new "
             "project): estabilidade interna (cunha plana e superfície quebrada, com Optimization of slip surface), "
             "capacidade dos grampos e o bloco grampeado verificado como muro (tombamento e deslizamento)",
             "seções 6 e 8"],
            ["Nailed Slope: grampos", "um tipo por combinação de Rt, Tp e Rf (Tp = menor t_adm das camadas atravessadas); "
             "junta do paramento a meia distância entre linhas (exigência do programa) e, na última linha, no fundo",
             "seção 6"],
            ["Nailed Slope: capacidade de carga da base", (f"Input bearing capacity: R = {br(p['q_ult_base'], 0)} kPa "
             "(capacidade última informada na seção 9; o GEO5 compara a tensão na base com R / FS)")
             if p.get("q_ult_base") else "não verificada (capacidade última da fundação não informada na seção 9)",
             "seção 9"],
        ]

    def rodar(self, item, p, der, pasta, log):
        ident = item["alt"]["id"]
        dest = Path(pasta) / ident
        dest.mkdir(parents=True, exist_ok=True)
        res = _ler(dest / "resultados.json")
        if res and res.get("status") == "OK":
            log(f"    {ident}: já calculado")
        else:
            res = {"id": ident, "status": "FALHOU"}
            t0 = time.time()
            try:
                modelo = modelo_geo5(p, item)
                res["modelo"] = modelo
                self.progresso(f"{ident}: Slope Stability com Nails (Spencer circular e poligonal)")
                res["analises"] = rodar_talude(modelo, dest, self.pasta_exe, log)
                res["status"] = "OK" if any(a.get("FS") for a in res["analises"]) else "FALHOU"
                if res["status"] != "OK":
                    res["erro"] = "o relatório do GEO5 não trouxe FS"
            except Exception as e:  # noqa: BLE001
                res["erro"] = f"{type(e).__name__}: {e}"
                res["traceback"] = traceback.format_exc()[-3000:]
            (dest / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")
            log(f"    {ident}: {res['status']} em {time.time() - t0:.0f} s")
            if res["status"] != "OK":
                log("    " + res["erro"][:300])
                return [None]
        if "nailed" not in res:
            res["nailed"] = self._nailed(item, p, dest, log)
            (dest / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")
        an = [a for a in res["analises"] if a.get("FS")]
        g = min(an, key=lambda a: a["FS"])
        m = res["modelo"]
        n = {"id": ident, "variante": "GEO5", "principal": True, "FS": g["FS"], "motivos": [], "avisos": [],
             "governa": f"Spencer, superfície {g['superficie']}"}
        for a in res["analises"]:
            if not a.get("FS"):
                n["avisos"].append(f"GEO5 Slope Stability: Spencer, superfície {a['superficie']}: o GEO5 não achou "
                                   "solução (o FS vem da outra análise)")
        if g.get("pontos"):
            n["superficie"] = [(x + m["xmin"], z + m["ymin"]) for x, z in g["pontos"]]
        n["fs_metodos"] = [[a["superficie"], "Spencer", a["FS"]] for a in an]
        n["linhas_memoria"] = [["Superfície que governa", n["governa"], "", ""]]
        for a in res["analises"]:
            n["linhas_memoria"].append([f"GEO5 Slope Stability: Spencer, superfície {a['superficie']} (otimizada)",
                                        f"FS = {br(a['FS'], 2)}" if a.get("FS") else "sem FS", f"≥ {br(der['FS_min'])}",
                                        ""])
        bm = item.get("manual") or {}
        if bm.get("FS"):
            dif = (bm["FS"] - g["FS"]) / g["FS"] * 100
            n["linhas_memoria"].append(["Cálculo manual com grampos × GEO5 (Spencer)", f"{br(bm['FS'], 3)} × {br(g['FS'], 3)}",
                                        f"diferença {br(dif, 1)} %", "conferência"])
        n["linhas_memoria"] += self._linhas_nailed(res.get("nailed") or {}, bm, p)
        return [n]

    def _nailed(self, item, p, dest, log):
        """GEO5 Nailed Slope com o mesmo arranjo: estabilidade interna e o bloco grampeado como muro. Não é
        obrigatório: se falhar, o resultado do Slope Stability continua valendo e a memória diz o motivo."""
        if not (Path(self.pasta_exe) / "NailedSlope_5_EN.exe").exists():
            return {"status": "sem programa", "erro": "NailedSlope_5_EN.exe não está na pasta do GEO5"}
        alt = {k: item["alt"][k] for k in ("L", "Sv", "Sh", "d", "i")}
        t0 = time.time()
        try:
            g = G.caso(p, alt)
            cs = NL.caso_nailed(p, g, V.capacidades(p, alt))
            self.progresso(f"{item['alt']['id']}: Nailed Slope (estabilidade interna e bloco como muro)")
            try:
                r = NL.rodar_nailed(cs, dest, self.pasta_exe, log)
            except NL.ErroGeo5 as e:          # mensagem passageira do GEO5 ao digitar a tabela: uma nova tentativa
                log(f"    Nailed Slope: {e}; tentando de novo")
                r = NL.rodar_nailed(cs, dest, self.pasta_exe, log)
            r.update(status="OK" if r.get("interna") or r.get("deslizamento") else "FALHOU", dados=cs)
        except Exception as e:  # noqa: BLE001
            r = {"status": "FALHOU", "erro": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:]}
        log(f"    {item['alt']['id']}: Nailed Slope {r['status']} em {time.time() - t0:.0f} s")
        return r

    @staticmethod
    def _linhas_nailed(r, bm, p):
        if not r:
            return []
        if r.get("status") != "OK":
            return [["GEO5 Nailed Slope", "não rodou", (r.get("erro") or "")[:160], ""]]
        out = []
        for a in (r.get("dados") or {}).get("avisos", []):
            out.append(["GEO5 Nailed Slope: simplificação", a, "", ""])
        it = r.get("interna") or {}
        if it.get("FS"):
            out.append(["GEO5 Nailed Slope: estabilidade interna (cunha plana otimizada)",
                        f"FS = {br(it['FS'], 2)} (cunha a {br(it['angulo'], 1)}°, origem a {br(it['z_origem'], 2)} m)",
                        f"≥ {br(it['FS_req'], 2)} (GEO5)", "ok" if it.get("ok") else "não atende"])
        qb = r.get("quebrada")
        if qb:
            out.append(["GEO5 Nailed Slope: estabilidade interna (superfície quebrada otimizada)",
                        f"FS = {br(qb['FS'], 2)}" if qb.get("FS") else "o GEO5 não achou a superfície",
                        f"≥ {br(qb['FS_req'], 2)} (GEO5)" if qb.get("FS") else "", ("ok" if qb.get("ok") else
                        "não atende") if qb.get("FS") else ""])
        gr = r.get("grampos") or {}
        if gr.get("linhas"):
            gm = max(gr["linhas"], key=lambda x: x["T"] / x["R"] if x["R"] else 0)
            out.append(["GEO5 Nailed Slope: capacidade dos grampos (empuxo ativo × k_n = "
                        f"{br(gr['kn'], 2)})", f"grampo {gm['n']}: T = {br(gm['T'], 1)} kN ≤ R = {br(gm['R'], 1)} kN "
                        f"({br(100 * gr['uso_max'], 0)} %)", "R = mín(Rt; Tp·l), pelo GEO5",
                        "ok" if gr.get("ok") else "não atende"])
            if (bm or {}).get("T_max"):
                out.append(["Força máxima no grampo: cálculo manual (superfície crítica) × GEO5 Nailed Slope",
                            f"{br(bm['T_max'], 1)} × {br(gm['T'], 1)} kN", "o GEO5 usa o empuxo ativo reduzido; o "
                            "app usa a força mobilizada na superfície crítica", "conferência"])
        bs = r.get("base") or {}
        if p.get("q_ult_base") and bs.get("sigma") is not None:
            out.append(["GEO5 Nailed Slope: capacidade de carga da base do bloco",
                        f"σ = {br(bs['sigma'], 1)} kPa; R informado = {br(p['q_ult_base'], 0)} kPa"
                        + (f"; FS = {br(bs['FS'], 2)}" if bs.get("FS") is not None else ""),
                        f"≥ {br(bs['FS_req'], 2)} (GEO5)" if bs.get("FS_req") else "",
                        "ok" if bs.get("ok") else "não atende"])
        elif not p.get("q_ult_base"):
            out.append(["GEO5 Nailed Slope: capacidade de carga da base do bloco", "não verificada",
                        "capacidade última da fundação não informada (seção 9)", ""])
        tb = r.get("tombamento") or {}
        if tb.get("FS"):
            out.append(["GEO5 Nailed Slope: bloco grampeado como muro, tombamento",
                        f"FS = {br(tb['FS'], 2)} (M_res {br(tb['M_res'], 0)} / M_tomb {br(tb['M_tomb'], 0)} kN·m/m)",
                        f"≥ {br(tb['FS_req'], 2)} (GEO5)", "ok" if tb.get("ok") else "não atende"])
        ds = r.get("deslizamento") or {}
        if ds.get("FS"):
            out.append(["GEO5 Nailed Slope: bloco grampeado como muro, deslizamento",
                        f"FS = {br(ds['FS'], 2)} (H_res {br(ds['H_res'], 1)} / H_at {br(ds['H_at'], 1)} kN/m)",
                        f"≥ {br(p['FS_deslizamento'], 2)} (app)", "ok" if ds["FS"] >= p["FS_deslizamento"] else "não atende"])
            da = (bm or {}).get("deslizamento") or {}
            if da.get("FS"):
                out.append(["Deslizamento do bloco: cálculo do app × GEO5 Nailed Slope",
                            f"{br(da['FS'], 2)} × {br(ds['FS'], 2)}",
                            "o app usa Rankine sem atrito no tardoz; o GEO5 usa Coulomb (configuração Brasil), "
                            "com componente vertical do empuxo", "conferência"])
        return out
