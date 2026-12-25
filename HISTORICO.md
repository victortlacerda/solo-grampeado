# HISTÓRICO

## 24/12/2026: primeira rodada no PLAXIS 2D real (2024.2)

Exemplo do guia (8 m, 5 linhas, L = 8 m, φ25, 1,5 × 1,5 m): FS do PLAXIS (Safety, Mohr-Coulomb) 1,582 contra 1,572
do cálculo manual (cunha plana), aprovado; deslocamento horizontal máximo 26 mm e recalque 14 mm. Até chegar lá,
três correções:

- `geometria.regioes` com o terreno antes da escavação: o pé (xc, −H) também tem x = xc e entrava na linha do
  terreno original, que ia de (xmin, 0) ao pé. As faixas de escavação saíam inclinadas e deixavam um vazio junto ao
  paramento; a fase da sobrecarga desabava (LogInfo 103). Agora a linha original é horizontal na cota da crista.
- Fases: escavar a faixa numa fase e instalar os grampos na seguinte deixava o corte livre de 1,75 m, que desaba no
  PLAXIS com c' = 5 kPa, φ' = 25° e q = 10 kPa (altura crítica de Rankine ≈ 0,7 m; LogInfo 101). Agora cada fase
  escava a faixa e ativa o concreto projetado, a interface e os grampos dela (8 fases no exemplo).
- `motor.abrir`: o mplot3d é importado antes de entrar o site-packages do Python do PLAXIS, que tem outro
  matplotlib e quebrava a vista 3D da memória.

## 22/12/2026: sobrecarga vertical no Slide em terreno inclinado

O ângulo da Distributed Load do Slide é medido a partir do trecho: com 270° num trecho inclinado a carga ficava
normal ao talude (achado no Slide real pela cortina em balanço). Agora cada trecho vai com 270° + inclinação do
trecho, e a carga fica vertical. No teste com berma, o trecho de 25° antes da berma estava com a carga normal ao
talude; em terreno horizontal nada muda.

## 22/12/2026: empuxo do deslizamento com terreno quebrado

Nos muros apareceu empuxo subestimado com a inclinação equivalente do terreno. Aqui também: com o talude começando
depois de B (ex.: horizontal por 9 m e talude de 4 m), o Rankine com ω médio até x = B dava 232 kN/m e a maior cunha
plana sobre o terreno real 347 kN/m (+49 %). Agora P_a = máx(Rankine; maior cunha plana de Coulomb atrás de x = B,
com camadas, sobrecarga e δ = ω), em `verificacoes.cunha_maxima`. O exemplo do guia não muda (FS 3,00). A
estabilidade global (cunhas e Bishop) já usava o terreno real.

## 22/12/2026: cotas editáveis no croqui

Pedido: digitar as dimensões direto no desenho esquemático, como no GEO5.

- `interface/cotas.js` (sem dependência do resto do app): traços de cota verdes e caixinhas por cima do SVG ligadas
  aos campos do formulário (`#f_<campo>`), nos dois sentidos; o croqui é redesenhado sem perder o foco.
- No solo grampeado: H, β, z1, z_fundo, S_v ou n (arranjo único; no otimizador o S_v' só aparece), L e i (arranjo
  único), q e as cotas de cada tipo de terreno (ω, h, a, b, ω2, h2).

## 22/12/2026: número de linhas, tipos de terreno e vista 3D

Pedido: poder escolher quantas linhas de grampos, vista 3D como a do GEO5 e as configurações de terreno do GEO5.

