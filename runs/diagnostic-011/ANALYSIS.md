# diagnostic-011: resultados com IC 95% (27 díades)

Fila na RTX em 08/12/2026: 72 jobs (#83–#154), todos com exit 0, código 86c4006. Ver [PREREGISTRATION.md](PREREGISTRATION.md).

## Amostra e método

- **Díades:** 27, cada uma com 6 cenas (162 cenas).
  - 3 díades originais (lote 0).
  - 3 díades de validação v2 (lote 1).
  - 21 díades extra de locutores do split de treino (lotes 2–8).
  - O split de teste (p102–p107) não foi aberto.
- **Bootstrap por conglomerado de díade:** 10 000 reamostras, semente 20261208, IC percentil de 95%. `n_pos` é o número de díades com média positiva.
- **Reprodução:** `python aar_pilot/report_pooled.py --batches runs/diagnostic-011/rtx --output runs/diagnostic-011`.
- **Arquivos:**
  - Escores, gates e manifestos da RTX: `rtx/`.
  - Logs dos jobs: `logs/`.
  - Tabelas: `tables/`.
  - Figuras: `figures/`.
- **Comparação com o piloto:** "piloto" é a estimativa das 3 díades originais sozinhas, com o mesmo script sem `--batches`.

D em amostras a 44,1 kHz: 96 = 2,18 ms, 192 = 4,35 ms, 768 = 17,4 ms. B = MBSTOI(AAR) − MBSTOI(sem processamento).

## Ganho efetivo G em vez de λ

Os pilotos variavam λ em y = x + λ Σᵢ (gᵢ − 1) ŝᵢ. Em todas as cenas o ganho de atenção é o mesmo: g_A = 10 dB no alvo (0°) e g_B ≈ 0,44 dB no mascarador. Por isso λ e g_A são um botão só, e tudo aqui é reportado pelo **ganho efetivo do alvo G = 1 + λ(g_A − 1)**:

| λ | 0,5 | 1 | 1,5 | 2 | 3 | 4 | ∞ |
|---|---|---|---|---|---|---|---|
| G (dB) | 6,4 | 10,0 | 12,6 | 14,5 | 17,5 | 19,7 | ∞ |

- **G = ∞:** o caminho direto sai e fica só o reforço. É o limite de ganho alto, porque o MBSTOI praticamente não depende do nível global.
- **Mascarador:** o termo do mascarador escala junto, de 0,2 dB (G = 6,4 dB) a 1,6 dB (G = 19,7 dB).
- **Checagem:** o ORACLE_D em D96 bate com a superfície do 006 nos mesmos ganhos (G = 10 dB: +0,066 nos dois; 14,5 dB: +0,133 e +0,132).
- **Nada foi reprocessado.** Os escores são os mesmos; só o eixo mudou (tabelas `gain_*.csv`, figuras `fig1_B_latency_gain_ci` e `fig4_B_vs_gain_ci`).

## 1. Custo da latência no oráculo (confirmado)

Contraste ORACLE0 − ORACLE_D:

| D | G = 10 dB | G = 14,5 dB | n_pos |
|---|---|---|---|
| 96 | +0,060 [0,057; 0,063] | +0,026 [0,025; 0,028] | 27/27 |
| 192 | +0,083 [0,080; 0,087] | +0,059 [0,055; 0,064] | 27/27 |
| 768 | +0,274 [0,261; 0,288] | +0,303 [0,285; 0,321] | 27/27 |

As estimativas do piloto foram +0,062, +0,085 e +0,264, praticamente iguais. Para o oráculo atrasado com G = 10 dB, B fica em:

- D96: +0,066 [0,057; 0,075];
- D192: +0,043 [0,033; 0,053];
- D768: −0,148 [−0,166; −0,129], com 0 de 27 díades positivas.

B cresce com G em D96 e D192: com G = 14,5 dB em D96, B = +0,133 [0,119; 0,146]. Em D768 nenhum ganho salva (fig. 4).

## 2. Separadores contra o oráculo atrasado (confirmado)

| Contraste | D96 | D192 | D768 |
|---|---|---|---|
| MASK − ORACLE_D (G=10 dB) | −0,091 [−0,101; −0,083] | −0,076 [−0,083; −0,069] | −0,018 [−0,025; −0,012] |
| AUXIVA − ORACLE_D (G=10 dB) | −0,071 [−0,080; −0,063] | −0,053 [−0,060; −0,045] | **+0,033 [0,024; 0,041]**, 25/27 |
| MASK − AUXIVA (G=10 dB) | −0,020 [−0,025; −0,014] | −0,023 [−0,029; −0,017] | −0,051 [−0,058; −0,044] |

- **AUXIVA − ORACLE_D em D768** cruzava o zero no piloto (+0,010) e agora fica positivo.
  - Isso não é benefício da AuxIVA: nessa latência todos têm B < 0, e ela só perde menos (−0,115 contra −0,148).
- **MASK − AUXIVA em D96 com G = 10 dB** cruzava o zero no piloto e agora é negativo.
- **Com G = 14,5 dB em D96 a ordem se inverte:** MASK − AUXIVA = +0,013 [0,005; 0,021], como no piloto.

## 3. Benefício absoluto dos separadores

B médio, com IC 95% e n_pos de 27:

| | G = 10 dB | G = 14,5 dB | G = 19,7 dB | G = ∞ |
|---|---|---|---|---|
| MASK D96 | −0,025 [−0,031; −0,019] 0 | **+0,012 [0,007; 0,017] 22** | **+0,023 [0,017; 0,029] 25** | **+0,028 [0,022; 0,034] 25** |
| MASK D192 | −0,033 [−0,040; −0,025] 1 | −0,004 [−0,012; 0,004] 12 | +0,008 [−0,001; 0,016] 18 | **+0,011 [0,002; 0,020] 19** |
| MASK D768 | −0,166 | −0,193 | −0,200 | −0,202 (todos 0/27) |
| AUXIVA D96 | −0,005 [−0,010; 0,000] 9 | −0,001 [−0,008; 0,006] 14 | −0,006 [−0,016; 0,003] 11 | −0,238 (0/27) |
| AUXIVA D192 | −0,009 [−0,015; −0,004] 7 | +0,004 [−0,004; 0,012] 16 | +0,006 [−0,005; 0,016] 17 | −0,222 (0/27) |
| AUXIVA D768 | −0,115 | −0,126 | −0,129 | −0,357 (todos 0/27) |

- **MASK com D ≤ 2,18 ms e G ≥ 14,5 dB:** é o único separador real com benefício positivo e IC fora do zero. Ele é pequeno, cerca de +0,01 a +0,03 de MBSTOI, e o efeito é pouco mais que a metade da estimativa piloto (+0,024 em G = 14,5 dB e +0,036 em G = ∞).
  - Em D192 só G = ∞ sai do zero.
- **AuxIVA:** não tem benefício significativo em nenhum ponto da média. Por separação, com G = 10 dB, aparece um efeito positivo a 20° (D96: +0,026 [0,020; 0,033], 26/27; D192: +0,014 [0,008; 0,020]), e negativo a 60° e 120°.
- **Subir G acima de 10 dB ajuda o MASK** em D96 e D192 (14,5 − 10 dB: +0,037 e +0,029, 27/27) e atrapalha em D768. Na AuxIVA, subir G dá ~0, e G = ∞ é catastrófico (provavelmente porque, sem o caminho direto, sobram só a estimativa e os artefatos dela).

## 4. Design chart do oráculo (fig. 2, superfície B(D, G))

B médio por ganho máximo G e latência D. Os limites de IC estão em `tables/surface_summary.csv`.

| D (ms) | 6 dB | 10 dB | 14,5 dB | 20 dB |
|---|---|---|---|---|
| 0 | +0,087 | +0,127 | +0,160 | +0,190 |
| 2,18 | −0,051 | +0,066 | +0,132 | +0,173 |
| 4,35 | −0,031 | +0,043 | +0,099 | +0,136 |
| 5,8 | −0,045 | +0,017 | +0,071 | +0,105 |
| 8,7 | −0,083 | −0,039 | +0,008 | +0,038 |
| 11,6 | −0,087 | −0,077 | −0,048 | −0,026 |
| 17,4 | −0,110 | −0,148 | −0,145 | −0,134 |

Limite inferior do IC acima de 0:

- **6 dB:** só em D = 0.
- **10 dB:** até 5,8 ms, com zero estimado em ~6,7 ms.
- **14,5 dB:** até 5,8 ms. Em 8,7 ms a média é +0,008, mas o IC inclui o zero.
- **20 dB:** até 8,7 ms (IC inferior +0,016), com zero em ~10,4 ms.

As faixas têm largura típica de ±0,01 a ±0,02.

## 5. Vazamento (fig. 3)

**Oráculo com vazamento controlado (007), G = 14,5 dB:**

- **D96:** B sobe de +0,057 (L = 5 dB) para +0,131 (L ≥ 20 dB). O platô começa em ~20 dB.
- **D192:** de +0,024 a +0,099.
- **D384 (8,7 ms):** só cruza o zero com L ≥ 20 dB, e o IC inclui o zero.

**Vazamento equivalente dos separadores** (L_eq, mediana por díade):

| | D96 | D192 | D768 |
|---|---|---|---|
| MASK | 6,8 dB [6,4; 7,4] | 10,3 dB [9,7; 11,0] | 14,6 dB [13,9; 15,3] |
| AUXIVA | 14,0 dB [13,2; 14,8] | 19,3 dB [18,1; 20,5] | 30,3 dB [28,6; 32,0] |

Em todas as díades o L_eq sobe com D, e a AuxIVA fica acima do MASK. As estimativas são ~2 dB maiores que as do piloto (5,0 e 12,3 dB em D96).

## Veredito contra o pré-registro

| Conclusão dos pilotos | Status |
|---|---|
| A latência custa benefício (ORACLE0 > ORACLE_D) | confirmado, 27/27 em todas as latências |
| O oráculo atrasado ainda ajuda em D ≤ 4,35 ms, e não em 17,4 ms | confirmado |
| Os separadores perdem para o oráculo atrasado em D ≤ 4,35 ms | confirmado |
| A AuxIVA vaza menos que o MASK, mas não converte isso em benefício | confirmado |
| Benefício positivo do MASK em D96 com G ≥ 14,5 dB | confirmado, com efeito ~metade do piloto |
| MASK − AUXIVA em D96, G = 10 dB, sem diferença | **não confirmado**: o MASK é pior (−0,020) |
| AUXIVA ≈ ORACLE_D em D768 | **revisado**: a AuxIVA fica acima (+0,033), mas ambos com B < 0 |
| Fronteira do design chart (~6 ms com 10 dB, ~10 ms com 20 dB) | confirmada, com IC estreito |

## Limites

- Cena anecoica, KEMAR, alvo a 0° e só MBSTOI.
- Os lotes 2–8 usam locutores do split de treino: valem para MASK, AuxIVA e oráculos, mas não para avaliar as redes do 008/010.
- Os lotes 9–15 não foram rodados. Os IC já estão na faixa de ±0,005 a ±0,02, e uma segunda leva mudaria pouco.
