"""Entradas do projeto de contenção em solo grampeado: lista única de campos (rótulo, unidade, padrão, explicação)
usada pela interface HTML, pelo modo terminal e pela memória. Também calcula os valores ADOTADOS pelo programa (os
que o usuário não digita), sempre com a fórmula, para aparecerem na tela e na memória.

Convenções: unidades kN, m, kPa; x horizontal com o PÉ da face em x = 0, a escavação à esquerda (x < 0, cota
y = −H) e o terreno contido à direita, com a crista da face em y = 0; profundidades z positivas para baixo a partir
da cota da crista (z = −y). A massa escorrega da direita para a esquerda (right to left no Slide).

Um projeto é um dicionário {chave: valor} com as chaves de CAMPOS, mais duas tabelas:
    "camadas":  [{nome, tipo, espessura, gamma, gamma_sat, c, phi, NSPT, qs, E, nu}, ...] de cima para baixo
    "sondagem": [{prof, N}, ...]  (opcional, só no PLAXIS: N_SPT para estimar E)

Referências: LAZARTE et al. (2015) = FHWA GEC-7 (Soil nail walls reference manual); ABNT NBR 16920-2:2021;
ABNT NBR 11682:2009; ORTIGÃO (1997); ORTIGÃO e SAYÃO (2000); Guia de dimensionamento de solo grampeado do autor.
"""
from __future__ import annotations

import copy
import json
import math

from . import terreno as T
from pathlib import Path

GRUPOS = [
    ("projeto", "1. Identificação", "Nome do projeto e do responsável. Vão para a capa da memória de cálculo."),
    ("geometria", "2. Escavação e sobrecarga",
     "Altura da escavação, inclinação da face, terreno acima da crista e sobrecarga. No modo programa sem otimizador "
     "você informa aqui também o arranjo dos grampos (seção 6); nos outros dois ele vem das listas da aba Arranjos e "
     "otimizador."),
    ("solo", "3. Camadas de solo",
     "Uma linha por camada, de cima para baixo, a partir da cota da crista, com os parâmetros efetivos e o N_SPT "
     "médio (para o atrito lateral q_s do grampo). As camadas são horizontais; a última vai até o fundo do modelo. "
     "q_s de ensaio: se houver ensaio de arrancamento na camada, digite o valor medido (kPa); em branco, o programa "
     "usa a correlação com o N_SPT escolhida na seção 6."),
    ("sondagem", "4. Sondagem (N_SPT)",
     "Opcional. Perfil de N_SPT da sondagem (golpes dos 30 cm finais), profundidade a partir da cota da crista. Se "
     "ficar vazio, vale o N_SPT de cada camada. Usado só para estimar o módulo E (Teixeira e Godoy, 1996)."),
    ("agua", "5. Nível d'água", "Linha freática (Water Table no Slide; Water level no PLAXIS) e peso da água."),
    ("grampos", "6. Grampos",
     "Barra, furo, atrito lateral e posição das linhas. As linhas de grampos são distribuídas igualmente entre a "
     "1.ª linha e a última, pelo espaçamento vertical máximo S_v (S_v' ≤ S_v) ou pelo número de linhas que você "
     "escolher (conta em 'Calculado pelo programa')."),
    ("paramento", "7. Paramento de concreto projetado",
     "Espessura, concreto, tela e placa da cabeça. Entra na verificação à punção e à flexão (LAZARTE et al., 2015, "
     "cap. 6) e na capacidade da cabeça do grampo (Plate Capacity no Slide)."),
    ("variar", "8. Arranjos a estudar (triagem) e otimizador",
     "Nos modos só triagem e programa com otimizador. Cada combinação destas listas vira um arranjo de grampos, "
     "calculado à mão (cunhas planas e Bishop simplificado com os grampos) em segundos. Os melhores (custo × fator "
     "de segurança) vão para o programa; os reprovados voltam corrigidos nas rodadas seguintes. Escreva os valores "
     "separados por vírgula."),
    ("criterios", "9. Critérios de aceitação", "Fatores de segurança mínimos de cada verificação e deslocamento máximo."),
    ("manual", "10. Cálculo manual (triagem)", "Busca das superfícies do cálculo manual: cunhas planas e círculos."),
    ("precos", "11. Preços unitários (R$)", "Usados só para comparar alternativas. Troque pelos do seu orçamento."),
    ("plaxis", "12. PLAXIS 2D", "Conexão com o PLAXIS 2D Input (servidor de scripts) e opções do modelo de elementos finitos."),
    ("slide", "12. Slide", "Motor de cálculo do Slide (aslidew.exe) e opções do equilíbrio limite."),
    ("contorno", "13. Contorno do modelo", "Até onde vai o modelo à frente da face, atrás das pontas dos grampos e abaixo do pé."),
]

TIPOS_SOLO = {   # Teixeira e Godoy (1996): E = α · K · N_SPT ; K em MPa
    "areia com pedregulho": (3, 1.10), "areia": (3, 0.90), "areia siltosa": (3, 0.70), "areia argilosa": (3, 0.55),
    "silte arenoso": (5, 0.45), "silte": (5, 0.35), "silte argiloso": (5, 0.25),
    "argila arenosa": (7, 0.30), "argila siltosa": (7, 0.20), "argila": (7, 0.20),
    "solo residual (silte arenoso)": (5, 0.45), "rocha alterada / saprolito": (3, 0.90),
}
PROF_Z1 = "igual à profundidade da 1.ª linha (z1)"
PROF_INF = "informada"
ALFA_E = {"basalto e diabásio": 1.2, "granito e gnaisse": 1.0, "calcário": 0.9, "arenito": 0.7}
MODELOS_SOLO = {"MC": ["MC"], "HS": ["HS"], "MC e HS": ["MC", "HS"]}
MALHAS = {"very coarse (0,1)": 0.1, "coarse (0,067)": 0.067, "medium (0,05)": 0.05, "fine (0,035)": 0.035,
          "very fine (0,025)": 0.025}
NIVEIS = ["alto", "médio", "baixo"]
# NBR 11682:2009, Tabela 3: fator de segurança mínimo para deslizamentos.
FS_NBR11682 = {"alto": {"alto": 1.5, "médio": 1.5, "baixo": 1.4},
               "médio": {"alto": 1.5, "médio": 1.4, "baixo": 1.3},
               "baixo": {"alto": 1.4, "médio": 1.3, "baixo": 1.2}}
# Correlações de q_s (kPa) com o N_SPT (SEVERO et al., 2024; Guia de dimensionamento, eq. 3 e 4)
QS_ORT97 = "Ortigão (1997): q_s = 50 + 7,5·N"
QS_ORS00 = "Ortigão e Sayão (2000): q_s = 67 + 60·ln N"
QS_MENOR = "menor das duas correlações"
# Deslocamento (LAZARTE et al., 2015, com base no Clouterre): (δh/H)_i e C por tipo de solo
DESLOC = {"rocha alterada / solo rijo": (1 / 1000, 0.8), "solo arenoso": (1 / 500, 1.25), "solo fino": (1 / 333, 1.5)}
E_ACO = 210e6        # kPa, módulo do aço (NBR 6118, 8.3.6)
GAMMA_ACO = 78.5     # kN/m³ (NBR 6118, 8.3.3) → 7850 kg/m³
TRIAGEM = "só triagem (cálculo manual, sem o programa)"
UNICA = "programa sem otimizador (arranjo único)"
OTIM = "programa com otimizador"
MODOS_ANTIGOS = {}
MEM_COMPLETA, MEM_SIMPLES, MEM_AS_DUAS = "completa", "simplificada", "as duas"


def C(k, g, rot, un, padrao, ajuda, tipo="num", prog="ambos", opcoes=None, minimo=None, maximo=None, livre=False,
      se=None, rotulos=None, se_pos=None, aviso=None):
    """tipo 'lista' com opcoes: caixas de marcar na interface; livre=True aceita também valores digitados.
    se={campo: [valores]}: o campo só aparece (e só vai para a memória) quando o outro campo tem um desses valores."""
    return {"k": k, "g": g, "rot": rot, "un": un, "padrao": padrao, "ajuda": ajuda, "tipo": tipo, "prog": prog,
            "opcoes": opcoes, "min": minimo, "max": maximo, "livre": livre, "se": se, "rotulos": rotulos,
            "se_pos": se_pos, "aviso": aviso}


def visivel(c, p, _prof=0):
    for k, vs in (c.get("se") or {}).items():
        if p.get(k) not in vs:
            return False
        dono = _POR_CHAVE.get(k)
        if dono and _prof < 5 and not visivel(dono, p, _prof + 1):
            return False
    return True


