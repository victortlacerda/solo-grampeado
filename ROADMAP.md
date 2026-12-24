# ROADMAP

## Conferir

- [x] PLAXIS 2D real (2024.2): `exemplos\exemplo_guia_8m.json` rodado em 24/12/2026, FS 1,582 (manual 1,572), u_max 26 mm
      row (Connection na cabeça, T_skin linear), desativação das faixas e a unidade da força axial lida (o
      programa multiplica o N do Output por S_h).
- [ ] Tabela 3 da NBR 11682 e tabelas de FS da NBR 16920-2: conferir os valores padrão em `grampo/entrada.py`.
- [ ] Fatores de δh/H e C da tabela de deslocamentos de LAZARTE et al. (2015) (`DESLOC` em `entrada.py`).

## Próximos passos

- [ ] Verificação da altura livre de cada etapa de escavação (antes do grampo) no cálculo manual.
- [ ] Aderência por camada também no PLAXIS (resistência Multilinear ao longo do grampo).
- [ ] Superfícies não circulares no cálculo manual, para conferir a busca não circular do Slide.
- [ ] Espaçamentos S_v e S_h diferentes no otimizador; comprimentos diferentes por linha.
- [ ] Sismo (coeficiente horizontal) e drenos.
