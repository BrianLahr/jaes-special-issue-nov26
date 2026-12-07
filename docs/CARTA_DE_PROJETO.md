# Carta de projeto: requisitos de AAR binaural em tempo real para aparelhos open-fit

Versão de 07/12/2026, construída a partir dos diagnostics 006, 007 e 009 (oráculo + separadores reais, MBSTOI, 18 cenas de validação, anecoico, KEMAR). É exploratória e precisa ser confirmada em díades novas e com HASPI. Os campos pendentes indicam o diagnóstico que vai preenchê-los.

## 1. Latência do ramo de reforço (D, entrada → saída do reforço)

| Ganho máximo de atenção G | D_max (critério: média > 0 e 3 díades > 0) | D_max estrito (18/18) |
| --- | --- | --- |
| 6 dB (c = 1,0) | 0 ms: o pente com c ≈ 1 destrói o benefício já em 0,73 ms | 0 |
| 8 dB | 2,18 ms | 2,18 ms |
| **10 dB** | **5,80 ms** | **4,35 ms** |
| 12,5 dB | 5,80 ms | 5,80 ms |
| **14,5 dB** | **8,71 ms** | **5,80 ms** |
| 17,5 dB | 8,71 ms | 5,80 ms |
| 20 dB | 8,71 ms | 8,71 ms |

- O orçamento satura em ≈8,7 ms. Acima de 11,6 ms, nenhum G testado dá benefício.
- O "só reforço" (sem direto) fica positivo até 8,7 ms. Essa é a penalidade da própria métrica ao atraso puro.
- **Causa física:** o pente H(f) = 1 + c·e^(−i2πfD). A profundidade cai com c, e o espaçamento dos notches cai com 1/D.

## 2. Esquema de ganho de atenção

- Lei gaussiana do pipeline comum, alvo alinhado com a cabeça.
- **G mínimo útil ≈ 8–10 dB:** abaixo disso o pente é profundo (c ≤ 1,5).
- G ≥ 12,5 dB deixa o pente raso (ripple ≤ 5,6 dB) e amplia o orçamento de latência.
- **Teto físico de G (realimentação, saída máxima, loudness):** pendente, HASPI com o João. O MBSTOI é invariante a nível e não vê esse custo.

## 3. Separador (no D do sistema)

| Requisito | Valor (oráculo, 007) | Separadores reais |
| --- | --- | --- |
| Vazamento equivalente L_eq | ≥ 5 dB basta até 2,18 ms (10 e 14,5 dB); ≥ 10 dB em 4,35 ms com 10 dB; ≥ 20 dB em 8,71 ms com 14,5 dB | MASK 64/32: 4,6 dB. AuxIVA 64/32: 13,6 dB |
| Retenção do alvo | 0 dB no oráculo | MASK: −3,9 dB (reduz o c efetivo para ≈1,4 em 10 dB). AuxIVA: ≈0 dB |
| Fidelidade (SAR) | ∞ no oráculo | MASK ≈13 dB; AuxIVA 8–10 dB |
| Identidade / disponibilidade | contínua | AuxIVA: gate de 2 s e trocas de permutação |
| **Resultado** | oráculo em 2,18 ms: +0,081 (10 dB), +0,153 (14,5 dB) | **MASK 64/32 em 14,5 dB: +0,024 (18/18)**, único real positivo. AuxIVA ≈ −0,01 |

**Leitura:** dentro do orçamento de latência, o gargalo é a **fidelidade** da estimativa (retenção e SAR), não a supressão do interferente. Pendente: as redes causais (008), com a mesma latência de 2,18 ms da MASK 64/32.

## 4. Rastreamento da cabeça (erro de direção do template)

Diagnostic-009: MASK 64/32 com o template de A deslocado δ na direção de B, estático.

| G | B em δ = 0 / 4° / 10° | δ_max (média e 3 díades > 0) | δ_max estrito |
| --- | --- | --- | --- |
| 10 dB | −0,014 / −0,015 / −0,020 | não definido (falha já em 0) | — |
| 12,6 dB | +0,014 / +0,012 / +0,007 | ≥ 10° | 4° |
| 14,5 dB | +0,024 / +0,021 / +0,016 | ≥ 10° | 4° |
| 17,5 dB | +0,031 / +0,028 / +0,022 | ≥ 10° | ≥ 10° |

- O custo cresce com δ e concentra-se na separação de 20°: −0,019 em 10° e 14,5 dB, contra −0,003 em 60° e 120°.
- Na MASK, **10° de erro custa menos que uma janela a mais de latência** (−0,008 contra −0,018 de 2,18 para 4,35 ms em 14,5 dB). O rastreamento é um requisito mais folgado que a latência.
- **Tradução (ilustração):** com latência de controle τ, δ = ω·τ. Com τ = 20 ms e δ ≤ 10°, ω ≤ 500°/s. A aceleração máxima depende do preditor de rastreamento e fica para um teste com trajetória.
