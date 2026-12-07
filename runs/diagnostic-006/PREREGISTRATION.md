# diagnostic-006 e 007: carta de projeto (latência × ganho do AAR × vazamento): pré-registro

Escrito e publicado **antes** de qualquer escore destes blocos (07/12/2026). Nenhum job foi submetido. A execução depende da confirmação do Brian.

## Por que estes testes (a história do artigo)

O artigo propõe um **framework de requisitos para realce binaural de fala por AAR em tempo real em aparelhos open-fit**: dado o esquema de ganho de atenção, quanta latência o ramo do separador pode ter e quanto vazamento o separador pode deixar para que o ganho de inteligibilidade previsto (ΔMBSTOI) seja positivo. Os diagnósticos 001 a 005 estabeleceram a física: o reforço atrasado soma-se ao direto como um filtro pente H(f) = 1 + c·e^(−i2πfD), com c = g_A − 1, e o MBSTOI é invariante a escala. Estes dois blocos medem a **superfície** que o leitor usará como carta de projeto. Os separadores reais entram como pontos sobre ela.

## Eixo de ganho

- O eixo é o **ganho máximo de atenção G** (dB), aplicado pela lei gaussiana real do pipeline comum (`aar_benchmark.attention.gaussian_attention_gain`) na geometria de cada cena: alvo alinhado com a cabeça, então g_A = 10^(G/20), e g_B segue a gaussiana com o σ congelado. Em G = 10 dB os ganhos são **bit-idênticos** aos do manifesto (testado).
- Relação com o λ de 003 a 005: λ reescalava os dois reforços, g' = 1 + λ(g − 1). Para o alvo, isso equivale a G' = 20·log10[1 + λ(10^(G/20) − 1)]: λ = 1,5 → 12,55 dB; λ = 2 → 14,53 dB. Para B, λ também escala o pequeno reforço (g_B ≈ 1,05), o que **não** é idêntico a reaplicar a gaussiana com outro G. A diferença é desprezível, porque g_B − 1 ≤ 0,05 contra g_A − 1 ≥ 1, mas fica declarada. Os pontos dos separadores reais vêm de 003/004 (λ = 1 → 10 dB; λ = 2 → 14,53 dB, plotado em 14,5 dB).
- Em open-fit não há isolamento do direto: o único botão é G. O custo de G (realimentação, saída máxima, loudness) **não aparece no MBSTOI**, que é invariante a nível. Esse custo fica para a checagem com HASPI, a combinar com o João.

## Blocos

Dados comuns: as 18 cenas de validação congeladas (`validation-lowlat-64`, manifesto `9ebb9c6b…aa4f4`); 3 díades; 20°, 60° e 120°; os dois lados. Métrica: MBSTOI oficial (pyclarity), com referência = alvo limpo com atraso 0, em todo o intervalo [0, N). B = Q − Q(UNPROC). Código: `aar_pilot/diagnose_surface.py` e `aar_pilot/measure_leakage.py`.

### diagnostic-006: superfície latência × ganho (oráculo perfeito)

- D ∈ {0, 32, 64, 96, 128, 192, 256, 384, 512, 768} amostras (0; 0,73; 1,45; 2,18; 2,90; 4,35; 5,80; 8,71; 11,61; 17,41 ms).
- G ∈ {6, 8, 10, 12,5, 14,5, 17,5, 20} dB. D = 0 é ORACLE0 em todos os ganhos.
- **"Só reforço"** (direto removido) em todos os D, para G ∈ {10; 14,5}. Ele mede a penalidade da própria métrica ao atraso puro (sem pente).
- 18 × 10 × (7 + 2) = **1620** chamadas de MBSTOI.

### diagnostic-007: vazamento × latência, e os separadores reais sobre a superfície

- **Oráculo com vazamento**, na convenção do pipeline comum (`aar_benchmark.oracles.oracle_estimates`, testado bit a bit): ŝ_A = D_D(x_A + κ x_B), ŝ_B = D_D(x_B + κ x_A), κ = 10^(−L/20).
  - L ∈ {∞, 30, 20, 10, 5} dB × D ∈ {0, 96, 192, 384, 768} × G ∈ {10; 14,5}.
  - 18 × 5 × 5 × 2 = **900** chamadas.
  - Desvio declarado em relação ao desenho do coordenador: incluí D = 768 para posicionar os separadores 512/256.
- **Medição dos separadores reais**, sem MBSTOI, com a definição escrita antes em `measure_leakage.py`:
  - Estimativas entregues de MASK e AUXIVA em 512/256 (D = 768), 128/64 (D = 192) e 64/32 (D = 96), a partir da primeira amostra reforçada.
  - Projeção por mínimos quadrados de cada orelha sobre as duas fontes alinhadas por D. Saídas: vazamento equivalente L_eq = 20·log10(|a_jj|/|a_jk|) (a mesma razão de coeficientes que κ), retenção do alvo, SIR e SAR (o que o modelo não representa: distorção, gate, blocos descartados).
  - Posição na superfície = mediana entre cenas do L_eq da estimativa A. As estimativas de B são reportadas, mas pesam g_B − 1 ≈ 0,05.

### Bloco opcional (não será executado sem aprovação explícita do Brian)

MASK 64/32 com templates de direção errada (±5°, ±10°, sinal pré-definido: o template de A desviado no sentido de B), nas 18 cenas, com λ ∈ {1; 1,5; 2; 3}. Custo estimado: 4 inferências novas (célula + grade, ~9 min cada) mais a grade λ (~4,5 min cada), ≈ 55 min. Fica fora desta submissão.

## Controles