_COM_NA = {"na_modo": ["com NA"]}
_HS = {"modelos_solo": ["HS", "MC e HS"]}
_NBR = {"fs_modo": ["NBR 11682 (Tabela 3)"]}
_GRELHA = {"grelha_modo": ["personalizada"]}
_UNICA = {"modo": [UNICA]}
LIN_SV, LIN_N = "pelo espaçamento vertical S_v", "número de linhas informado"
_POR_SV, _POR_N = {"linhas_modo": [LIN_SV]}, {"linhas_modo": [LIN_N]}

CAMPOS = [
    # 1. identificação
    C("nome", "projeto", "Nome do projeto", "", "Solo grampeado", "Aparece no título da memória e no nome da pasta de resultados.", "txt"),
    C("obra", "projeto", "Obra / local", "", "", "Opcional.", "txt"),
    C("responsavel", "projeto", "Responsável técnico", "", "", "Opcional. Vai para a capa da memória.", "txt"),
    C("empresa", "projeto", "Empresa / escritório", "", "", "Opcional. Topo da capa da memória (padrão ABNT).", "txt"),
    C("cidade", "projeto", "Cidade", "", "", "Opcional. Rodapé da capa, com o mês e o ano.", "txt"),
    C("obs", "projeto", "Observações", "", "", "Opcional. Texto livre copiado na memória.", "txt"),
    C("memoria_tipo", "calcular", "Memória de cálculo", "", MEM_COMPLETA,
      "completa: todo o passo a passo (entradas, valores adotados, q_s, capacidades, superfícies com as forças nos "
      "grampos, deslizamento, paramento, deslocamento, prints e custos). simplificada: só as entradas, os resultados, "
      "as verificações principais, os gráficos e os prints principais (poucas páginas, para apresentar). as duas: gera "
      "as duas, em pastas separadas.", "opcao", opcoes=[MEM_COMPLETA, MEM_SIMPLES, MEM_AS_DUAS]),
    C("modo", "calcular", "Modo de cálculo", "", OTIM,
      "só triagem: calcula à mão todos os arranjos da aba Arranjos e otimizador e gera a memória, sem abrir o "
      "programa. programa sem otimizador: você monta um arranjo (seção 6), o programa (Slide ou PLAXIS) calcula só "
      "ele, sem correção nem ranking. programa com otimizador: triagem de todos os arranjos, os melhores vão ao "
      "programa, os reprovados voltam corrigidos e sai o ranking (mais econômico, equilibrado, mais conservador).",
      "opcao", opcoes=[TRIAGEM, UNICA, OTIM]),
    # 2. escavação
    C("H", "geometria", "Altura da escavação H (geometria do External Boundary no Slide) (geometria dos Soil polygons no PLAXIS)", "m", 8.0,
      "Desnível entre o fundo da escavação e a crista da face.", minimo=1.0, maximo=30.0),
    C("beta_face", "geometria", "Inclinação da face com a vertical β", "°", 0.0,
      "0 = face vertical. A face sobe do pé (0; −H) até a crista (H · tan β; 0). Entra também na estimativa de "
      "deslocamento (LAZARTE et al., 2015).", minimo=0.0, maximo=45.0),
    C("terreno_tipo", "geometria", "Terreno atrás da crista", "", T.HORIZONTAL,
      "Escolha pela figura (passe o mouse para ver o nome). O terreno começa na crista da face; os campos do tipo "
      "escolhido aparecem logo abaixo e, depois do último trecho, o terreno segue até o contorno do modelo.",
      "opcao", opcoes=list(T.TIPOS)),
    C("terreno_a", "geometria", "Distância horizontal da crista até o pé do talude a", "m", 2.0,
      "Trecho horizontal entre a crista da face e o início do talude.", minimo=0.0, se={"terreno_tipo": T.usa("terreno_a")}),
    C("omega", "geometria", "Inclinação do talude atrás da crista ω (com a horizontal)", "°", 20.0,
      "Ângulo do talude com a horizontal. No tipo descendo e horizontal, é a inclinação da descida.",
      minimo=0.5, maximo=60.0, se={"terreno_tipo": T.usa("omega")}),
    C("h_omega", "geometria", "Altura do talude h", "m", 2.0,
      "Desnível do talude (no tipo descendo e horizontal, quanto o terreno desce); depois dele o terreno fica "
      "horizontal (ou vem a berma).", minimo=0.1, se={"terreno_tipo": T.usa("h_omega")}),
    C("berma_b", "geometria", "Largura da berma b", "m", 2.0, "Largura horizontal da berma entre os dois taludes.",
      minimo=0.1, se={"terreno_tipo": T.usa("berma_b")}),
    C("omega2", "geometria", "Inclinação do segundo talude ω2", "°", 30.0, "Talude acima da berma.", minimo=0.5,
      maximo=60.0, se={"terreno_tipo": T.usa("omega2")}),
    C("h_omega2", "geometria", "Altura do segundo talude h2", "m", 2.0, "Desnível do talude acima da berma.",
      minimo=0.1, se={"terreno_tipo": T.usa("h_omega2")}),
    C("terreno_pts", "geometria", "Pontos do terreno (distância da crista e cota, em m)", "", "3 0; 7 2; 12 2.5",
      "Um ponto por par, separados por ponto e vírgula: distância horizontal a partir da crista e cota em relação à "
      "crista (positiva acima). Ex.: 3 0; 7 2; 12 2,5. Depois do último ponto o terreno fica horizontal.", "txt",
      se={"terreno_tipo": T.usa("terreno_pts")}),
    C("q", "geometria", "Sobrecarga q (Distributed Load no Slide) (Line load no PLAXIS)", "kPa", 10.0,
      "Carga vertical distribuída no terreno contido (tráfego, edificação leve). Use 0 se não houver.", minimo=0),
    C("q_x1", "geometria", "Início da sobrecarga (distância da crista)", "m", 0.0,
      "Distância horizontal da borda da crista até o início da sobrecarga.", minimo=0, se_pos="q"),
    C("q_x2", "geometria", "Fim da sobrecarga (distância da crista)", "m", 30.0,
      "Distância horizontal da borda da crista até o fim da sobrecarga. Se passar do contorno do modelo, é cortada "
      "no contorno.", minimo=0, se_pos="q"),
    # 5. água
    C("na_modo", "agua", "Nível d'água (Water Table no Slide) (Water level no PLAXIS)", "", "sem NA",
      "sem NA: solo todo acima do NA (o caso usual do solo grampeado, que pede drenagem). com NA: linha freática "
      "pelos dois pontos abaixo.", "opcao", opcoes=["sem NA", "com NA"]),
    C("zw_crista", "agua", "Profundidade do NA atrás da face", "m", 6.0,
      "Profundidade do NA abaixo da crista, longe da face. O NA é horizontal atrás, desce em linha reta da crista até "
      "o pé e fica horizontal na escavação; onde a reta passaria acima do terreno, o NA fica no terreno.", minimo=0,
      se=_COM_NA),
    C("zw_pe", "agua", "Profundidade do NA abaixo do fundo da escavação", "m", 0.5,
      "Profundidade do NA abaixo do fundo (0 = NA no fundo).", minimo=0, se=_COM_NA),
    C("gamma_w", "agua", "Peso específico da água γw (Unit Weight of Water no Slide) (WaterWeight no PLAXIS)", "kN/m³", 9.81,
      "O mesmo valor vai para o Slide, para o PLAXIS e para o cálculo manual.", minimo=9.0, maximo=10.5),
    # 6. grampos
    C("L_unico", "grampos", "Comprimento do grampo L", "m", 8.0, "Só no modo programa sem otimizador. Todos os grampos com o mesmo L.",
      minimo=1.0, se=_UNICA),
    C("linhas_modo", "grampos", "Como definir as linhas de grampos", "", LIN_SV,
      "pelo espaçamento vertical S_v: o programa calcula quantas linhas cabem entre z1 e H − z_fundo com espaçamento "
      "S_v' ≤ S_v. número de linhas informado: você escolhe quantas linhas quer e o programa as distribui igualmente "
      "entre z1 e H − z_fundo (S_v' = (H − z1 − z_fundo)/(n − 1)); o espaçamento horizontal S_h é informado à parte.",
      "opcao", opcoes=[LIN_SV, LIN_N]),
    C("Sv_unico", "grampos", "Espaçamento vertical máximo S_v", "m", 1.5,
      "Só no modo programa sem otimizador. As linhas ficam igualmente espaçadas com S_v' ≤ S_v.", minimo=0.5,
      se=dict(_UNICA, **_POR_SV)),
    C("n_unico", "grampos", "Número de linhas de grampos n", "", 5,
      "Só no modo programa sem otimizador. Linhas igualmente espaçadas de z1 até H − z_fundo.", "int", minimo=2,
      se=dict(_UNICA, **_POR_N)),
    C("Sh_unico", "grampos", "Espaçamento horizontal S_h (Out-of-Plane Spacing no Slide) (Lspacing no PLAXIS)", "m", 1.5,
      "Só no modo programa sem otimizador.", minimo=0.5, se=_UNICA),
    C("d_unico", "grampos", "Diâmetro da barra d", "mm", 25.0, "Só no modo programa sem otimizador.", minimo=10, se=_UNICA),
    C("i_unico", "grampos", "Inclinação do grampo abaixo da horizontal i", "°", 15.0,
      "Só no modo programa sem otimizador. 10° a 20° (GONDIM, 2018).", minimo=0, maximo=45, se=_UNICA),
    C("z1", "grampos", "Profundidade da 1.ª linha abaixo da crista", "m", 1.0,
      "Faixa usual 0,60 a 1,00 m (GONDIM, 2018, com base em LAZARTE et al., 2015 e Clouterre, 1991).", minimo=0.2),
    C("z_fundo", "grampos", "Distância da última linha ao fundo da escavação", "m", 1.0,
      "Faixa usual 0,60 a 0,90 m (mesmas fontes). A última linha fica em z = H − este valor.", minimo=0.2),
    C("barra", "grampos", "Tipo de barra", "", "CA-50 (NBR 7480)",
      "Só identifica a barra na memória; a resistência é o f_yk abaixo.", "opcao",
      opcoes=["CA-50 (NBR 7480)", "barra de rosca contínua (catálogo do fabricante)"]),
    C("fyk", "grampos", "Resistência de escoamento do aço f_yk", "MPa", 500.0,
      "CA-50: 500 MPa (NBR 7480). Barra de rosca contínua: valor do catálogo do fabricante.", minimo=200),
    C("e_sac", "grampos", "Espessura de sacrifício (corrosão) e_s, por face", "mm", 0.60,
      "Descontada do raio da barra: d_ef = d − 2·e_s. 0,60 mm foi o valor adotado por Fernandes, Fernandes e Porto "
      "(2024) com a NBR 16920-2 [conferir na NBR 16920-2 a espessura para a agressividade e a vida útil da obra].",
      minimo=0.0),
    C("D_furo", "grampos", "Diâmetro do furo D (Grout Diameter) (Diameter da embedded beam no PLAXIS)", "m", 0.10,
      "Faixa usual 75 a 150 mm (TOMIMORI; ELEUTÉRIO, 2026, citando a NBR 16920-2).", minimo=0.05, maximo=0.30),
    C("qs_metodo", "grampos", "Atrito lateral q_s sem ensaio: correlação com o N_SPT", "", QS_MENOR,
      "Correlações brasileiras com o N_SPT (SEVERO et al., 2024). O guia usa a menor das duas e exige confirmação "
      "por ensaios de arrancamento. Na camada com 'q_s de ensaio' preenchido, vale o ensaio.", "opcao",
      opcoes=[QS_MENOR, QS_ORT97, QS_ORS00]),
    C("FS_arrancamento", "grampos", "FS do arrancamento (bond strength admissível)", "", 2.0,
      "t_adm = π·D·q_s / FS. LAZARTE et al. (2015), Tabela 5.1: 2,0.", minimo=1.0),
    C("FS_tracao", "grampos", "FS da tração no aço", "", 1.8,
      "R_T = f_yk·A_ef / FS. LAZARTE et al. (2015), Tabela 5.1: 1,8.", minimo=1.0),
    C("E_calda", "grampos", "Módulo da calda de cimento E_g (rigidez da embedded beam)", "GPa", 20.0,
      "Só no PLAXIS: E equivalente do grampo = (E_s·A_s + E_g·A_g) / A_furo. Use o valor do ensaio ou da "
      "especificação da calda.", minimo=1.0, prog="plaxis"),
    # 7. paramento
    C("h_par", "paramento", "Espessura do paramento h", "m", 0.10,
      "Concreto projetado de 7 a 15 cm com tela ou fibra (LAZARTE et al., 2015; GONDIM, 2018).", minimo=0.05),
    C("fck_par", "paramento", "f_ck do concreto projetado", "MPa", 25.0, "", minimo=15.0),
    C("As_tela", "paramento", "Área de aço da tela por metro (nas duas direções)", "cm²/m", 1.96,
      "Do catálogo da tela soldada escolhida. A mesma tela na cabeça e no meio do vão.", minimo=0.1),
    C("fy_tela", "paramento", "f_y do aço da tela", "MPa", 600.0, "Tela soldada CA-60: 600 MPa (NBR 7481).", minimo=200.0),
    C("d_tela", "paramento", "Altura útil da tela d (do paramento)", "m", 0.05,
      "Distância da face comprimida ao eixo da tela. Tela no meio da espessura: d = h/2.", minimo=0.01),
    C("b_placa", "paramento", "Lado da placa da cabeça b_PL", "m", 0.20, "Placa quadrada de aço na cabeça do grampo.", minimo=0.05),
    C("C_F", "paramento", "Fator de distribuição da pressão C_F (flexão)", "", 2.0,
      "LAZARTE et al. (2015), cap. 6: C_F = 2,0 para paramento provisório de 10 cm [conferir os valores de C_F para "
      "outras espessuras no manual].", minimo=0.5),
    C("FS_paramento", "paramento", "FS da flexão e da punção do paramento", "", 1.5,
      "LAZARTE et al. (2015), Tabela 5.1: 1,5 (permanente).", minimo=1.0),
    C("gamma_c", "paramento", "Peso específico do concreto γc", "kN/m³", 25.0, "NBR 6118: 25 kN/m³ (concreto armado).", minimo=20.0),
    C("agregado", "paramento", "Agregado graúdo do concreto projetado (α_E da NBR 6118)", "", "granito e gnaisse",
      "Só no PLAXIS (rigidez da placa do paramento): E_ci = α_E·5600·√f_ck e E_cs = α_i·E_ci, com "
      "α_i = 0,8 + 0,2·f_ck/80 ≤ 1 (NBR 6118:2023, 8.2.8).", "opcao", prog="plaxis", opcoes=list(ALFA_E)),
    # 8. arranjos
    C("v_LH", "variar", "Comprimento relativo L/H", "", "0.7, 0.8, 1.0",
      "L = (L/H) · H, arredondado para cima no passo abaixo. Faixa usual 0,7H a 1,0H (GONDIM, 2018; Clouterre: 0,8H "
      "a 1,2H em furados).", "lista", opcoes=["0.5", "0.6", "0.7", "0.8", "0.9", "1.0", "1.2"], livre=True),
    C("v_S", "variar", "Espaçamento S_v = S_h (malha quadrada)", "m", "1.25, 1.5",
      "Espaçamento vertical máximo e horizontal. Faixa 1,20 a 1,80 m, nunca menor que 1,00 m (GONDIM, 2018).", "lista",
      opcoes=["1.0", "1.25", "1.5", "1.75", "2.0"], livre=True, se=_POR_SV),
    C("v_n", "variar", "Número de linhas de grampos n", "", "5, 6",
      "Com as linhas pelo número (seção 6): cada valor dá um arranjo com n linhas igualmente espaçadas de z1 até "
      "H − z_fundo (S_v' = (H − z1 − z_fundo)/(n − 1), nunca menor que 1,00 m).", "lista",
      opcoes=["3", "4", "5", "6", "7", "8"], livre=True, se=_POR_N),
    C("v_Sh", "variar", "Espaçamento horizontal S_h", "m", "1.25, 1.5",
      "Com as linhas pelo número (seção 6). Faixa 1,20 a 1,80 m, nunca menor que 1,00 m (GONDIM, 2018).", "lista",
      opcoes=["1.0", "1.25", "1.5", "1.75", "2.0"], livre=True, se=_POR_N),
    C("v_d", "variar", "Diâmetro da barra d", "mm", "20, 25",
      "Diâmetros nominais da barra (CA-50: NBR 7480).", "lista", opcoes=["16", "20", "25", "32", "40"], livre=True),
    C("v_i", "variar", "Inclinação do grampo abaixo da horizontal i", "°", "15",
      "10° a 20° (GONDIM, 2018): abaixo de 10° fica ar na calda; acima de 20° o grampo trabalha pior à tração.",
      "lista", opcoes=["10", "15", "20"], livre=True),
    C("passo_L", "variar", "Arredondamento do comprimento L", "m", 0.5,
      "L = (L/H)·H e o L corrigido são arredondados para cima neste passo (comprimento de barra de obra).", minimo=0.1),
    C("pareto_max", "variar", "Máximo de arranjos na rodada 1 (pontos de Pareto)", "", 8,
      "Na rodada 1 vão para o programa os pontos da fronteira de Pareto custo × FS da triagem, até este limite.",
      "int", minimo=1),
    C("n_software", "variar", "Arranjos por rodada no programa", "", 4, "Quantos arranjos vão ao programa em cada "
      "rodada de correção.", "int", minimo=1),
    C("rodadas", "variar", "Rodadas", "", 2,
      "Rodada 1: a seleção da triagem. Rodada 2 em diante: cada reprovado volta corrigido com r = FS_mín / FS: (1) "
      "L · r arredondado no passo de L e (2) espaçamento S / √r (a força dos grampos por metro quadrado de face "
      "cresce com 1/S²), arredondado para baixo em 0,05 m e nunca abaixo de 1,00 m. Com as linhas pelo número, (2) vira uma linha a mais com o mesmo S_h. Com 1, só a seleção inicial.",
      "int", minimo=1, maximo=5),
    # 9. critérios
    C("fs_modo", "criterios", "FS mínimo da estabilidade global: como definir", "", "NBR 11682 (Tabela 3)",
      "NBR 11682 (Tabela 3): o programa lê o FS mínimo da tabela da norma pelos dois níveis abaixo (a NBR 16920-2 "
      "remete à NBR 11682 [conferir]). informado: você digita.", "opcao", opcoes=["NBR 11682 (Tabela 3)", "informado"]),
    C("nivel_vidas", "criterios", "Nível de segurança contra danos a vidas humanas (NBR 11682, Tabela 1)", "", "alto",
      "alto: áreas com intensa movimentação e permanência de pessoas. médio: restrita. baixo: eventual.",
      "opcao", opcoes=NIVEIS, se=_NBR),
    C("nivel_materiais", "criterios", "Nível de segurança contra danos materiais e ambientais (NBR 11682, Tabela 2)", "", "alto",
      "alto: propriedades de alto valor, serviços essenciais. médio: danos moderados. baixo: danos reduzidos.",
      "opcao", opcoes=NIVEIS, se=_NBR),
    C("fs_majorar", "criterios", "Majorar o FS da tabela em 10 % (grande variabilidade dos ensaios)", "", "não",
      "NBR 11682: com grande variabilidade dos parâmetros, os fatores da Tabela 3 são majorados em 10 %.",
      "opcao", opcoes=["não", "sim"], se=_NBR),
    C("FS_informado", "criterios", "FS mínimo informado (Factor of Safety no Slide) (ΣMsf no PLAXIS)", "", 1.5,
      "Só com 'informado'.", minimo=1.0, maximo=3.0, se={"fs_modo": ["informado"]}),
    C("FS_deslizamento", "criterios", "FS mínimo ao deslizamento do bloco grampeado", "", 1.5,
      "LAZARTE et al. (2015), Tabela 5.1: 1,5.", minimo=1.0),
    C("desloc_solo", "criterios", "Solo para a estimativa do deslocamento da face", "", "solo fino",
      "LAZARTE et al. (2015), com base no Clouterre: (δh/H)_i = 1/1000 e C = 0,8 em rocha alterada e solo rijo; "
      "1/500 e 1,25 em solo arenoso; 1/333 e 1,5 em solo fino.", "opcao", opcoes=list(DESLOC)),
    C("u_max_mm", "criterios", "Deslocamento horizontal máximo da face (|u| no PLAXIS)", "mm", 0.0,
      "No PLAXIS: maior deslocamento dos pontos do paramento na última fase de escavação. 0 = não verificar (o valor "
      "aparece na memória só como informação). Na triagem e no Slide vale a estimativa empírica.", minimo=0),
    C("q_ult_base", "criterios", "Capacidade de carga última da fundação sob o bloco grampeado (Ultimate bearing "
      "capacity R no GEO5 Nailed Slope)", "kPa", None,
      "Opcional. Com valor, o GEO5 Nailed Slope verifica a base do bloco grampeado: tensão na base ≤ R / FS, com o FS "
      "de capacidade de carga da configuração Brasil (1,50). Informe a capacidade última (o GEO5 aplica o FS). Em "
      "branco, essa verificação não é feita.", prog="geo5", minimo=0,
      aviso="Atenção ao preencher: o campo pede a capacidade de carga última (R), e não a tensão admissível. O GEO5 "
            "já aplica o FS de 1,50, e com a admissível o FS entraria duas vezes."),
    # 10. manual
    C("fatias", "manual", "Número de fatias (Slices no Slide)", "", 25,
      "Fatias de cada superfície, no cálculo manual e no Slide.", "int", minimo=10, maximo=200),
    C("grelha_modo", "manual", "Grelha de centros da busca circular (Grid no Slide)", "", "regra do app",
      "regra do app: x de (pé − 1,5·H) a (crista + 1,0·H), y da crista até crista + 2,0·H, 20 × 20 intervalos (a "
      "mesma regra do guia do Slide). personalizada: os campos abaixo.", "opcao", opcoes=["regra do app", "personalizada"]),
    C("grelha_x1_H", "manual", "Grelha: x inicial (múltiplo de H a partir do pé; negativo = à frente)", "× H", -1.5, "", se=_GRELHA),
    C("grelha_x2_H", "manual", "Grelha: x final (múltiplo de H além da crista)", "× H", 1.0, "", se=_GRELHA),
    C("grelha_y1_H", "manual", "Grelha: y inicial (múltiplo de H acima da crista)", "× H", 0.0, "", se=_GRELHA),
    C("grelha_y2_H", "manual", "Grelha: y final (múltiplo de H acima da crista)", "× H", 2.0, "", se=_GRELHA),
    C("grelha_n", "manual", "Grelha: número de intervalos em cada direção (Grid Interval no Slide)", "", 20, "",
      "int", minimo=2, maximo=60, se=_GRELHA),
    C("raios", "manual", "Raios por centro (Radius Increment no Slide)", "", 8,
      "Em cada centro, o cálculo manual testa este número de raios, mais o círculo que passa pelo pé.",
      "int", minimo=3, maximo=60),
    C("prof_modo", "manual", "Profundidade mínima das superfícies (Minimum Depth no Slide)", "", PROF_Z1,
      "Superfície que não chega à 1.ª linha de grampos não cruza grampo nenhum: é a ruptura local do topo da face, "
      "segura pelo paramento (punção e flexão, seção 7) e pela altura livre da escavação, e não a estabilidade "
      "global do solo grampeado (LAZARTE et al., 2015). Por isso o padrão descarta as superfícies com profundidade "
      "vertical máxima menor que z1. Use 'informada' para outro valor.", "opcao", opcoes=[PROF_Z1, PROF_INF]),
    C("prof_min", "manual", "Profundidade mínima informada", "m", 1.0,
      "Superfícies com profundidade vertical máxima menor que isto são descartadas.", minimo=0.0,
      se={"prof_modo": [PROF_INF]}),
    C("cunha_passo", "manual", "Passo do ângulo das cunhas planas", "°", 1.0,
      "Cunhas planas saindo no pé e em cada cota de linha de grampos, com ângulo θ (com a horizontal) de φ' mínimo "
      "até 89°, neste passo.", minimo=0.25, maximo=5.0),
    # 11. preços
    C("pr_perfuracao_m", "precos", "Perfuração e injeção do grampo", "R$/m", 90.0, "Por metro de grampo (furo + calda)."),
    C("pr_aco_kg", "precos", "Aço da barra (fornecimento e colocação)", "R$/kg", 9.0, "Massa = 7850 kg/m³ · π·d²/4 · L."),
    C("pr_cabeca_un", "precos", "Cabeça do grampo (placa, porca)", "R$/un", 60.0, "Por grampo."),
    C("pr_paramento_m2", "precos", "Paramento de concreto projetado com tela", "R$/m²", 180.0, "Área da face por metro de contenção."),
    # 12. PLAXIS
    C("plaxis_porta", "plaxis", "Porta do servidor do PLAXIS Input", "", 10000, "Porta definida ao abrir o PLAXIS.", "int", prog="plaxis"),
    C("plaxis_exe", "plaxis", "Executável do PLAXIS 2D Input", "", r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe",
      "Usado pelo botão que abre o PLAXIS com o servidor de scripts.", "txt", prog="plaxis"),
    C("plaxis_python", "plaxis", "Pasta site-packages do Python do PLAXIS", "",
      r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages",
      "Onde está o pacote plxscripting.", "txt", prog="plaxis"),
    C("modelos_solo", "plaxis", "Modelos constitutivos (Material model do solo no PLAXIS)", "", "MC",
      "MC (Mohr-Coulomb), HS (Hardening Soil) ou os dois (cada arranjo roda nos dois).", "opcao", prog="plaxis",
      opcoes=list(MODELOS_SOLO),
      rotulos={"MC": "MC (Mohr-Coulomb)", "HS": "HS (Hardening Soil)", "MC e HS": "MC e HS (roda os dois)"}),
    C("malha", "plaxis", "Malha (Element distribution do Mesh no PLAXIS)", "", "medium (0,05)",
      "Distribuição dos elementos. Medium é a do capítulo 7 do Tutorial Manual, seguida no guia do PLAXIS.",
      "opcao", prog="plaxis", opcoes=list(MALHAS)),
    C("R_inter", "plaxis", "Rinter das interfaces (Strength: Manual no PLAXIS)", "", 0.67,
      "Fator de redução da interface solo (mesmo valor do guia da cortina e do guia do solo grampeado).",
      prog="plaxis", minimo=0.1, maximo=1.0),
    C("hs_fator_Eoed", "plaxis", "HS: Eoed,ref / E50,ref (Hardening Soil no PLAXIS)", "", 1.0, "", prog="plaxis", se=_HS),
    C("hs_fator_Eur", "plaxis", "HS: Eur,ref / E50,ref (Hardening Soil no PLAXIS)", "", 3.0, "", prog="plaxis", se=_HS),
    C("hs_m", "plaxis", "HS: expoente m (power no Hardening Soil do PLAXIS)", "", 0.5, "", prog="plaxis", se=_HS),
    C("hs_pref", "plaxis", "HS: p_ref (pref no Hardening Soil do PLAXIS)", "kPa", 100.0, "", prog="plaxis", se=_HS),
    C("hs_nu_ur", "plaxis", "HS: ν_ur (nu_ur no Hardening Soil do PLAXIS)", "", 0.2, "", prog="plaxis", se=_HS),
    # 12. Slide
    C("slide_aslide", "slide", "Motor do Slide (aslidew.exe)", "", r"C:\Users\User\Desktop\Slide\aslidew.exe",
      "Executável que calcula o .slim pela linha de comando (não precisa abrir o Slide).", "txt", prog="slide"),
    C("slide_exe", "slide", "Slide.exe que o programa deve usar", "", r"C:\Users\User\Desktop\Slide\Slide.exe",
      "O Slide é SEMPRE aberto por este executável (e o SlideInterpret da mesma pasta), para os prints da memória.",
      "txt", prog="slide"),
    C("slide_forca", "slide", "Aplicação da força do grampo (Force Application no Slide)", "", "ativa",
      "ativa (Active, método A): capacidades admissíveis (tração / FS_t, aderência / FS_arranc.), como o guia e a "
      "FHWA (TAYLOR; COLLIN; BERG, 2017). passiva (Passive, método B): capacidades últimas; o FS do Slide já inclui a "
      "margem dos grampos.", "opcao", prog="slide", opcoes=["ativa", "passiva"]),
    C("slide_aderencia", "slide", "Aderência do grampo (Bond Strength no Slide)", "", "por material (Material Dependent)",
      "por material: um valor de aderência por solo atravessado (Material Dependent). única: o menor valor entre as "
      "camadas que o grampo atravessa (a favor da segurança).", "opcao", prog="slide",
      opcoes=["por material (Material Dependent)", "única (menor das camadas)"]),
    C("slide_timeout", "slide", "Tempo máximo por cálculo (Compute do aslidew)", "s", 600, "", "int", prog="slide"),
    C("slide_capturar_tela", "slide", "Print da tela do Slide e do SlideInterpret na memória", "", "sim",
      "Para os arranjos escolhidos, o programa abre o Slide e o SlideInterpret com o modelo calculado, copia a janela "
      "e fecha. A janela aparece na tela por uns 15 s por busca: não mexa no mouse nesse tempo.",
      "opcao", prog="slide", opcoes=["sim", "não"]),
    # 13. contorno
    C("k_frente", "contorno", "Contorno à frente do pé (múltiplo de H) (External Boundary no Slide) (Model contour no PLAXIS)", "× H", 2.0,
      "O modelo vai de x = −k · H até as pontas dos grampos mais o comprimento abaixo.", minimo=0.5, maximo=10),
    C("k_tras", "contorno", "Contorno atrás da ponta do grampo mais longo (múltiplo de H)", "× H", 2.0,
      "O modelo vai até k · H além da projeção horizontal do grampo mais longo.", minimo=0.5, maximo=10),
    C("k_fundo", "contorno", "Fundo do modelo abaixo do pé (múltiplo de H)", "× H", 1.5,
      "O fundo fica k · H abaixo do fundo da escavação.", minimo=0.2, maximo=10),
]
_OTIM = {"modo": [OTIM]}
_LISTAS = {"modo": [TRIAGEM, OTIM]}
_SO_OTIM = ("pareto_max", "n_software", "rodadas")
for _c in CAMPOS:
    if _c["g"] == "variar" and not _c["se"]:
        _c["se"] = _OTIM if _c["k"] in _SO_OTIM else _LISTAS
