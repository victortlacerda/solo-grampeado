# Programa do GEO5 2024 (solo grampeado)

## Como o app conversa com o GEO5

**Não é MCP e o GEO5 não tem API.** A integração é um **programa Python externo**, que opera o próprio
GEO5 como uma pessoa faria. Ele usa dois recursos que o GEO5 já tem:

1. **GEO5 XML** (*File > Import > GEO5 XML file into data*). O app escreve o modelo completo num arquivo XML no
   formato do GEO5: solos, perfil, geometria, água, sobrecargas, etapas, tirantes ou grampos e análises. Os números
   vão com vírgula e unidade (`"2,50[Length_m]"`), e as opções vão pelos GUIDs do GEO5.
2. **Relatório em texto** (*File > Print document > Save*, tipo *Simple text Unicode UTF-8*). O app lê dessa
   exportação os resultados: deslocamentos, momentos, forças, FS de cada análise e ficha necessária.

Entre os dois, a biblioteca **pywinauto** (automação de janelas do Windows) abre o executável do módulo, aciona
os menus pelo teclado, clica nas etapas ou no botão *Analyze*, preenche os diálogos de arquivo e fecha o GEO5
respondendo "No" ao "salvar?". Assim não ficam cópias de recuperação, e o aviso *Restoring files* não aparece na
próxima vez.

Fluxo de cada arranjo:

```
app (Python) ──gera──> modelo.xml ──File > Import──> GEO5 (módulo)
                                                  │ calcula (etapas / Analyze)
app (Python) <──lê──── relatorio.txt <──Print document > Save──┘
                       + arquivo nativo do GEO5 salvo para conferir
```

## Módulos usados

- **Slope Stability (.gst)**: o arranjo do app com os grampos como **Nails**: posição da cabeça, comprimento, inclinação e espaçamento. Entram também a resistência à tração da barra (Rt), a resistência ao arrancamento por metro (Tp, a menor t_adm das camadas que o grampo cruza) e a resistência da cabeça (Rf), todas calculadas pelo app. Spencer circular e poligonal com otimização, partindo do círculo e da cunha críticos do cálculo manual.

- **Nailed Slope (.ghr)**: o mesmo arranjo verificado como estrutura grampeada. O Nailed Slope **não importa XML**,
  então o caminho é outro:
  1. o **Sheeting Check** importa um GEO5 XML só com o perfil (solos, camadas, sobrecarga e água,
     `grampo/geo5/perfil_xml.py`) e copia os dados (*Edit > Copy data*);
  2. o **Nailed Slope** cola num projeto novo (*Edit > Paste data into new project*), que traz solos, perfil,
     sobrecarga, água e terreno;
  3. o programa preenche a tela, por mensagens do Windows e teclado: espessura do paramento e a face (*Geometry*,
     ponto 2 = profundidade H); um tipo de grampo por combinação de Rt, Tp e Rf (*Nail types*, tudo em *input*);
     a inclinação e cada grampo com profundidade, comprimento, espaçamento S_h e a junta do paramento (*Nails
     geometry*; o GEO5 exige a junta de cada grampo acima do grampo seguinte, então ela fica a meia distância
     entre as linhas e, na última, no fundo);
  4. *Internal stability* com três análises (botão + de *Analysis*): cunha plana e superfície quebrada, ambas com
     *Optimization of slip surface*, e *Bearing capacity of nails* (empuxo ativo × k_n contra mín(Rt; Tp·l));
     depois *Verification*: o bloco grampeado como muro de gravidade (tombamento e deslizamento);
  5. relatório em texto e o arquivo `.ghr` salvo, como nos outros módulos.

  Capacidade de carga da base (*Bearing cap.*): é uma entrada opcional da seção 9, a capacidade de carga última da
  fundação sob o bloco (R). Com valor, o programa escolhe *Input bearing capacity of foundation soil* e o GEO5
  compara a tensão na base com R / FS (1,50 na configuração Brasil). Em branco, escolhe *Do not calculate* e a
  memória diz que a verificação não foi feita. Se o Nailed Slope falhar, o resultado do Slope Stability continua valendo e a memória diz o
  motivo. A memória compara o deslizamento do bloco (app × GEO5) e a força máxima no grampo.

Na face vertical, a análise poligonal de Spencer do Slope Stability às vezes não acha solução: o app avisa e usa a
circular.

Todos usam o conjunto de configurações **"Brasil"** do GEO5 (*Settings* nº 32: concreto pela NBR 6118-2014). Por
isso cada solo leva também os dados de *Settlement analysis* (módulo oedométrico, Eoed); sem eles, o GEO5 recusa
o XML (erro E514).

## Onde está o código

| Arquivo | O que faz |
|---|---|
| `programa_geo5.py`, `PROGRAMA_GEO5.bat` | abre a interface no navegador (porta 8787) ou roda um projeto salvo (`--projeto x.json`) |
| `grampo/geo5/driver.py` | o "driver": abre o módulo, importa o XML, calcula, exporta o relatório, salva e fecha (pywinauto) |
| `grampo/geo5/sheeting.py` | gera o XML do Sheeting Check e lê o relatório dele |
| `grampo/geo5/perfil_xml.py` | gera o XML só com o perfil, que o Sheeting Check importa e copia para o Nailed Slope |
| `grampo/geo5/nailed.py` | preenche o Nailed Slope (geometria, tipos de grampo, grampos), roda as análises e lê o relatório |
| `grampo/geo5/talude.py` | gera o XML do Slope Stability (inclusive anti-slide piles, anchors e nails) e lê o relatório |
| `grampo/geo5/motor.py` | o motor do app: monta o caso de cada arranjo, chama os módulos e devolve FS, deslocamentos, forças e as linhas da memória |
| `grampo/geo5/nomes.py` | com o programa GEO5, troca nos textos da tela e da memória os nomes dos outros programas pelos nomes reais do GEO5 |
| `grampo/geo5/modelos/` | modelo exportado do GEO5 com a configuração Brasil, usado como base dos XML |

Cada arranjo calculada fica em `resultados/<projeto>_geo5/casos/<arranjo>/`, com o XML enviado, o relatório
em texto lido, o arquivo nativo do GEO5 (abra no GEO5 2024 com *File > Open*) e `resultados.json`. Uma
arranjo já calculada não volta ao GEO5.

## Como usar

1. GEO5 2024 instalado (o padrão é `C:\Users\User\Desktop\GEO5 2024 EN`; outra pasta: `PROGRAMA_GEO5.bat --geo5 "D:\GEO5 2024 EN"`).
2. `pip install -r requirements.txt` (inclui o `pywinauto`; só Windows).
3. Dois cliques em `PROGRAMA_GEO5.bat`.
4. **Enquanto roda, não mexa nas janelas do GEO5.** O programa usa teclado e mouse virtuais nelas; o resto do
   computador pode ser usado normalmente.

## Validação

Arranjo do guia (L = 8 m, S = 1,5 m, φ25 mm, i = 15°). FS de 1,35 no GEO5 contra 1,57 no cálculo manual. Cerca de 3 min por arranjo.
