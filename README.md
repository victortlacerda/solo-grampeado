# solo-grampeado

**GEO5 2024:** também há o programa do GEO5 (`PROGRAMA_GEO5.bat`). Como ele se conecta ao GEO5 (sem API: GEO5 XML + automação da janela em Python) está em [GEO5.md](GEO5.md).

Dois programas para dimensionar uma **contenção em solo grampeado** (grampos de barra de aço em furo com calda
de cimento e paramento de concreto projetado), um para o **Slide (6.0)** e outro para o **PLAXIS 2D**. Segue o
padrão dos apps [cortina-atirantada](https://github.com/victortlacerda/cortina-atirantada) e
[estabilidade-taludes](https://github.com/victortlacerda/estabilidade-taludes): você preenche os dados numa
página HTML (ou no terminal), o programa calcula à mão todos os arranjos das listas, escolhe os melhores pela
fronteira de Pareto custo × FS, monta o modelo no programa, roda, lê os resultados, corrige os reprovados e
entrega:

- **FS de todo arranjo** (manual e do programa; no PLAXIS também o deslocamento do paramento e a força axial em
  cada grampo);
- verificações do guia: estabilidade global (cunhas planas e Bishop com os grampos), deslizamento do bloco
  grampeado, punção e flexão do paramento, tração na barra, deslocamento estimado;
- ranking: mais econômico, equilibrado e mais conservador;
- **memória de cálculo** passo a passo em HTML, PDF e Word (padrão ABNT, texto em preto e branco, figuras
  coloridas), com croquis, diagrama de capacidade dos grampos, forças em cada grampo e prints do Slide.

Base técnica: Guia de dimensionamento de solo grampeado do autor, LAZARTE et al. (2015, FHWA GEC 7) e
NBR 16920-2 (ABNT, 2021); q_s pelas correlações de Ortigão (1997) e Ortigão e Sayão (2000) com o N_SPT (a menor
das duas, ou o ensaio de arrancamento da camada). Histórico em [HISTORICO.md](HISTORICO.md), próximos passos em
[ROADMAP.md](ROADMAP.md).

## Como usar

1. Uma vez: `windows\INSTALAR_DEPENDENCIAS.bat`.
2. Dois cliques em **`PROGRAMA_SLIDE.bat`** ou **`PROGRAMA_PLAXIS.bat`**. Abre o navegador em
   `http://127.0.0.1:8786` (Slide) ou `:8785` (PLAXIS); portas diferentes das dos outros apps, para todos
   poderem ficar abertos juntos.
3. Na seção **Calcular** (embaixo, acima do botão), escolha o **modo de cálculo** e a **memória de cálculo**:
   - **1. Só triagem**: cálculo manual de todas as combinações da aba **Arranjos**, sem abrir o programa.
   - **2. Programa sem otimizador**: você monta um arranjo (L, S_v, S_h, barra e inclinação, na seção 6) e o
     Slide/PLAXIS calcula só ele. Sem correção e sem ranking.
   - **3. Programa com otimizador**: triagem de todas as combinações de L/H, espaçamento, barra e inclinação;
     os melhores vão ao Slide/PLAXIS, os reprovados voltam corrigidos (grampos mais longos ou mais próximos) e
     sai o ranking (aba **Arranjos e otimizador**).
   Preencha de cima para baixo. À direita, a seção em escala acompanha o que você digita (face, grampos, NA,
   sobrecarga, grelha e contorno) e o painel "Calculado pelo programa" mostra cada valor adotado com a conta.
4. Um botão só, **Calcular**, que segue o modo escolhido.
   - Slide: o motor é o `aslidew.exe` da pasta do Slide (padrão `C:\Users\User\Desktop\Slide`); os prints de
     tela abrem o `Slide.exe` e o `SlideInterpret.exe` dessa mesma pasta.
   - PLAXIS: a senha do servidor de scripts vai no campo da página, na variável `PLAXIS_PASSWORD` ou em
     `windows\senha_plaxis.txt` (nunca no projeto nem no GitHub).
5. Resultados em `resultados\<projeto>_<programa>\`: `triagem.csv`, `analisadas.json`, `resumo.json`,
   `figuras\`, `casos\<caso>\` (modelos `.slim`/`.p2dx`) e `memoria\memoria_de_calculo.{html,pdf,docx}`.
   Pode interromper: ao rodar de novo, o que já foi calculado é lido do disco.

Linha de comando: `python programa_slide.py --projeto exemplos\exemplo_guia_8m.json [--so-triagem]`.

## Entradas

| Seção | Conteúdo |
|---|---|
| 1. Identificação | nome, obra, responsável, empresa, cidade, observações |
| 2. Escavação e sobrecarga | H; inclinação da face β; terreno atrás da crista escolhido por figura (horizontal, inclinado, com berma, descendo, poligonal...); sobrecarga q e sua faixa; arranjo único (modo 2) |
| 3. Camadas | nome, espessura, γ, γsat, c', φ', N_SPT, q_s de ensaio (PLAXIS também tipo, E, ν) |
| 4. Sondagem | N_SPT por metro (só PLAXIS, para o E), digitado ou importado da planilha padrão .xlsx, que se baixa na própria seção |
| 5. Água | com/sem NA; profundidade do NA atrás da crista e abaixo do fundo; γw |
| 6. Grampos | linhas pelo espaçamento S_v ou pelo número n; z1, distância ao fundo, barra (f_yk, sacrifício), furo D, método do q_s, FS de arrancamento e de tração, E da calda (PLAXIS) |
| 7. Paramento | espessura, f_ck, tela, placa, C_F, FS, γc, agregado (E do concreto, PLAXIS) |
| 8. Arranjos | listas de L/H, espaçamento S (S_v = S_h), barra e inclinação; passo de L; Pareto; rodadas |
| 9. Critérios | FS mínimo pela NBR 11682 (Tabela 3) ou informado; FS ao deslizamento; tipo de solo do deslocamento; deslocamento máximo |
| 10. Cálculo manual | fatias, grelha de centros, raios, profundidade mínima (padrão z1), passo das cunhas |
| 11. Preços | perfuração com calda, aço, cabeça, paramento |
| 12. PLAXIS / Slide | caminhos, porta, malha, modelos de solo, Rinter; Force Application e Bond Strength do Soil Nail, prints |
| 13. Contorno | frente, atrás da ponta do grampo mais longo e fundo, em múltiplos de H |

## O que é calculado

- **Linhas**: n = ⌈(H − z1 − z_fundo)/S_v⌉ + 1 linhas igualmente espaçadas (S_v' ≤ S_v).
- **Grampo**: t_adm = π·D·q_s / FS_arr por camada; R_T = f_yk·A_ef / FS_t com a espessura de sacrifício;
  R_F = mín(punção, flexão do paramento) / FS_par. Força numa superfície que cruza o grampo a t* da cabeça:
  T = mín[aderência atrás, R_T, R_F + aderência à frente].
- **Estabilidade global** (manual): cunhas planas saindo no pé e entre linhas e Bishop simplificado com as forças
  dos grampos; também sem grampos, para mostrar a necessidade da contenção. Superfícies mais rasas que a
  1.ª linha não cruzam grampo e ficam para o paramento (Minimum Depth = z1 por padrão).
- **Slide**: grampos como **Soil Nail** (Tensile Capacity = R_T, Plate Capacity = R_F, Bond Strength por material,
  Out-of-Plane Spacing = S_h, força ativa), buscas circular e não circular, 9 métodos; governa o menor entre
  Spencer e GLE.
- **PLAXIS**: K0 procedure, sobrecarga e, para cada linha, escavação até meia distância abaixo da linha seguida
  do grampo (embedded beam row) e do trecho de paramento (placa); Safety. [não testado no PLAXIS real]
- Sem **viga de coroamento** e sem o **método da viga sobre apoio elástico**: o paramento é verificado à punção e à flexão na cabeça de cada grampo.
- **Deslizamento**, **paramento** (T0 = T_máx·[0,6 + 0,2(S_máx − 1)]) e **deslocamento** (δh/H de LAZARTE et
  al., 2015).

## Conferido

- Exemplo de 8 m do guia (5 linhas, L = 8 m, S = 1,5 m, φ25, i = 15°): q_s, t_adm, R_T, R_F, cunha 1,57 e sem
  grampos 0,50, deslizamento 3,00, T0 86,5 kN e δh 24 mm iguais aos do guia.
- No Slide 6.0 real: Bishop simplificado com grampos 1,621 (manual 1,610); governa GLE não circular 1,525.

## Testes

`python testes\teste_slide_falso.py` e `python testes\teste_plaxis_falso.py` rodam o fluxo completo com um
`aslidew.exe` e um `plxscripting` falsos (números inventados, só para testar o fluxo).