_POR_CHAVE = {c["k"]: c for c in CAMPOS}
POR_CHAVE = _POR_CHAVE

CAMADA_COLUNAS = [
    ("nome", "Nome", "", "txt", "ambos"), ("tipo", "Tipo (para E pelo N)", "", "opcao", "plaxis"),
    ("espessura", "Espessura", "m", "num", "ambos"),
    ("gamma", "γ natural (Unit Weight no Slide) (γunsat no PLAXIS)", "kN/m³", "num", "ambos"),
    ("gamma_sat", "γ saturado (Saturated Unit Weight no Slide) (γsat no PLAXIS)", "kN/m³", "num", "ambos"),
    ("c", "c' (Cohesion no Slide) (c'ref no PLAXIS)", "kPa", "num", "ambos"),
    ("phi", "φ' (Phi no Slide) (φ' no PLAXIS)", "°", "num", "ambos"),
    ("NSPT", "N_SPT médio", "golpes", "num", "ambos"),
    ("qs", "q_s de ensaio (vazio = correlação)", "kPa", "num", "ambos"),
    ("E", "E (E' ou E50,ref no PLAXIS) (vazio = estimado pelo N_SPT)", "MPa", "num", "plaxis"),
    ("nu", "ν (ν' no PLAXIS)", "", "num", "plaxis"),
]

