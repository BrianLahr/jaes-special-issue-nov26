# diagnostic-005: correção da AuxIVA (salvaguarda de identidade + calibração curta), 64/32, D = 96

Pré-registro: `PREREGISTRATION.md` (`dbcb2c2`, publicado antes dos escores). Código: `912d6d5`. Relatório: `aar_pilot/report_safeguard.py`. **Exploratório:** R, K e a calibração foram escolhidos no mesmo conjunto de validação (3 díades, 18 cenas). Só 64/32 foi executado: a projeção com 128/64 passava do orçamento de ~60 min de fila (cada configuração custa célula ~1 min + grade ~8 min + λ ~4,5 min).

## Controles

- **C1:** em todas as configurações, λ = 1 reproduz bit a bit os escores do próprio run (72/72 por configuração, diferença máxima 0; `*/D96/reuse_checks.json`).
- **ORACLE0, ORACLE_D e UNPROC** são idênticos aos de `diagnostic-004` em todas as configurações (90 linhas cada, diferença 0; `tables/checks_and_hypotheses.json`). Fechamentos B + L_delay + L_res e L_res = L_gate + L_est com erro 0.
- **S2 contra REF:** mesma decisão, nenhuma troca, B igual até o ruído de temporização da política `drop` (máscara −0,0139 nos dois; AuxIVA −0,0099 contra −0,0097). Os overruns variam entre execuções (REF 54, S2 7 blocos de AuxIVA em 18 cenas), porque o prazo é medido em Python/Windows.

## Medido

### Identidade (pós-hoc, só no avaliador; `tables/identity_by_scene.csv`)

| Config. | Calibração | Salvaguarda | Fallback | Trocas | Janelas de 1 s erradas | Cenas com janela errada |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| REF | 2,0 s | não | 0,333 | — | 6 | 2 |
| S2 | 2,0 s | sim | 0,333 | 0 | 6 | 2 |
| S1 | 1,0 s | sim | 0,176 | 3 | 11 | 4 |
| S05 | 0,5 s | sim | 0,084 | 3 | 13 | 5 |
| C05 | 0,5 s | não | 0,084 | — | 23 | 5 |

- Nas duas cenas de deriva (`p094-p095_-060`, `-120`), a salvaguarda **nunca discordou** da decisão inicial em nenhuma configuração. As reavaliações dão o mesmo rótulo com margens de 3 a 38 dB, enquanto o avaliador mostra o falante errado de ~1 a ~5 s e o certo só na última janela.
- Onde o erro é visível aos templates, a salvaguarda corrige. Com calibração curta, a primeira decisão erra em `p092-p093_-020`, `p092-p093_-060` e `p094-p095_-020`. A salvaguarda troca aos 2,0–2,5 s e as janelas seguintes ficam corretas (S1, S05). Sem salvaguarda (C05), essas três cenas ficam erradas até o fim (fração 1,0). Nenhuma troca espúria: as 16 cenas corretas em REF continuam sem janela errada em S2.

### Benefício da AuxIVA por λ (`tables/summary_config_lambda.csv`; figura `figures/fig_safeguard_D96`)

| λ | REF | S2 | S1 | S05 | C05 | Máscara |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | −0,0099 (6) | −0,0097 (6) | **−0,0083 (6)** | −0,0199 (4) | −0,0334 (4) | −0,0139 (2) |
| 1,5 | −0,0083 (6) | −0,0081 (6) | **−0,0054 (8)** | −0,0217 (4) | −0,0404 (4) | +0,0139 (18) |
| 2 | −0,0115 (6) | −0,0113 (6) | **−0,0093 (9)** | −0,0287 (4) | −0,0512 (4) | +0,0236 (18) |
| 3 | −0,0189 (6) | −0,0186 (6) | −0,0195 (7) | −0,0422 (4) | −0,0704 (4) | +0,0307 (18) |
| 4 | −0,0243 (6) | −0,0240 (6) | −0,0269 (7) | −0,0515 (4) | −0,0841 (4) | +0,0332 (18) |

Entre parênteses, cenas com B > 0, de 18. A máscara é a mesma em todas as configurações (±0,0003).

### Decomposição em λ = 1

