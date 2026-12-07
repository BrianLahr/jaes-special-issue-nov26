# Piloto de baixa latência 128/64 (07/12/2026)

Mesma grade congelada de `validation-002` (3 díades × {20°, 60°, 120°} × 2 lados = 18 cenas, só validação), mesmo contrato causal (direto sem atraso, reforço entregue após coleta + um hop de cálculo, política `drop`), mudando **apenas** `n_fft=128`, `hop=64`. Constantes temporais reescaladas e templates de HRTF por DTFT amostrada (`template_policy = dtft_sampled_from_512_point_rfft`). Inferência nova (sem `--cache`).

- Código: `3c00e54` (worktree por SHA na RTX). Manifesto `de3d7abc…7fee`.
- Jobs GpuQueue #32 (célula, 65,7 s) e #33 (grade, 754,6 s), exit 0. Metadados em `logs/jobs.json`.
- Atraso de entrega D = 192 amostras = **4,354 ms** (WOLA 64 + coleta 64 + cálculo 64); antes 768 = 17,415 ms.
- Completude: 18/18 válidos. `timeline.json` e WAVs ficaram na RTX (fora do Git; ~2 MB por timeline).

## Medido (MBSTOI oficial, referência sem deslocamento)

B = PROC − UNPROC; L_delay = ORACLE0 − ORACLE_D; L_res = ORACLE_D − PROC (fechamento verificado por caso).

| | 512/256 (D=768) | 128/64 (D=192) |
| --- | ---: | ---: |
| L_delay (média) | 0,263 | 0,085 |
| B AuxIVA | −0,110 (0/18 > 0) | −0,010 (6/18 > 0) |
| B máscara | −0,151 (0/18 > 0) | −0,031 (0/18 > 0) |
| L_res AuxIVA | −0,010 | +0,068 |
| L_res máscara | +0,030 | +0,089 |

Por ângulo (128/64): AuxIVA B = +0,022 (20°), −0,039 (60°), −0,014 (120°); os 6 casos positivos são as 6 cenas de 20°, positivas nas 3 díades. Máscara: −0,036 / −0,034 / −0,025, negativa em 18/18. Tabelas: `resumo_cenas.csv`, `resumo_diades.csv`, `comparacao_validation-002.csv`, `contrastes.csv`.

Temporização (Python/Windows, não hardware): prazo de hop 1,451 ms. p99 de bloco ≤ 1,620 ms; overruns: máscara 42/74 520 blocos (5 cenas), AuxIVA 156/74 520 (10 cenas), dos quais 42 e 89 caíram no direto por `drop`. Em 512/256 eram 0.

## Interpretação

1. Reduzir D para 1/4 reduz o custo de atraso do oráculo para ~1/3 (0,263 → 0,085), coerente com `diagnostic-002`.
2. Parte do ganho é devolvida pela separação: com FFT de 128 (resolução ~345 Hz) o processado fica ~0,07–0,09 abaixo do oráculo atrasado, o que não ocorria em 512.
3. Saldo: AuxIVA praticamente empata com o não processado (−0,010) e só é positiva a 20°; a máscara continua negativa.

## Observações de auditoria

- **Fallback de ~33,4 % da AuxIVA é por desenho**, não efeito do 128: `CALIBRATION_SECONDS = 2,0` em cenas de 6 s; primeiro reforço em 2002,7 ms (antes 2008,5 ms). A métrica pontua a cena inteira, então 1/3 do sinal é o direto. Isso é avaliado como `L_gate` em `diagnostic-003`.
- **Uma troca de identidade**: `p094-p095_-060` AuxIVA tem margem de atribuição −12,2 dB (correta nas outras 17; em 512 eram 18/18). É o pior caso (B = −0,124): reforça o falante errado. `conditional_cases = 17` em `completude.json`.
- Overruns são cronometragem de Python em Windows; não sustentam afirmações sobre hardware. Com `drop`, os blocos atrasados entram como direto e estão no escore.

## Limitações

3 díades e 18 casos, com lados ± quase espelhados (~9 condições efetivas); métrica única (MBSTOI); sem ICs ou significância; cabeça estática, anecoico, KEMAR.
