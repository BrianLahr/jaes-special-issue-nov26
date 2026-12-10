# diagnostic-012: re-escore dos separadores pela lei de ganho em G, sem λ

Pré-registro, 09/12/2026. Script: `aar_pilot/diagnose_gain_real.py`. Plano: `plan.json`.

## Objetivo

Decisão de 09/12: o artigo usa G = 20 dB como nominal, e λ não aparece no texto. Até o diagnostic-011, os escores escalavam o reforço inteiro por λ: y = x + λ Σ(g_j − 1)ŝ_j, com g_j da lei de 10 dB. Com isso, o termo do mascarador crescia junto com o do alvo. Aqui a lei de atenção é aplicada diretamente no ganho máximo G:

- g_j = 10^(G·a_j/20), com a_j = exp(−α_j²/(2σ²));
- cabeça no alvo (α_A = 0), α_B = ±Δ, σ = `sigma_deg` congelado de cada cena (ótimo analítico, ≈ 0,4Δ);
- y = x + Σ_j (g_j − 1)·ŝ_j[n − D].

Os ganhos saem do `gaussian_attention_gain` do parent fixado (0cdbfaf), a mesma função que gerou os ganhos congelados. Em G = 20 dB, g_B fica em 0,88 dB para Δ = 20°, contra ~1,6 dB no λ = 4 do 011.

Nada é separado ou inferido de novo. Os streams salvos são só recompostos. O split de teste não é aberto.

## Grade

- **G ∈ {6; 10; 14,5; 20} dB**, mais "só reforço" (sem o caminho direto) em G = 20 dB.
- **Separadores:** os 27 lotes congelados do 011 (lote 0 = 3 díades originais; lotes 1–8 = 24 díades do pool; 162 cenas), cada um em D96, D192 e D768.
  - Condições: UNPROC, ORACLE0, ORACLE_D, ORACLE_D_GATED (gate da timeline do AUXIVA), MASK e AUXIVA.
  - O ORACLE0 não depende de D, então é escorado uma única vez por cena, na corrida de D96, sem duplicatas.
  - "Só reforço" para ORACLE_D, MASK e AUXIVA, como o λ = ∞ do 011.
- **Redes (008/010):** NET-RAW (raw008), SMALL-RAW, SMALL-REF, SMALL-RAW-JIT4, SMALL-REF-JIT4 e SMALL-REFMULTI-JIT4, nas 18 cenas re-renderizadas com o alvo deslocado δ = 0°, 4° e 10°.
  - NET usa ŝ_B = 0, como no original. ORACLE_D_A e ORACLE0_A são calculados uma vez por render.
  - "Só reforço" para NET e ORACLE_D_A.

## Controles (o job aborta se falharem)

- **(i) λ = 1 é a lei em 10 dB.** A lei em G = 10 dB precisa reconstruir os ganhos congelados bit a bit; isso já foi conferido localmente nos 432 casos dos manifestos do 011. Todo escore em G = 10 dB precisa reproduzir o escore congelado de λ = 1 com |ΔQ| ≤ 1e−12.
  - Separadores: `scores.json` do 003/004/011 e, para o ORACLE0 do lote 0 em D768, o record.
  - Redes: `scores.json` do 010, condição NET e oráculos com λ = 1.
- **(ii) UNPROC idêntico.** O UNPROC re-escorado precisa bater com o UNPROC congelado com |ΔQ| ≤ 1e−12: o record nos separadores, o `unproc` do 010 nas redes.
- **Teste local da composição.** `tests/test_diagnose_gain_real.py` confere que a composição em G = 10 dB é idêntica bit a bit a `diagnose_lambda_real.compose(·, 1)`, a `evaluation.reinforce` e a `evaluate_tasnet.compose(·, 1)`, inclusive com gate e no "só reforço".

## Saída

Em `D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-012\gain`:

- `scores.csv`: uma linha por chamada, com B = Q − UNPROC;
- `controls.json`, `manifest.json` e `timing.json`.

Na análise, as tabelas por G trazem a média, o IC 95% por bootstrap de díade (10 000 reamostras, semente 20261208, como no 011) e n_pos para MASK, AUXIVA, ORACLE_D e as redes. Só os CSVs entram no repositório, sem WAV.

## Custo

- **Separadores:** 9 corridas de D96 × 18 × 24 + 18 corridas de D192/D768 × 18 × 20 = 10 368.
- **Redes:** 3 renders × 18 cenas × 40 chamadas = 2 160.
- **Total:** 12 528 chamadas de MBSTOI (`--mbstoi fast`, ~2,3 s cada), o que dá ~30 min com 16 workers numa máquina livre.
- **Contenção:** o `aar_benchmark` fora da fila, com 21 workers, pode dobrar esse tempo.
- **Sem smoke:** por decisão do Brian (09/12), o job completo é submetido direto. Os controles (i) e (ii) rodam dentro dele e são gratuitos, porque G = 10 dB faz parte da grade.
- **Teto:** `--max-seconds 7200`, verificado por uma sonda antes do pool.