| Config. | L_gate | L_est | L_res |
| --- | ---: | ---: | ---: |
| REF | 0,038 | 0,053 | 0,091 |
| S1 | 0,017 | 0,072 | 0,089 |
| S05 | 0,017 | 0,084 | 0,101 |
| C05 | 0,016 | 0,098 | 0,114 |

Só reforço (λ → ∞): AuxIVA −0,256 (REF), −0,155 (S1), −0,102 (S05), −0,159 (C05); máscara +0,036 (18/18); `tables/only_reinforcement.csv`.

Sem as duas cenas de deriva (análise **não** pré-registrada, 16 cenas), S1 dá +0,004, +0,012 e +0,012 em λ = 1, 1,5 e 2 (6, 8 e 9 de 16 positivas), contra REF +0,000, +0,005 e +0,005.

## Veredito das hipóteses

| Hipótese | Resultado |
| --- | --- |
| **H5** (S2 elimina as janelas erradas nas cenas de deriva: ≥ 0,5 → ≤ 0,25, sem trocas espúrias) | **Refutada.** 0,75 → 0,75 nas duas. A salvaguarda fica inerte porque a regra de templates não vê esse erro. A parte "sem trocas espúrias" foi satisfeita |
| **H6** (calibração curta reduz L_gate ~ proporcional ao fallback; pode aumentar erros iniciais) | **Confirmada em sentido, não em proporção.** O fallback cai 0,33 → 0,18 → 0,08, mas L_gate cai 0,038 → 0,017 e para aí. Os erros iniciais aumentam (6 → 11 → 13 janelas). O que era L_gate reaparece como L_est (0,053 → 0,072 → 0,084): o filtro começa a reforçar menos convergido. A salvaguarda reduz os erros da calibração curta de 23 (C05) para 13 (S05) janelas e melhora B em +0,014 em λ = 1 |
| **H7** (melhor entre S1/S05 com B > 0 em ≥ 10/18 para λ ≥ 2) | **Refutada.** S1: 9, 7 e 7 de 18 em λ = 2, 3 e 4. S05: 4/18 |

## Interpretação

1. **A deriva de `p094-p095_-060/-120` não é uma troca de rótulo que a regra espacial enxergue.** No período errado, o melhor custo de atribuição é alto (13 a 21 dB), contra 1 a 5 dB quando a saída fica correta e contra ~1 a 4 dB em cenas sãs a 20°. A margem entre as duas permutações é grande, mas compara **dois ajustes ruins**. A matriz de mistura estimada nesse período não representa bem a direção das fontes, e o rótulo "confiante" não é evidência de identidade correta. Somando todas as reavaliações de S2/S1/S05 (449; pós-hoc, aproximado pela janela de 1 s que contém cada reavaliação), um limiar de 10 dB no melhor custo sinalizaria 80 % das reavaliações em janelas erradas e 16 % das corretas. É uma pista para um critério de confiabilidade **absoluto** (não só a margem), não um resultado: foi visto nos mesmos dados.
2. **A salvaguarda funciona para o tipo de erro que ela consegue ver.** Erros iniciais de calibração curta são corrigidos em 0,5 a 1 s após a decisão, sem nenhuma troca espúria.
3. **Encurtar a calibração troca L_gate por L_est.** Reforçar antes ganha cobertura, mas o reforço inicial é pior. O melhor ponto testado é 1 s, que melhora pouco (+0,0016 a +0,0029 na média sobre REF em λ ≤ 2) e não torna a AuxIVA positiva.
4. **Para o artigo:** a AuxIVA causal continua sem benefício médio em D = 96 com qualquer λ testado. Ela tem uma limitação identificada e mensurável: identidade confiável só onde o ajuste espacial é bom. A máscara continua sendo o separador que entrega o resultado positivo com isolamento equivalente λ ≥ 1,5.

## Limites

- 18 cenas e 3 díades; sem ICs; hiperparâmetros escolhidos nos mesmos dados (exploratório).
- Só 64/32. A extensão para 128/64 não foi executada, por orçamento pré-registrado.
- A fração de janelas erradas é um diagnóstico com stems limpos, no avaliador; o separador nunca a vê.
- Como em `diagnostic-003/004`: "isolamento equivalente" = atenuação plana de banda larga do caminho direto (válida sob invariância de escala do MBSTOI, C2), e λ ≥ 1,5 excede a política de +10 dB.