# perfil do guia de dimensionamento (o mesmo do exemplo_generico.json da cortina atirantada)
CAMADAS_PADRAO = [
    {"nome": "C1 Argila siltosa (aterro)", "tipo": "argila siltosa", "espessura": 3.0, "gamma": 17.0, "gamma_sat": 18.0,
     "c": 5.0, "phi": 25.0, "NSPT": 6, "qs": None, "E": None, "nu": 0.35},
    {"nome": "C2 Silte arenoso (solo residual)", "tipo": "solo residual (silte arenoso)", "espessura": 7.0, "gamma": 18.0,
     "gamma_sat": 19.0, "c": 10.0, "phi": 28.0, "NSPT": 15, "qs": None, "E": None, "nu": 0.30},
    {"nome": "C3 Solo residual jovem", "tipo": "solo residual (silte arenoso)", "espessura": 30.0, "gamma": 19.0,
     "gamma_sat": 20.0, "c": 15.0, "phi": 32.0, "NSPT": 30, "qs": None, "E": None, "nu": 0.30},
]

CHAVES_VARIAR = ["LH", "S", "d", "i"]


def colunas_camada(programa):
    return [c for c in CAMADA_COLUNAS if c[4] in ("ambos", programa) or programa == "ambos"]


def visivel_campo(c, p):
    if c.get("se_pos"):
        try:
            if float(str(p.get(c["se_pos"]) or 0).replace(",", ".")) <= 0:
                return False
        except ValueError:
            return True
    return visivel(c, p)


