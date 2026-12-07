# diagnostic-006: carta de projeto latência × ganho (oráculo perfeito): análise

- Job #58 (RTX), commit d3cda78.
- 1620 chamadas de MBSTOI em 16,5 min.
- **Controle C1:** 126 checagens de reuso, 0 divergências (tolerância 1e-12). A recomposição reproduz bit a bit os escores congelados de 003/004.
- Pré-registro: [PREREGISTRATION.md](PREREGISTRATION.md).
- Tabelas: `tables/surface.csv`, `tables/latency_budget.csv`, `tables/separators_on_surface.csv`.
- Figuras: `figures/fig1_design_chart.*` e `figures/fig2_B_vs_D.*`.
- Código: `aar_pilot/report_surface.py`.

## Resultado central: orçamento de latência D_max(G)

Critério pré-registrado: o maior D da grade tal que, para todo D' ≤ D, o B médio (18 cenas) seja > 0 e as 3 médias por díade sejam > 0. A versão estrita exige 18/18 cenas > 0.

| G (dB) | c = g_A − 1 | D_max | D_max (ms) | próximo D da grade | D_max estrito |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 1,00 | 0 | 0 | 32 (0,73 ms) | 0 |
| 8 | 1,51 | 96 | 2,18 | 128 (2,90 ms) | 96 |
| 10 | 2,16 | 256 | 5,80 | 384 (8,71 ms) | 192 (4,35 ms) |
| 12,5 | 3,22 | 256 | 5,80 | 384 | 256 |
| 14,5 | 4,31 | 384 | 8,71 | 512 (11,61 ms) | 256 |
| 17,5 | 6,50 | 384 | 8,71 | 512 | 256 |
| 20 | 9,00 | 384 | 8,71 | 512 | 384 |

B médio, com o número de cenas > 0 em 18 (o asterisco marca as 3 díades > 0):

| G \ D (ms) | 0 | 0,73 | 1,45 | 2,18 | 2,90 | 4,35 | 5,80 | 8,71 | 11,61 | 17,41 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | +0,097* 18 | +0,003 14 | −0,015 4 | −0,043 0 | −0,047 0 | −0,029 0 | −0,057 0 | −0,081 0 | −0,086 0 | −0,106 0 |
| 8 | +0,122* 18 | +0,056* 18 | +0,045* 18 | +0,023* 18 | +0,009 12 | +0,013* 14 | −0,023 2 | −0,059 0 | −0,081 0 | −0,122 0 |
| 10 | +0,143* 18 | +0,103* 18 | +0,095* 18 | +0,081* 18 | +0,068* 18 | +0,058* 18 | +0,023* 16 | −0,021 6 | −0,060 2 | −0,120 0 |
| 12,5 | +0,165* 18 | +0,144* 18 | +0,137* 18 | +0,128* 18 | +0,116* 18 | +0,098* 18 | +0,066* 18 | +0,016 12 | −0,034 2 | −0,111 0 |
| 14,5 | +0,180* 18 | +0,168* 18 | +0,161* 18 | +0,153* 18 | +0,141* 18 | +0,121* 18 | +0,090* 18 | +0,037* 14 | −0,018 8 | −0,103 0 |
| 17,5 | +0,197* 18 | +0,192* 18 | +0,186* 18 | +0,178* 18 | +0,167* 18 | +0,144* 18 | +0,114* 18 | +0,057* 16 | −0,001 10 | −0,093 2 |
| 20 | +0,209* 18 | +0,206* 18 | +0,200* 18 | +0,192* 18 | +0,181* 18 | +0,157* 18 | +0,127* 18 | +0,069* 18 | +0,009 10 | −0,087 2 |
| só reforço, 10 | +0,249 | +0,247 | +0,241 | +0,233 | +0,222 | +0,194 | +0,162 | +0,097 | +0,033 (12) | −0,069 (2) |
| só reforço, 14,5 | +0,254 | +0,252 | +0,246 | +0,237 | +0,226 | +0,198 | +0,165 | +0,100 | +0,036 (12) | −0,067 (2) |

