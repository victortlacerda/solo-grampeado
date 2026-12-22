"""Fluxo completo de um projeto de solo grampeado, igual para o PLAXIS e para o Slide:

    entradas → valores adotados → triagem manual de todos os arranjos (cunhas e Bishop com os grampos) →
    seleção (Pareto custo × FS) → programa (PLAXIS ou Slide) nas escolhidas → verificação → correção das
    reprovadas (rodada seguinte) → ranking → croquis e gráficos → memória de cálculo.

O "motor" (grampo/plaxis/motor.py ou grampo/slide/motor.py) só monta, calcula e lê um caso. Pode ser
interrompido: ao rodar de novo, o que já foi calculado é lido do disco.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from pathlib import Path

from . import alternativas as A
from . import croquis as CR
from . import entrada as E
from . import memoria as MEM

IGNORAR_NO_HASH = {"nome", "obra", "responsavel", "empresa", "cidade", "obs", "plaxis_senha", "slide_capturar_tela",
                   "plaxis_python", "plaxis_porta", "slide_aslide", "slide_exe", "slide_timeout",
                   "memoria_tipo", "modo", "L_unico", "Sv_unico", "Sh_unico", "d_unico", "i_unico", "v_LH", "v_S", "v_n", "v_Sh", "n_unico", "linhas_modo",
                   "v_d", "v_i", "pareto_max", "n_software", "rodadas"}  # mudam quais arranjos rodam, não o cálculo de cada uma
RAIZ = Path(__file__).resolve().parents[1]


def arquivar_se_mudou(p, pasta, log=print):
    """Se as entradas de cálculo mudaram desde a última execução, guarda os casos antigos em anterior_<data>."""
    dados = json.dumps({k: v for k, v in p.items() if k not in IGNORAR_NO_HASH}, sort_keys=True, default=str)
    h = hashlib.md5(dados.encode()).hexdigest()
    arq = pasta / "entradas.md5"
    antigo = arq.read_text().strip() if arq.exists() else None
    if antigo and antigo != h and ((pasta / "analisadas.json").exists() or (pasta / "casos").exists()):
        dest = pasta / time.strftime("anterior_%Y%m%d_%H%M%S")
        dest.mkdir()
        for nome in ("analisadas.json", "casos"):
            if (pasta / nome).exists():
                shutil.move(str(pasta / nome), str(dest / nome))
        log(f"As entradas mudaram desde a última execução: casos antigos guardados em {dest.name}")
    arq.write_text(h)


def pasta_projeto(p, programa):
    nome = re.sub(r"[^\w\-]+", "_", p.get("nome") or "projeto", flags=re.UNICODE).strip("_") or "projeto"
    return RAIZ / "resultados" / f"{nome}_{programa}"


def gravar_json(caminho, dados):
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def ler_json(caminho, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def verificar(res, p, fs_min, item=None):
    """Aprovação no programa: FS do programa ≥ FS_mín, deslocamento (PLAXIS) e as verificações que só o cálculo
    manual faz (deslizamento do bloco e paramento); no PLAXIS, também N_máx dos grampos ≤ R_T e N na cabeça ≤ T0
    admissível do paramento."""
    v = {"FS": res.get("FS"), "motivos": list(res.get("motivos") or []), "avisos": list(res.get("avisos") or []),
         "u_max_mm": res.get("u_max_mm"), "recalque_mm": res.get("recalque_mm"),
         "levantamento_mm": res.get("levantamento_mm")}
    if v["FS"] is None:
        v["motivos"].append("sem FS")
    elif v["FS"] < fs_min:
        v["motivos"].append("FS")
    if p.get("u_max_mm") and v["u_max_mm"] is not None and v["u_max_mm"] > p["u_max_mm"]:
        v["motivos"].append("deslocamento")
    m = [v["FS"] / fs_min] if v["FS"] else []
    if item:
        man = item["manual"]
        fsd = man["deslizamento"]["FS"]
        if fsd is not None:
            m.append(fsd / p["FS_deslizamento"])
            if fsd < p["FS_deslizamento"]:
                v["motivos"].append("deslizamento")
        if not man["paramento"]["ok_p"]:
            v["motivos"].append("punção do paramento")
        if not man["paramento"]["ok_f"]:
            v["motivos"].append("flexão do paramento")
        R_T = man["barra"]["R_T"]
        if res.get("N_max_kN") is not None and res["N_max_kN"] > R_T * 1.0001:
            v["motivos"].append("tração na barra (N do programa)")
        if res.get("N_max_kN"):
            m.append(R_T / res["N_max_kN"])
    if p.get("u_max_mm") and v["u_max_mm"]:
        m.append(p["u_max_mm"] / v["u_max_mm"])
    v["aprovado"] = not v["motivos"]
    v["margem_min"] = round(min(m), 3) if m else None
    return v


def _log_em_arquivo(log, arq):
    def f(*a):
        log(*a)
        try:
            with open(arq, "a", encoding="utf-8") as fh:
                fh.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
        except OSError:
            pass
    return f


def executar(projeto, motor=None, log=print, so_triagem=False, progresso=None, alternativas=None, separadas=False):
    """Roda o projeto inteiro. motor = None (ou so_triagem) faz só a parte manual. Devolve o resumo."""
    t0 = time.time()
    programa = motor.nome if motor else projeto.get("programa", "slide")
    from . import documento as DOC
    DOC.PROGRAMA = programa          # nomes do GEO5 na memória (geo5/nomes.py)
    p, erros = E.normalizar(dict(projeto, programa=programa))
    if erros:
        raise ValueError("Entradas com problema:\n- " + "\n- ".join(erros))
    if p.get("modo") == E.TRIAGEM:
        so_triagem, motor = True, None
    pasta = pasta_projeto(p, programa)
    pasta.mkdir(parents=True, exist_ok=True)
    log = _log_em_arquivo(log, pasta / "execucao.log")
    log(f"\n##### Execução iniciada em {time.strftime('%d/%m/%Y %H:%M:%S')} ({programa})")
    estado = {"inicio": t0, "etapa": "", "rodada": 0, "rodadas": p["rodadas"], "k": 0, "n": 0, "alt": "",
              "detalhe": "", "casos_feitos": 0, "seg_caso": None, "restantes_max": None, "eta_s": None}

    def prog(**kw):
        estado.update(kw)
        if estado["seg_caso"] and estado["restantes_max"] is not None:
            estado["eta_s"] = round(estado["restantes_max"] * estado["seg_caso"] + 60)
        if progresso:
            progresso(dict(estado, decorrido_s=round(time.time() - t0)))

    def etapa(txt):
        log(f"\n=== {txt}")
        prog(etapa=txt, detalhe="")
    arquivar_se_mudou(p, pasta, log)
    (pasta / "casos").mkdir(parents=True, exist_ok=True)
    E.gravar(p, pasta / "projeto.json")
    adot, der = E.derivados(p)
    fs_min = der["FS_min"]

    unica = p.get("modo") == E.UNICA
    etapa("1. Cálculo manual do arranjo (cunhas e Bishop com os grampos)" if unica else
          "1. Triagem manual de todos os arranjos (cunhas e Bishop com os grampos)")

    def avanco(k, n, dt):
        falta = dt / k * (n - k)
        prog(detalhe=f"{k} de {n} arranjos (falta cerca de {max(falta / 60, 1):.0f} min nesta etapa)")
    itens, total = A.triagem(p, E.grade(p), fs_min, log, avanco)
    A.gravar_csv(pasta / "triagem.csv", [A.linha_triagem(x) for x in itens], A.CAMPOS_TRIAGEM)
    log(f"Tabela da triagem: {pasta / 'triagem.csv'}")
    por_id = {x["alt"]["id"]: x for x in itens}

    analisadas = []
    if motor and not so_triagem:
        etapa(f"2. {motor.rotulo}: arranjos escolhidos")
        hist = ler_json(pasta / "analisadas.json", [])
        feitos = {h["id"]: h for h in hist}
        analisadas = list(hist)
        for h in hist:       # corrigidas de uma execução anterior: refaz o cálculo manual
            if h["id_alt"] not in por_id and h.get("alt"):
                x = A.avaliar(p, {k: h["alt"][k] for k in ("L", "Sv", "Sh", "d", "i")}, fs_min)
                por_id[x["alt"]["id"]] = x
        motor.progresso = lambda txt: prog(detalhe=txt)
        if unica:
            fila, n_rodadas = list(itens), 1
        else:
            n1 = max(p["n_software"], min(len(A.pareto(itens)), p.get("pareto_max", 12)))
            fila, n_rodadas = A.selecionar(itens, n1, assinatura=motor.assinatura), p["rodadas"]
        motor.abrir(p, log)
        tempos, vistos = [], set()
        try:
            for rodada in range(1, n_rodadas + 1):
                if not fila:
                    break
                log(f"\n--- Rodada {rodada}: {len(fila)} arranjo(s)")
                proximas = []
                for k, item in enumerate(fila, 1):
                    ida = item["alt"]["id"]
                    por_id[ida] = item
                    vistos.add(ida)
                    log(f"[{k}/{len(fila)}] {ida}: {item['descricao']}")
                    restam = (len(fila) - k + 1) + (n_rodadas - rodada) * (0 if unica else p["n_software"])
                    prog(rodada=rodada, k=k, n=len(fila), alt=ida, detalhe="", restantes_max=restam)
                    t_alt = time.time()
                    resultados = motor.rodar(item, p, der, pasta / "casos", log)
                    dt = time.time() - t_alt
                    if dt > 3:
                        tempos.append(dt)
                    prog(casos_feitos=estado["casos_feitos"] + 1, restantes_max=restam - 1,
                         seg_caso=round(sum(tempos) / len(tempos)) if tempos else None)
                    for res in resultados:
                        if res is None:
                            continue
                        v = verificar(res, p, fs_min, item)
                        log(f"    {res['id']}: FS = {E.br(v['FS'], 3) if v['FS'] else '—'} | "
                            f"{'APROVADA' if v['aprovado'] else 'reprovada: ' + ', '.join(v['motivos'])}")
                        reg = {"id": res["id"], "id_alt": ida, "rodada": rodada, "alt": item["alt"],
                               "variante": res.get("variante", ""), "principal": res.get("principal", True),
                               "res": res, "v": v, "custo": item["manual"]["custo"]["total"],
                               "FS_manual": item["manual"]["FS"]}
                        analisadas = [h for h in analisadas if h["id"] != res["id"]] + [reg]
                        feitos[res["id"]] = reg
                        gravar_json(pasta / "analisadas.json", analisadas)
                        if "FS" in v["motivos"] and res.get("principal", True) and not unica:
                            proximas += A.corrigir(p, item, v["FS"], fs_min)
                ja = set(vistos)
                geo_vistas, unicas = {motor.assinatura(por_id[i]) for i in ja if i in por_id}, []
                for x in proximas:
                    s = motor.assinatura(x)
                    if x["alt"]["id"] in ja or s in geo_vistas:
                        continue
                    geo_vistas.add(s)
                    unicas.append(x)
                    por_id[x["alt"]["id"]] = x
                unicas.sort(key=lambda x: x["manual"]["custo"]["total"])
                fila = unicas[:p["n_software"]]
                if fila:
                    log(f"Correção: {', '.join(x['alt']['id'] + ' (de ' + x['corrigida_de'] + ')' for x in fila)}")
        finally:
            motor.fechar()

    # ranking: no programa (principal) ou, sem programa, pela triagem manual
    if analisadas:
        linhas = [{"id_alt": h["id_alt"], "custo": h["custo"], "aprovado": h["v"]["aprovado"],
                   "margem_min": h["v"]["margem_min"]} for h in analisadas if h.get("principal", True)]
    else:
        linhas = [{"id_alt": x["alt"]["id"], "custo": x["manual"]["custo"]["total"], "aprovado": x["manual"]["ok"],
                   "margem_min": round(x["manual"]["robustez"], 3)} for x in itens]
    esc = {"arranjo_unico": itens[0]["alt"]["id"]} if unica else A.ranking(linhas)
    if not esc:
        log("\nNenhum arranjo aprovado: veja os motivos na memória e amplie as listas de arranjos (seção 8).")
        cand = sorted(linhas, key=lambda l: -(l.get("margem_min") or 0))
        if cand:
            esc = {"melhor_reprovada": cand[0]["id_alt"]}

    etapa("3. Croquis e gráficos")
    figs = desenhar(p, fs_min, esc, por_id, itens, analisadas, pasta, log)
    etapa("4. Memória de cálculo")
    tipo = p.get("memoria_tipo", E.MEM_COMPLETA)
    arqs = {}
    if tipo in (E.MEM_COMPLETA, E.MEM_AS_DUAS):
        arqs = MEM.gerar(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta,
                         so_triagem or not motor, log, linhas_rank=linhas)
    if tipo in (E.MEM_SIMPLES, E.MEM_AS_DUAS):
        a2 = MEM.gerar_simplificada(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta, log,
                                    linhas_rank=linhas)
        if arqs:
            arqs.update({f"{k} simplificada": v for k, v in a2.items() if k != "triagem"})
        else:
            arqs = a2
    resumo = montar_resumo(p, programa, itens, total, analisadas, esc, por_id, arqs, pasta, time.time() - t0)
    gravar_json(pasta / "resumo.json", resumo)
    log(f"\nPronto em {time.time() - t0:.0f} s. Memória: {arqs.get('html')}")
    return resumo


def desenhar(p, fs_min, esc, por_id, itens, analisadas, pasta, log):
    """Figuras: por escolhida (seção, fatias, poropressão, FS por método, deslocamentos) e gerais (FS × n, hb, b;
    custo × FS)."""
    pf = pasta / "figuras"
    pf.mkdir(parents=True, exist_ok=True)
    figs = {"_geral": []}
    try:
        if p.get("modo") != E.UNICA:
            figs["_geral"] += CR.graficos_gerais(p, fs_min, itens, analisadas, por_id, pf)
    except Exception as e:  # noqa: BLE001
        log(f"  gráficos gerais falharam: {type(e).__name__}: {e}")
    for chave, ida in esc.items():
        item = por_id.get(ida)
        if not item:
            continue
        try:
            res = [h for h in analisadas if h["id_alt"] == ida]
            figs[chave] = CR.figuras_alternativa(p, fs_min, item, res, pf, prefixo=chave)
        except Exception as e:  # noqa: BLE001
            log(f"  croqui de {chave} falhou: {type(e).__name__}: {e}")
    return figs


def alternativas_calculadas(p, programa):
    pasta = pasta_projeto(p, programa)
    hist = ler_json(pasta / "analisadas.json", [])
    resumo = ler_json(pasta / "resumo.json", {}) or {}
    nomes = {"mais_economica": "mais econômica", "equilibrada": "equilibrada", "mais_conservadora": "mais conservadora"}
    papel = {e["id"]: nomes.get(k, k) for k, e in (resumo.get("escolhas") or {}).items()}
    desc = {a["id_alt"]: a.get("descricao", "") for a in resumo.get("analisadas") or []}
    lista = [{"id": h["id_alt"], "custo": h.get("custo"), "aprovada": h["v"]["aprovado"], "FS": h["v"]["FS"],
              "margem": h["v"]["margem_min"], "motivos": h["v"]["motivos"], "variantes": [h.get("variante")],
              "rodada": h.get("rodada"), "descricao": desc.get(h["id_alt"], ""), "papel": papel.get(h["id_alt"], "")}
             for h in hist if h.get("principal", True)]
    return {"pasta": str(pasta), "alternativas": lista}


def montar_resumo(p, programa, itens, total, analisadas, esc, por_id, arqs, pasta, dt):
    def rel(x):
        try:
            return str(Path(x).relative_to(RAIZ)).replace("\\", "/")
        except (ValueError, TypeError):
            return None
    tab = []
    for h in analisadas:
        it = por_id.get(h["id_alt"]) or {}
        tab.append({"id": h["id"], "id_alt": h["id_alt"], "variante": h.get("variante"), "rodada": h["rodada"],
                    "descricao": it.get("descricao", ""), "custo": h["custo"], "FS": h["v"]["FS"],
                    "FS_manual": h.get("FS_manual"), "governa": h["res"].get("governa"),
                    "u_max_mm": h["v"]["u_max_mm"], "recalque_mm": h["v"]["recalque_mm"],
                    "aprovado": h["v"]["aprovado"], "motivos": h["v"]["motivos"]})
    if not analisadas:
        for x in sorted(itens, key=lambda x: x["manual"]["custo"]["total"]):
            tab.append({"id": x["alt"]["id"], "id_alt": x["alt"]["id"], "variante": "triagem", "rodada": 0,
                        "descricao": x["descricao"], "custo": x["manual"]["custo"]["total"], "FS": x["manual"]["FS"],
                        "FS_manual": x["manual"]["FS"], "aprovado": x["manual"]["ok"], "motivos": x["manual"]["motivos"]})
    return {"programa": programa, "nome": p["nome"], "pasta": rel(pasta), "combinacoes": total, "fecham":
            sum(1 for x in itens if x["manual"]["ok"]), "analisadas": tab,
            "escolhas": {k: {"id": v, "descricao": (por_id.get(v) or {}).get("descricao", "")} for k, v in esc.items()},
            "arquivos": {k: rel(v) for k, v in arqs.items() if v}, "segundos": round(dt)}
