# Piloto de baixa latência 64/32 (07/12/2026)

Pré-registro: `runs/diagnostic-004/PREREGISTRATION.md` (commit `30404be`, publicado antes dos escores). Mesma grade de 18 cenas de validação e mesmo contrato causal de `validation-002` e `validation-lowlat-128`, com `n_fft=64` e `hop=32`. D = 96 amostras = **2,177 ms**; prazo de hop 0,726 ms; política `drop`; inferência nova.

- Código `5cd4de9` (worktree por SHA na RTX). Manifesto `9ebb9c6b…aa4f4`. `template_policy = dtft_sampled_from_512_point_rfft`.
- Jobs GpuQueue #38 (célula, 56 s), #40 (grade, 465 s), ambos exit 0. O #39 falhou na hora (exit 2) porque o script de submissão truncou os argumentos (`--manifest-sha256` sem valor); não gerou saída.
- 18/18 válidos. `timeline.json` e WAVs ficaram na RTX.

## Medido (MBSTOI oficial, λ=1, média de 18 cenas)

| | 512/256 (D=768) | 128/64 (D=192) | 64/32 (D=96) |
| --- | ---: | ---: | ---: |
| L_delay | 0,263 | 0,085 | 0,062 |
| B AuxIVA (cenas > 0) | −0,110 (0) | −0,010 (6) | −0,010 (6) |
| B máscara (cenas > 0) | −0,151 (0) | −0,031 (0) | −0,014 (2) |
| L_res AuxIVA | −0,010 | +0,068 | +0,091 |
| L_res máscara | +0,030 | +0,089 | +0,095 |

- Por ângulo (64/32): AuxIVA +0,035 / −0,032 / −0,033 (20° / 60° / 120°); máscara −0,020 / −0,013 / −0,009.
- Temporização: overruns da máscara 2 e da AuxIVA 54 blocos; só 2 e 15 blocos *ativos* caíram no direto (≤ 0,02 % dos ativos), abaixo do limiar de 5 % que exigiria a variante `keep`. O p99 de bloco é ≤ 0,361 ms. **P3 (mais overruns que no 128/64) foi refutada**: houve menos overruns, porque o custo por bloco cai com a FFT menor.

## Identidade da AuxIVA

- A mesma cena da troca de identidade no 128/64 (`p094-p095_-060`) volta a errar no 64/32: margem pós-hoc −0,0 dB, B = −0,091.
- Uma segunda cena da mesma díade (`p094-p095_-120`, B = −0,089) passa no critério global (+2,8 dB), mas nas janelas de 1 s as margens são −14, −8, −3 e +26 dB.
- Nas duas cenas a decisão de 2 s foi confiante (margem do template de 10 a 20 dB). A saída fica no falante errado durante ~3 s e se corrige sozinha no fim (1 troca de sinal).
- Isso **não** é uma decisão inicial ambígua; é **deriva de permutação** do AuxIVA online depois de uma atribuição confiante. Uma regra de rótulo fixo aos 2 s não tem como corrigi-la.

## Limitações

As mesmas de `validation-lowlat-128`: 3 díades e ~9 condições efetivas, MBSTOI único, cabeça estática, anecoico, cronometragem em Python/Windows.
