# diagnostic-007: vazamento × latência e os separadores reais sobre a carta: análise

- Jobs #59 (900 chamadas de MBSTOI) e #60 (medição de vazamento, sem MBSTOI). Commit d3cda78.
- Pré-registro: [../diagnostic-006/PREREGISTRATION.md](../diagnostic-006/PREREGISTRATION.md).
- **Controle C3:** as 10 linhas com L = ∞ são idênticas às da superfície do 006 (`c3_check.csv`, tolerância 1e-12).
- Tabelas: `tables/leakage_surface.csv`, `tables/leakage_budget.csv`, `tables/separator_placement.csv`.
- Figura 3: `figures/fig3_leakage_latency.*`.

## Oráculo com vazamento

B médio (cenas > 0 em 18), com ŝ_A = D(x_A + κ x_B), κ = 10^(−L/20):

| D (ms) | G | L = ∞ | 30 | 20 | 10 | 5 dB | L_min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 10 | +0,143 | +0,137 | +0,125 | +0,091 | +0,055 | ≤ 5 |
| 2,18 | 10 | +0,081 | +0,082 | +0,083 | +0,076 | +0,048 | ≤ 5 |
| 4,35 | 10 | +0,058 | +0,057 | +0,055 | +0,038 | +0,007 (12) | 10 |
| 8,71 | 10 | −0,021 (6) | −0,022 | −0,023 | −0,037 | −0,063 | nenhum |
| 17,41 | 10 | −0,120 (0) | … | … | … | −0,160 | nenhum |
| 0 | 14,5 | +0,180 | +0,172 | +0,157 | +0,111 | +0,067 | ≤ 5 |
| 2,18 | 14,5 | +0,153 | +0,153 | +0,152 | +0,120 | +0,068 | ≤ 5 |
| 4,35 | 14,5 | +0,121 | +0,119 | +0,114 | +0,080 | +0,034 | ≤ 5 |
| 8,71 | 14,5 | +0,037 (14) | +0,036 | +0,032 | +0,002 (10) | −0,039 | 20 |
| 17,41 | 14,5 | −0,103 (0) | … | … | … | −0,165 | nenhum |

**O oráculo tolera muito vazamento:** até 2,18 ms, mesmo L = 5 dB (o interferente só 5 dB abaixo do alvo na estimativa) mantém B > 0 em 18/18. A latência fecha a janela bem antes do vazamento.

## Separadores reais sobre o plano D × L

Mediana entre as cenas do vazamento equivalente da estimativa A (`measure_leakage.py`). O resíduo é Δ = B_real − B_oráculo(D, L_eq), interpolado em L.

| D | Método | L_eq mediano (IQR) | Retenção do alvo | SAR | B real, 10 / 14,5 dB | B oráculo em L_eq, 10 / 14,5 | Δ, 10 / 14,5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2,18 ms | MASK | 4,6 dB (3,2–5,1)* | −3,9 dB | 13,1 dB | −0,014 / **+0,024** | +0,048 / +0,068 | −0,062 / −0,045 |
| 2,18 ms | AuxIVA | 13,6 (9,8–15,2) | −0,05 | 8,0 | −0,010 / −0,011 | +0,079 / +0,131 | −0,089 / −0,143 |
| 4,35 ms | MASK | 7,8 (4,1–8,3) | −3,7 | 12,6 | −0,031 / +0,006 | +0,024 / +0,060 | −0,056 / −0,054 |
| 4,35 ms | AuxIVA | 19,2 (13,4–21,2) | −0,11 | 9,7 | −0,010 / −0,000 | +0,053 / +0,111 | −0,063 / −0,111 |
| 17,4 ms | MASK | 12,1 (5,0–13,4) | −3,4 | 13,0 | −0,151 / −0,165 | −0,134 / −0,128 | −0,016 / −0,037 |
| 17,4 ms | AuxIVA | 26,1 (20,7–27,8) | −0,36 | 11,0 | −0,110 / −0,120 | −0,122 / −0,106 | +0,012 / −0,014 |

\* Abaixo do menor L da grade (5 dB): o oráculo foi grampeado em L = 5 dB (declarado no código). A AuxIVA tem 1 de 18 estimativas com identidade invertida em 2,18 ms e 1 em 4,35 ms.

## Hipóteses

- **H12 (vazamento × latência): confirmada.** L_min(D) é não decrescente em D:
  - 10 dB: ≤ 5 → ≤ 5 → 10 → nenhum → nenhum.
  - 14,5 dB: ≤ 5 → ≤ 5 → ≤ 5 → 20 → nenhum.
  - Em D = 0 e 10 dB, L_min ≤ 10 (é ≤ 5). Em 8,71 e 17,4 ms com 10 dB, nenhum L dá B positivo.
- **H13 (posição e resíduo): confirmada em 2,18 e 4,35 ms; parcial em 17,4 ms.**
  - O L_eq da MASK é sempre menor que o da AuxIVA (vaza mais): 4,6 contra 13,6 dB, 7,8 contra 19,2 e 12,1 contra 26,1.
  - O resíduo é negativo para os dois, com |Δ| maior para a AuxIVA, em 2,18 e 4,35 ms.
  - Em 17,4 ms o resíduo é pequeno (≤ 0,04), e na AuxIVA a 10 dB fica positivo (+0,012): lá a latência domina tudo.

## Leitura

1. **O modelo atraso + vazamento é otimista para os dois separadores reais.** Na região útil (D ≤ 4,35 ms) falta a cada um de 0,05 a 0,14 de B além do que seu vazamento explicaria. O que o modelo não representa:
   - **na MASK, a retenção:** −3,9 dB no alvo;
   - **na AuxIVA,** a baixa razão sinal/artefato (8–10 dB contra ~13 dB da MASK), o gate dos 2 s e as trocas de identidade.
2. **A retenção da MASK é ganho perdido.** A máscara atenua o próprio alvo em ~3,9 dB, então com G = 10 dB o reforço efetivo é c ≈ 2,16 × 0,64 ≈ 1,4. Isso equivale a G ≈ 7,5 dB, a linha do vale do pente no 006. Leitura física (não testada como intervenção): é por isso que dobrar λ (14,5 dB) leva a MASK 64/32 a +0,024 (18/18).
   - Corolário de projeto: uma máscara com retenção ~0 dB, ou uma compensação de ganho pelo nível do alvo estimado, deveria ganhar parte do Δ. É um alvo direto para as redes do 008, cuja perda é SNR e penaliza a atenuação.
3. **Requisito de separador na carta:**
   - Com D ≤ 2,18 ms e G ≥ 10 dB, um separador que **não distorça** e **retenha o alvo** precisa de só ~5 dB de L_eq.
   - O gargalo real é a fidelidade da estimativa (retenção e SAR), não a supressão do interferente.

## Limites

Exploratório, nas mesmas 18 cenas de validação. Anecoico. L_eq é uma razão de coeficientes de mínimos quadrados: a distorção não linear das máscaras entra no SAR, não no L_eq.