- Linhas: campo "Como definir as linhas de grampos" (seção 6): pelo espaçamento S_v (como antes) ou pelo número de
  linhas n (S_v' = (H − z1 − z_fundo)/(n − 1)). No otimizador entram as listas de n e de S_h; a correção (2) vira uma
  linha a mais. S_v' abaixo de 1,00 m é recusado (GONDIM, 2018).
- Terreno atrás da crista (`grampo/terreno.py` e `interface/terrenos.js`, sem dependência do resto do app, para os
  outros apps): horizontal, inclinado sem fim, inclinado e horizontal, horizontal-inclinado-horizontal, dois taludes
  com berma, descendo e horizontal, poligonal por pontos; escolha por figura na tela. Vale para o cálculo manual, o
  Slide, o PLAXIS e o deslizamento (ω equivalente da crista até o fundo do bloco). Projetos antigos com ω > 0 abrem
  como "inclinado e horizontal".
- Vista 3D: `interface/vista3d.js` (SVG, girar com o mouse) e `grampo/vista3d.py` (figura da memória), com camadas,
  paramento, cabeças e grampos em 5 colunas fora do plano.
- Conferido no Slide real: terreno com berma, 6 linhas, sobrecarga começando na berma (geometria e carga certas no
  modelo).

## 21/12/2026: nomes padronizados da viga

Pedido: chamar sempre de **método da viga sobre apoio elástico** o cálculo de viga contínua e de **viga de
coroamento** a viga no topo. Aqui não há nenhum dos dois; a memória e o README passaram a dizer isso com esses
nomes.

## 20/12/2026: primeira versão do solo grampeado

Pedido: adaptar um programa de solo grampeado com base nos apps da cortina atirantada e da estabilidade de
taludes, com versões para o Slide e o PLAXIS, os três modos de cálculo, memória ABNT com prints e croquis, nada
de valor arbitrário e rótulos com os nomes do Slide e do PLAXIS. Decisões combinadas: FHWA GEC 7 (LAZARTE et
al., 2015) com as verificações da NBR 16920-2 do guia do autor; q_s pelo N_SPT (menor entre Ortigão 1997 e
Ortigão e Sayão 2000) ou pelo ensaio da camada; face vertical ou inclinada, talude acima da crista, camadas
horizontais e NA único; sem viga de coroamento; PLAXIS 2D; barra CA-50 ou de rosca contínua.

- Estrutura copiada do app estabilidade-taludes (servidor, interface, documento, figuras do Slide e do PLAXIS)
  e pacote renomeado para `grampo`.
- `entrada.py`: seções 1 a 13, valores padrão do guia (perfil de três camadas, H = 8 m), derivados com a conta
  (q_s, t_adm, R_T, R_F, linhas, δh, E do concreto e E equivalente do grampo no PLAXIS).
- `lem.py`: grampos com força limitada por aderência, tração e cabeça; cunhas planas e Bishop simplificado com
  os grampos, com e sem grampos. `verificacoes.py`: deslizamento, paramento e deslocamento.
- `alternativas.py`: arranjos L/H × S × φ × i, Pareto custo × robustez, correção dos reprovados
  (L·r e S/√r com r = FS_mín/FS).
- Slide: Soil Nail = `type: 3` nos anchor types do .sli (conferido no aslidew.exe: o FS reage à Plate Capacity e à
  Bond Strength), Bond Strength por material, leitura de volta de cada valor. Sobrecarga sobre o terreno atrás
  da crista (corrigido: na face vertical ela começava no pé).
- Profundidade mínima das superfícies igual a z1 por padrão: no Slide aparecia um círculo de 1 m no topo da face,
  acima da 1.ª linha, com FS 0,90, que não cruza grampo nenhum (ruptura local, segura pelo paramento).
- PLAXIS: placa do paramento em trechos, embedded beam row por grampo, uma escavação e uma instalação por linha,
  Safety; extração do deslocamento do paramento e da força axial nos grampos. [não testado no PLAXIS real]
- Memória completa e simplificada reescritas para grampos: método, capacidades, superfícies críticas com a força
  de cada grampo e o modo que governa, deslizamento, paramento, deslocamento, prints do Slide, custo.
- Conferido com o exemplo de 8 m do guia (cunha 1,57, deslizamento 3,00, T0 86,5 kN) e no Slide real (Bishop
  com grampos 1,621 × 1,610 à mão; governa GLE não circular 1,525).

- 25/12/2026: sondagem SPT importada de planilha .xlsx, com botão para baixar a planilha padrão (planilha_ensaios.py, o mesmo arquivo dos apps de CPT). Teste: testes/teste_planilha_ensaios.py.