## Hipóteses

- **H8 (orçamento em 10 dB ∈ {192, 256}): confirmada.**
  - D_max(10 dB) = 256 amostras (5,80 ms); na versão estrita, 192 (4,35 ms).
  - O cruzamento do B médio fica entre 5,80 e 8,71 ms, coerente com o ≈5,5–6 ms do diagnostic-001.
- **H9 (o ganho amplia o orçamento): confirmada.**
  - D_max é não decrescente em G ∈ [8, 20]: 96 → 256 → 256 → 384 → 384 → 384.
  - D_max = 384 (8,71 ms) a partir de 14,5 dB, e D_max(20) < 768.
  - O orçamento satura em ≈8,7 ms. Mesmo c = 9 (o reforço 19 dB acima do direto) não aguenta 11,6 ms com as 3 díades positivas.
- **H10 (vale do pente raso): confirmada.**
  - Em G = 6 dB (c = 1,0), B < 0 para todo D ≥ 64 (0/18 a partir de 96).
  - Em D = 0, todos os G são positivos (18/18).
  - A 6 dB, mesmo 0,73 ms já é marginal (+0,003, 14/18).
- **H11 (penalidade da métrica): confirmada, com o cruzamento mais tarde que o previsto.**
  - O "só reforço" decresce monotonicamente com D e é positivo até 8,71 ms (18/18).
  - Ele cruza zero entre 11,61 ms (+0,033, 12/18) e 17,41 ms (−0,069).
  - Leitura: de 0,73 a 8,71 ms, onde o "só reforço" é positivo e o direto + reforço perde, **a perda é do pente** (direto + reforço atrasado). Em 17,4 ms os dois são negativos, e a penalidade da métrica ao atraso puro é coexplicação.

## Leitura física

- O ganho de atenção funciona como **profundidade do pente** e não como inteligibilidade "extra". Com c pequeno os vales do pente destroem o benefício: em 6 dB (c = 1,0) há notches completos, e em 8 dB (c = 1,5) o ripple é de ~14 dB. Eles já agem a partir de ~1–3 ms. Com c ≥ 3,2 (≥ 12,5 dB) o pente fica raso (≤ 5,6 dB) e o atraso tolerável sobe até o limite que a própria métrica impõe ao atraso puro (≈ 9 a 12 ms).
- **Separadores reais sobre a carta** (marcadores na figura 1; λ = 1 → 10 dB, λ = 2 → 14,53 dB):
  - A **MASK 64/32 em 14,5 dB é o único separador real com B > 0 em todas as cenas: +0,024 (18/18).** O oráculo no mesmo ponto dá +0,153, então ainda falta 0,13 de separação.
  - A MASK 64/32 em 10 dB dá −0,014 (2/18).
  - A AuxIVA 64/32 dá −0,010 (6/18) em 10 dB e −0,011 (6/18) em 14,5 dB.
  - Em 4,35 ms: MASK +0,006 (13/18) em 14,5 dB.
  - Em 17,4 ms todos ficam entre −0,11 e −0,16.
- Para um sistema real, a carta diz: com G ≈ 10 dB o ramo do separador precisa de D ≤ ~5 ms (estrito: 4,35 ms). Com G ≈ 14,5 dB, D ≤ ~8,7 ms (estrito: 5,8 ms). Acima de ~11,6 ms nenhum ganho testado salva o AAR. **Dentro do orçamento, o gargalo passa a ser a separação** (figura 3, diagnostic-007).

## Limites

- Exploratório: as mesmas 18 cenas de validação já vistas.
- Só MBSTOI, invariante a nível. O custo físico de G alto (realimentação, saída máxima, loudness) não aparece aqui e precisa do HASPI e de um teto físico.
- Anecoico. O direto é de banda larga (a ventilação open-fit real deixa passar sobretudo os graves).