# ----------------------------------------------------------------------------- projeto
def padrao(programa="ambos"):
    p = {c["k"]: c["padrao"] for c in CAMPOS if c["prog"] in ("ambos", programa) or programa == "ambos"}
    p["camadas"] = copy.deepcopy(CAMADAS_PADRAO)
    p["sondagem"] = []
    p["programa"] = programa
    return p


def so_programa(texto, programa):
    """Tira do texto o que é só do outro programa: o programa do PLAXIS não fala do Slide e vice-versa."""
    import re
    if programa == "geo5":                      # nomes reais do GEO5 no lugar dos do PLAXIS e do Slide
        from .geo5.nomes import traduzir
        return traduzir(texto)
    if not texto or programa not in ("plaxis", "slide"):
        return texto
    atual, outro = ("PLAXIS", "Slide") if programa == "plaxis" else ("Slide", "PLAXIS")
    t = re.sub(r"PLAXIS ?/ ?Slide|PLAXIS ou (o )?Slide|PLAXIS e (o )?Slide|Slide e (o )?PLAXIS|Slide ou (o )?PLAXIS",
               atual, texto)
    t = re.sub(r"\s*\([^()]*\b" + outro + r"\b[^()]*\)", "", t)
    frases = re.split(r"(?<=[.;])\s+", t)
    t = " ".join(f for f in frases if not re.search(r"\b" + outro + r"\b", f))
    return t.strip()