- **C1:** em G = 10 dB e L = ∞, a recomposição reproduz bit a bit (tolerância 1e-12) os escores congelados: ORACLE0 e ORACLE_D em D = 96 (004), ORACLE_D em D = 192 e 768 (003), e "só reforço" em D = 96, 192 e 768. Se falhar, o job aborta.
- **C3:** as linhas L = ∞ do 007 devem ser idênticas às linhas de mesmo (D, G) do 006.
- Ganhos em G = 10 dB idênticos aos do manifesto (verificado antes de pontuar).

## Figuras e regras de leitura (fixadas agora)

- **Figura 1, a carta de projeto (central):** mapa de calor do B médio no plano D (ms, eixo x) × G (dB, eixo y).
  - Contorno contínuo: B médio = 0. Contorno tracejado: as 3 médias por díade > 0. Escada: o orçamento de latência.
  - Eixo secundário: razão reforço/direto do alvo c = 10^(G/20) − 1.
  - Os separadores reais aparecem como marcadores em (D nativo, 10 dB) e (D nativo, 14,5 dB), coloridos pelo seu B.
  - A interpolação entre pontos da grade serve só para desenhar o contorno e é marcada como guia visual.
- **Figura 2:** B em função de D para cada G, mais as curvas "só reforço" (10 e 14,5 dB). Separa o pente (direto + reforço) da penalidade da métrica ao atraso puro.
- **Figura 3:** para G = 10 e 14,5 dB, mapa de calor do B no plano D × L, com o contorno B = 0. Os separadores reais aparecem em (D, mediana de L_eq), com o intervalo interquartil, coloridos pelo B real.
- **Orçamento de latência D_max(G):** o maior D da grade tal que, para todo D' ≤ D, o B médio das 18 cenas seja > 0 **e** as 3 médias por díade sejam > 0. Reportado como o intervalo [D_max, próximo D da grade). Versão estrita: 18/18 cenas > 0.
- **Orçamento de vazamento L_min(D, G):** o menor L testado tal que todo L' ≥ L (∞ > 30 > 20 > 10 > 5) satisfaça o mesmo critério.
- **Resíduo dos separadores reais:** Δ = B_real − B_oráculo(D, L_eq), com B_oráculo interpolado linearmente em L (dB) entre os pontos vizinhos da grade, no mesmo D e G. Δ mede o que o modelo atraso + vazamento não explica (pergunta 4 do plano comum).
- **Tabela de requisitos:** D_max por G; L_min por (D, G); posição e resíduo de cada separador.

## Hipóteses (com a evidência prévia que as motiva)

- **H8. Orçamento em 10 dB.** D_max(10 dB) ∈ {192, 256} amostras (4,35 a 5,80 ms). Motivo: oráculo +0,058 (18/18) em D = 192; cruzamento em ≈ 5,5 a 6 ms no diagnostic-001.
- **H9. O ganho amplia o orçamento.** D_max(G) é não decrescente em G ∈ [8, 20] dB, com D_max ≥ 256 em G ≥ 14,5 dB, mas D_max(20 dB) < 768. Motivo: o pente raso com c grande; em 003, λ = 4 continuou negativo em 17,4 ms.
- **H10. Vale do pente raso.** Em G = 6 dB (c ≈ 1,0), B < 0 para todo D ≥ 96, enquanto em D = 0 todos os G são positivos. Motivo: diagnostic-002, λ = 0,5.
- **H11. Penalidade da métrica.** O "só reforço" decresce com D, é positivo para D ≤ 192 nos dois ganhos e cruza zero entre 384 e 768. Leitura: onde o "só reforço" é positivo e o direto + reforço é negativo, a perda é atribuída ao pente; onde os dois são negativos, a penalidade da métrica é coexplicação.
- **H12. Vazamento × latência.** Em cada G, L_min(D) é não decrescente em D: mais atraso exige separação melhor. Em D = 0 e 10 dB, L_min ≤ 10 dB. Em D = 384 ou 768 e 10 dB, nenhum L é positivo.
- **H13. Posição e resíduo dos separadores.** A mediana do L_eq da MASK é menor que a da AUXIVA (vazamento pior). O resíduo Δ é negativo para os dois (o modelo controlado é otimista), com |Δ| maior para a AUXIVA (gate, identidade e distorção ficam fora do modelo).

## Custo estimado (medido, sem usar a fila)

A vazão medida do MBSTOI na RTX, com 12 processos, foi de 0,485 a 0,565 s por chamada (jobs #41 e #54 a #57). A composição custa 0,03 s por item (medido localmente) e a medição de vazamento 0,05 s por par (medido localmente). O MBSTOI não está instalado nesta máquina, então a medição local cobriu só as partes novas.

| Bloco | Chamadas | Estimativa de fila |
| --- | ---: | ---: |
| 006, superfície | 1620 | 14 a 16 min |
| 007, oráculo com vazamento | 900 | 8 a 9 min |
| 007, medição dos separadores | 108 pares, sem MBSTOI | ~1 min |
| **Total** | | **~25 min** |
| Opcional: template errado | 4 inferências + λ | ~55 min (não incluído) |

Os runners medem uma chamada antes de começar e abortam se a projeção passar de `--max-seconds`.

## Limites declarados

- **Exploratório:** são as mesmas 18 cenas de validação já vistas. Este é um mapeamento, não uma confirmação, que deve ser feita em díades novas no pipeline comum.
- MBSTOI apenas, com referência no atraso 0; não é teste de escuta.
- Anecoico (MMHR-HRIR/KEMAR). O direto em open-fit não é plano (a ventilação passa os graves); a superfície assume um direto de banda larga.
- G acima de 10 dB excede a política atual do pipeline comum. Aqui é condição de projeto, a ser limitada por HASPI e por um teto físico (realimentação e saída máxima).

## Fora do escopo

Separadores (nenhuma inferência nova, exceto no bloco opcional), cenas, métrica, referência, σ.