def esquema(programa):
    grupos = [g for g in GRUPOS if g[0] not in ("plaxis", "slide") or g[0] == programa]
    if programa == "slide":
        grupos = [g for g in grupos if g[0] != "sondagem"]
    campos = [dict(c, rot=so_programa(c["rot"], programa), ajuda=so_programa(c["ajuda"], programa))
              for c in CAMPOS if c["prog"] in ("ambos", programa)]
    return {"programa": programa,
            "grupos": [{"id": g, "titulo": t, "texto": so_programa(x, programa),
                        "aba": "otimizador" if g == "variar" else "modelo"} for g, t, x in grupos],
            "modos": {"triagem": TRIAGEM, "unica": UNICA, "otimizador": OTIM},
            "campos": campos,
            "camada_colunas": [{"k": k, "rot": so_programa(r, programa), "un": u, "tipo": t}
                               for k, r, u, t, _ in colunas_camada(programa)],
            "tipos_solo": list(TIPOS_SOLO), "padrao": padrao(programa)}


def _num(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", ".").strip())


def lista(v):
    if isinstance(v, (list, tuple)):
        itens = list(v)
    else:
        txt = str(v)
        itens = [x.strip() for x in txt.split(";")] if ";" in txt else txt.replace(",", " ").split()
    saida = []
    for x in itens:
        x = str(x).strip().strip(",")
        if not x:
            continue
        try:
            saida.append(float(x.replace(",", ".")))
        except ValueError:
            saida.append(x.lower())
    return saida


def normalizar(p):
    """Completa com os padrões, converte números e confere o que é obrigatório. Devolve (projeto, erros)."""
    prog = p.get("programa", "ambos")
    base = padrao(prog)
    base.update({k: v for k, v in p.items() if v is not None})
    if "terreno_tipo" not in p:      # projetos de antes dos tipos de terreno
        base["terreno_tipo"] = T.tipo_de({"omega": _num(p.get("omega")) or 0})
    if not isinstance(base.get("malha"), str) or base["malha"] not in MALHAS:
        x = _num(base.get("malha")) or 0.05
        base["malha"] = min(MALHAS, key=lambda k: abs(MALHAS[k] - x))
    erros = []
    for c in CAMPOS:
        if c["k"] not in base:
            continue
        v = base[c["k"]]
        try:
            if c["tipo"] in ("num", "int"):
                x = _num(v)
                if x is None and c["padrao"] is None:      # campo opcional: em branco = não informado
                    base[c["k"]] = None
                    continue
                if x is None:
                    if visivel_campo(c, base) and c["prog"] in ("ambos", base.get("programa")):
                        erros.append(f"{c['rot']}: campo vazio (informe um valor)")
                    x = float(c["padrao"])
                if c["tipo"] == "int":
                    x = int(round(x))
                if visivel_campo(c, base):
                    if c["min"] is not None and x < c["min"]:
                        erros.append(f"{c['rot']}: mínimo {c['min']}")
                    if c["max"] is not None and x > c["max"]:
                        erros.append(f"{c['rot']}: máximo {c['max']}")
                base[c["k"]] = x
            elif c["tipo"] == "lista":
                base[c["k"]] = lista(v)
                if not visivel_campo(c, base):
                    continue
                if not base[c["k"]]:
                    erros.append(f"{c['rot']}: lista vazia")
                elif any(not isinstance(x, float) or x <= 0 for x in base[c["k"]]):
                    erros.append(f"{c['rot']}: só números maiores que 0")
            else:
                base[c["k"]] = "" if v is None else str(v)
                if c["tipo"] == "opcao" and c["opcoes"] and base[c["k"]] not in c["opcoes"]:
                    erros.append(f"{c['rot']}: escolha uma das opções ({base[c['k']]!r} não existe)")
        except (TypeError, ValueError):
            erros.append(f"{c['rot']}: valor inválido ({v!r})")
    if not erros:
        if base["q"] > 0 and base["q_x2"] <= base["q_x1"]:
            erros.append("o fim da sobrecarga deve ficar depois do início")
        if base["z1"] + base["z_fundo"] >= base["H"]:
            erros.append("a 1.ª linha e a distância da última ao fundo não cabem na altura H")
        erros += T.erros(base)
        if base["d_tela"] >= base["h_par"]:
            erros.append("a altura útil da tela deve ser menor que a espessura do paramento")
        por_n = base.get("linhas_modo") == LIN_N
        otim = base.get("modo") in (OTIM, TRIAGEM)
        if otim and any(s < 1.0 for s in (base["v_Sh"] if por_n else base["v_S"])):
            erros.append("espaçamento: a faixa usual nunca é menor que 1,00 m (GONDIM, 2018)")
        if por_n:
            ns = [int(round(n)) for n in base["v_n"]] if otim else [int(base["n_unico"])]
            if otim and any(n < 2 or abs(n - x) > 1e-9 for n, x in zip(ns, base["v_n"])):
                erros.append("número de linhas: só números inteiros a partir de 2")
            elif not erros:
                vao = base["H"] - base["z1"] - base["z_fundo"]
                for n in ns:
                    if vao / (n - 1) < 1.0 - 1e-9:
                        erros.append(f"{n} linhas: S_v' = {br(vao / (n - 1), 2)} m, menor que 1,00 m (GONDIM, 2018); "
                                     f"com H − z1 − z_fundo = {br(vao)} m cabem no máximo {int(vao // 1.0) + 1} linhas")
    cams = []
    usa_def = prog == "plaxis"
    rot_k = {"gamma": "γ natural", "gamma_sat": "γ saturado (se for igual ao natural, repita o valor)", "c": "c'",
             "phi": "φ'", "nu": "ν (Poisson)", "NSPT": "N_SPT (ou q_s de ensaio)"}
    for i, cm in enumerate(base.get("camadas") or [], 1):
        d = dict(cm)
        for k in ("espessura", "gamma", "gamma_sat", "c", "phi", "E", "nu", "NSPT", "qs"):
            try:
                d[k] = _num(d.get(k))
            except ValueError:
                erros.append(f"camada {i}: {k} inválido")
                d[k] = None
        d["nome"] = d.get("nome") or f"Camada {i}"
        for k in ["gamma", "gamma_sat", "c", "phi"] + (["nu"] if usa_def else []):
            if d.get(k) is None:
                erros.append(f"camada {i} ({d['nome']}): falta {rot_k.get(k, k)}")
        if not d.get("qs") and not d.get("NSPT"):
            erros.append(f"camada {i} ({d['nome']}): sem N_SPT e sem q_s de ensaio (o atrito do grampo precisa de um dos dois)")
        if d.get("espessura") is None or d["espessura"] <= 0:
            erros.append(f"camada {i}: espessura deve ser > 0")
        if d.get("phi") is not None and not 0 <= d["phi"] < 60:
            erros.append(f"camada {i} ({d['nome']}): φ' fora de 0 a 60°")
        if usa_def and not d.get("E") and d.get("tipo") not in TIPOS_SOLO:
            erros.append(f"camada {i} ({d['nome']}): escolha o tipo de solo (entra no E por Teixeira e Godoy) ou informe E")
        cams.append(d)
    if not cams:
        erros.append("informe pelo menos uma camada de solo")
    base["camadas"] = cams
    son = []
    for s in base.get("sondagem") or []:
        try:
            z, n = _num(s.get("prof")), _num(s.get("N"))
        except (ValueError, AttributeError):
            continue
        if z is not None and n is not None:
            son.append({"prof": z, "N": n})
    base["sondagem"] = sorted(son, key=lambda s: s["prof"])
    if usa_def:
        z = 0.0
        for i, d in enumerate(cams, 1):
            z_topo, z = z, z + (d.get("espessura") or 0.0)
            if d.get("E") or d.get("NSPT"):
                continue
            if N_sondagem(z_topo, z, son) is None:
                erros.append(f"camada {i} ({d['nome']}): sem E e sem N_SPT. Informe o E (MPa) ou o N_SPT, ou preencha "
                             "a sondagem (seção 4)")
    return base, erros


def ler(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def gravar(p, caminho):
    q = {k: v for k, v in p.items() if not k.startswith("_") and k not in ("plaxis_senha",)}
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    Path(caminho).write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return caminho


# ----------------------------------------------------------------------------- valores adotados / calculados
def br(x, n=2):
    if x is None:
        return "—"
    if isinstance(x, str):
        return x
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def N_sondagem(z_topo, z_base, sondagem):
    ns = [s["N"] for s in sondagem or [] if z_topo - 1e-9 <= s["prof"] <= z_base + 1e-9]
    return sum(ns) / len(ns) if ns else None


def E_camada(cm, N_son=None):
    if cm.get("E"):
        return cm["E"] * 1000.0, f"informado pelo usuário: E = {br(cm['E'], 1)} MPa"
    a, K = TIPOS_SOLO[cm["tipo"]]
    if cm.get("NSPT"):
        N, orig = cm["NSPT"], "N_SPT da camada"
    elif N_son is not None:
        N, orig = N_son, "N_SPT médio da sondagem dentro da camada"
    else:
        raise ValueError(f"camada {cm.get('nome')}: sem E e sem N_SPT (nem na camada nem na sondagem)")
    E = a * K * N
    return E * 1000.0, (f"Teixeira e Godoy (1996), {cm['tipo']}: E = α · K · N = {a} · {br(K)} · {br(N, 0)} = "
                        f"{br(E, 1)} MPa ({orig})")


def prof_minima(p):
    """Minimum Depth das buscas (manual e Slide): z1 ou o valor informado."""
    if p.get("prof_modo", PROF_Z1) == PROF_INF:
        return p["prof_min"], "informada pelo usuário"
    return p["z1"], (f"igual à profundidade da 1.ª linha z1 = {br(p['z1'], 2)} m: superfícies mais rasas não cruzam "
                     "grampo e são a ruptura local do topo da face, segura pelo paramento")


def FS_minimo(p):
    if p.get("fs_modo") == "informado":
        return p["FS_informado"], "informado pelo usuário"
    v, m = p["nivel_vidas"], p["nivel_materiais"]
    fs = FS_NBR11682[v][m]
    txt = (f"NBR 11682:2009, Tabela 3: nível de segurança contra danos a vidas humanas '{v}' e contra danos "
           f"materiais e ambientais '{m}' → FS = {br(fs, 1)}")
    if p.get("fs_majorar") == "sim":
        txt += f"; majorado em 10 %: {br(fs, 2)} · 1,10 = {br(fs * 1.1, 2)}"
        fs = round(fs * 1.1, 4)
    return fs, txt


def qs_camada(p, cm):
    """q_s (kPa) da camada e a explicação: ensaio ou correlação com o N_SPT."""
    if cm.get("qs"):
        return cm["qs"], f"ensaio de arrancamento informado: q_s = {br(cm['qs'], 1)} kPa"
    N = cm["NSPT"]
    a = 50 + 7.5 * N
    b = 67 + 60 * math.log(N) if N > 0 else 0.0
    if p["qs_metodo"] == QS_ORT97:
        return a, f"Ortigão (1997): q_s = 50 + 7,5 · {br(N, 0)} = {br(a, 1)} kPa"
    if p["qs_metodo"] == QS_ORS00:
        return b, f"Ortigão e Sayão (2000): q_s = 67 + 60 · ln {br(N, 0)} = {br(b, 1)} kPa"
    return min(a, b), (f"menor entre Ortigão (1997), 50 + 7,5 · {br(N, 0)} = {br(a, 1)}, e Ortigão e Sayão (2000), "
                       f"67 + 60 · ln {br(N, 0)} = {br(b, 1)} → q_s = {br(min(a, b), 1)} kPa")


def capacidade_barra(p, d_mm):
    """Área efetiva e capacidade admissível à tração de uma barra de diâmetro d (mm)."""
    d_ef = d_mm - 2 * p["e_sac"]
    A = math.pi * d_ef ** 2 / 4 * 1e-6                  # m²
    R_ult = p["fyk"] * 1000 * A                          # kN
    return {"d": d_mm, "d_ef": d_ef, "A_ef": A, "A_mm2": A * 1e6, "A_bruta_mm2": math.pi * d_mm ** 2 / 4,
            "R_ult": R_ult, "R_T": R_ult / p["FS_tracao"],
            "conta": (f"d_ef = d − 2·e_s = {br(d_mm, 1)} − 2 · {br(p['e_sac'], 2)} = {br(d_ef, 2)} mm; "
                      f"A_ef = π·d_ef²/4 = {br(A * 1e6, 1)} mm²; R_T = f_yk·A_ef / FS_t = {br(p['fyk'], 0)} · "
                      f"{br(A * 1e6, 1)} / 1000 / {br(p['FS_tracao'], 2)} = {br(R_ult / p['FS_tracao'], 1)} kN")}


def paramento(p, Smax):
    """Capacidades do paramento (LAZARTE et al., 2015, cap. 6) por grampo: punção e flexão."""
    h, fck, b = p["h_par"], p["fck_par"], p["b_placa"]
    Dc = b + h
    VN = 0.33 * math.sqrt(fck) * math.pi * Dc * h * 1000      # kN (fck em MPa, Dc e h em m → MN · 1000)
    As = p["As_tela"] * 1e-4                                  # m²/m
    fy = p["fy_tela"] * 1000                                  # kPa
    a = As * fy / (0.85 * fck * 1000 * 1.0)
    m = As * fy * (p["d_tela"] - a / 2)                       # kN·m/m
    return {"Dc": Dc, "VN": VN, "R_FP": VN, "m": m, "a": a,
            "conta_p": (f"D'c = b_PL + h = {br(b, 2)} + {br(h, 2)} = {br(Dc, 2)} m; V_N = 0,33·√f_ck·π·D'c·h = 0,33 · "
                        f"√{br(fck, 0)} · π · {br(Dc, 2)} · {br(h, 2)} · 1000 = {br(VN, 1)} kN; R_FP = C_P·V_N com C_P = 1"),
            "conta_m": (f"a = A_s·f_y/(0,85·f_ck·1 m) = {br(As * 1e4, 2)} cm²/m · {br(p['fy_tela'], 0)} MPa / (0,85 · "
                        f"{br(fck, 0)} MPa) = {br(a * 1000, 2)} mm; m = A_s·f_y·(d − a/2) = {br(m, 3)} kN·m/m")}


def paramento_grampo(p, Sh, Sv):
    """R_FF da flexão com os espaçamentos do arranjo e a capacidade admissível da cabeça R_F = mín / FS."""
    par = paramento(p, max(Sh, Sv))
    R_FF = p["C_F"] * (2 * par["m"]) * (8 * Sh / Sv)
    par.update({"R_FF": R_FF, "R_F": min(par["R_FP"], R_FF) / p["FS_paramento"],
                "conta_f": (f"R_FF = C_F · (m_neg + m_pos) · 8·S_h/S_v = {br(p['C_F'], 2)} · 2 · {br(par['m'], 3)} · "
                            f"8 · {br(Sh, 2)} / {br(Sv, 2)} = {br(R_FF, 1)} kN"),
                "conta_R": (f"R_F = mín(R_FP; R_FF) / FS_par = mín({br(par['R_FP'], 1)}; {br(R_FF, 1)}) / "
                            f"{br(p['FS_paramento'], 2)} = {br(min(par['R_FP'], R_FF) / p['FS_paramento'], 1)} kN")})
    return par


def derivados(p):
    """Valores calculados pelo programa a partir das entradas: [{k, rot, valor, un, conta}] e um dicionário."""
    out, d = [], {}

    def add(chave, rot, valor, un, conta):
        d[chave] = valor
        out.append({"k": chave, "rot": rot, "valor": valor, "un": un, "conta": conta})

    fs, txt = FS_minimo(p)
    add("FS_min", "FS mínimo da estabilidade global", fs, "", txt)
    pm, txt_pm = prof_minima(p)
    add("prof_min_ef", "Profundidade mínima das superfícies (Minimum Depth)", pm, "m", txt_pm)
    H = p["H"]
    add("x_crista", "Crista da face (x)", H * math.tan(math.radians(p["beta_face"])), "m",
        f"x = H · tan β = {br(H)} · tan {br(p['beta_face'], 1)}° = {br(H * math.tan(math.radians(p['beta_face'])))} m")
    z, qs = 0.0, []
    for i, cm in enumerate(p["camadas"]):
        v, t = qs_camada(p, cm)
        tu = math.pi * p["D_furo"] * v
        qs.append({"i": i, "nome": cm["nome"], "qs": v, "t_ult": tu, "t_adm": tu / p["FS_arrancamento"]})
        add(f"qs_{i}", f"q_s da camada {cm['nome']}", v, "kPa", t)
        add(f"t_{i}", f"Aderência admissível por metro de grampo (Bond Strength): {cm['nome']}", tu / p["FS_arrancamento"],
            "kN/m", f"t_adm = π·D·q_s / FS = π · {br(p['D_furo'], 3)} · {br(v, 1)} / {br(p['FS_arrancamento'], 2)} = "
                    f"{br(tu / p['FS_arrancamento'], 2)} kN/m (último {br(tu, 2)} kN/m)")
        z += cm["espessura"]
    d["qs"] = qs
    gr = grade(p)
    for dd in sorted(set(gr["d"])):
        b = capacidade_barra(p, dd)
        add(f"RT_{dd:g}", f"Tração admissível da barra φ{dd:g} mm (Tensile Capacity)", b["R_T"], "kN", b["conta"])
    pares = ([(gr["S"][0], p["Sh_unico"])] if p.get("modo") == UNICA else
             [(S, Sh) for S in gr["S"] for Sh in gr["Sh_lista"]] if "Sh_lista" in gr else [(S, S) for S in gr["S"]])
    for Sv, Sh in pares:
        lin = linhas(p, Sv)
        add(f"linhas_{Sv:g}", f"Linhas de grampos com S_v = {br(Sv, 2)} m", len(lin["z"]), "",
            lin["conta"])
        par = paramento_grampo(p, Sh, lin["Sv_real"])
        add(f"RF_{Sv:g}_{Sh:g}", f"Capacidade da cabeça (Plate Capacity) com S_h = {br(Sh, 2)} m", par["R_F"], "kN",
            par["conta_p"] + "; " + par["conta_m"] + "; " + par["conta_f"] + "; " + par["conta_R"])
    i0 = DESLOC[p["desloc_solo"]]
    dh = i0[0] * H
    add("delta_h", "Deslocamento horizontal estimado do topo", dh * 1000, "mm",
        f"LAZARTE et al. (2015): δh = (δh/H)_i · H = {br(i0[0], 4)} · {br(H)} = {br(dh * 1000, 1)} mm ({p['desloc_solo']})")
    if p.get("programa") == "plaxis":
        z = 0.0
        cam = []
        for i, cm in enumerate(p["camadas"]):
            E, txtE = E_camada(cm, N_sondagem(z, z + cm["espessura"], p.get("sondagem")))
            cam.append({"i": i, "nome": cm["nome"], "E": E, "E_txt": txtE, "psi": max(cm["phi"] - 30.0, 0.0),
                        "phi": cm["phi"]})
            z += cm["espessura"]
        d["camadas"] = cam
        fck = p["fck_par"]
        ai = min(0.8 + 0.2 * fck / 80, 1.0)
        Eci = ALFA_E[p["agregado"]] * 5600 * math.sqrt(fck)
        Ecs = ai * Eci * 1000                               # kPa
        h = p["h_par"]
        gm = sum(c["gamma"] * min(c["espessura"], max(H - zz, 0)) for c, zz in
                 zip(p["camadas"], [sum(x["espessura"] for x in p["camadas"][:k]) for k in range(len(p["camadas"]))])) / H
        d["placa"] = {"E": Ecs, "EA": Ecs * h, "EI": Ecs * h ** 3 / 12, "w": max(p["gamma_c"] - gm, 0.0) * h, "nu": 0.2}
        add("Ecs_par", "Módulo do concreto projetado E_cs", Ecs / 1e6, "GPa",
            f"NBR 6118, 8.2.8: E_ci = α_E·5600·√f_ck = {br(ALFA_E[p['agregado']], 1)} · 5600 · √{br(fck, 0)} = "
            f"{br(Eci, 0)} MPa; α_i = 0,8 + 0,2·f_ck/80 = {br(ai, 4)}; E_cs = α_i·E_ci = {br(Ecs / 1000, 0)} MPa")
        add("EA_par", "Placa do paramento: EA (PLAXIS)", Ecs * h, "kN/m", f"EA = E_cs·h = {br(Ecs, 0)} · {br(h, 3)}")
        add("EI_par", "Placa do paramento: EI (PLAXIS)", Ecs * h ** 3 / 12, "kN·m²/m",
            f"EI = E_cs·h³/12 = {br(Ecs, 0)} · {br(h, 3)}³ / 12")
        add("w_par", "Placa do paramento: w (PLAXIS)", d["placa"]["w"], "kN/m/m",
            f"w = (γc − γ_solo,médio)·h = ({br(p['gamma_c'], 1)} − {br(gm, 2)}) · {br(h, 3)} (γ médio das camadas na "
            "altura H; a placa ocupa o lugar do solo)")
        D = p["D_furo"]
        Af = math.pi * D ** 2 / 4
        d["E_eq"] = {}
        for dd in sorted(set(grade(p)["d"])):
            As = math.pi * (dd / 1000) ** 2 / 4
            Eeq = (E_ACO * As + p["E_calda"] * 1e6 * (Af - As)) / Af
            d["E_eq"][dd] = Eeq
            add(f"Eeq_{dd:g}", f"E equivalente do grampo φ{dd:g} mm (embedded beam row)", Eeq / 1e6, "GPa",
                f"E_eq = (E_s·A_s + E_g·A_g) / A_furo = (210 · {br(As * 1e4, 3)} + {br(p['E_calda'], 1)} · "
                f"{br((Af - As) * 1e4, 2)}) / {br(Af * 1e4, 2)} cm² (A_g = A_furo − A_s; bitola nominal)")
        for c in cam:
            add(f"E_{c['i']}", f"E da camada {c['nome']}", c["E"] / 1000, "MPa", c["E_txt"])
        for c in cam:
            add(f"psi_{c['i']}", f"Dilatancy angle ψ (PLAXIS): {c['nome']}", c["psi"], "°",
                f"Bolton (1986): ψ = máx(φ' − 30°; 0) = máx({br(c['phi'], 1)} − 30; 0) = {br(c['psi'], 1)}°")
    return out, d


def linhas(p, Sv):
    """Profundidades das linhas: de z1 até H − z_fundo, n = ⌈(H − z1 − z_fundo)/S_v⌉ + 1 linhas igualmente espaçadas."""
    H, z1, zf = p["H"], p["z1"], p["z_fundo"]
    vao = H - z1 - zf
    n = max(1, math.ceil(vao / Sv - 1e-9)) + 1
    s = vao / (n - 1) if n > 1 else 0.0
    zs = [round(z1 + k * s, 4) for k in range(n)]
    return {"z": zs, "Sv_real": s if n > 1 else Sv,
            "conta": (f"n = ⌈(H − z1 − z_fundo) / S_v⌉ + 1 = ⌈({br(H)} − {br(z1)} − {br(zf)}) / {br(Sv)}⌉ + 1 = {n}; "
                      f"S_v' = {br(vao)} / {n - 1} = {br(s, 3)} m; z = " + "; ".join(br(x, 2) for x in zs) + " m")}


def Sv_de_n(p, n):
    """S_v que dá exatamente n linhas em linhas(): (H − z1 − z_fundo)/(n − 1), arredondado para cima em 0,1 mm."""
    vao = p["H"] - p["z1"] - p["z_fundo"]
    return math.ceil(vao / (max(int(n), 2) - 1) * 1e4 - 1e-6) / 1e4


def L_de(p, LH):
    passo = p["passo_L"]
    return round(math.ceil(LH * p["H"] / passo - 1e-9) * passo, 4)


def grade(p):
    """Listas a combinar. Modo programa sem otimizador: só o arranjo informado na seção 6."""
    por_n = p.get("linhas_modo") == LIN_N
    if p.get("modo") == UNICA:
        Sv = Sv_de_n(p, p["n_unico"]) if por_n else p["Sv_unico"]
        return {"L": [p["L_unico"]], "S": [Sv], "Sh": p["Sh_unico"], "d": [p["d_unico"]], "i": [p["i_unico"]]}
    g = {"LH": sorted(set(p["v_LH"])), "d": sorted(set(p["v_d"])), "i": sorted(set(p["v_i"]))}
    if por_n:
        g["S"] = sorted({Sv_de_n(p, n) for n in p["v_n"]}, reverse=True)
        g["Sh_lista"] = sorted(set(p["v_Sh"]))
    else:
        g["S"] = sorted(set(p["v_S"]))
    return g
