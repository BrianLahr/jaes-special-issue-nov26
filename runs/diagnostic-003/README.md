# diagnostic-003: λ × separadores reais

Extensão **somente leitura** de `runs/validation-lowlat-128/` (D=192) e `runs/validation-002/` (D=768). Recompõe os fluxos congelados dos separadores como `x + λ·Σ(g_i−1)ŝ_i`, sem nova inferência, sem mudar a métrica e sem abrir o teste. O pré-registro, os resultados e a interpretação estão em [`ANALYSIS.md`](ANALYSIS.md).

## Achado em uma frase

Aumentar λ amplia a faixa útil **só perto da fronteira de atraso**. Em D=4,35 ms, a máscara STFT passa de B=−0,031 (0/18 cenas positivas) em λ=1 a +0,016 (18/18) em λ=3, e a AuxIVA fica num platô ≈0. Em D=17,4 ms nenhum λ resgata, e os separadores reais pioram com λ. Como o MBSTOI é invariante a nível (controle C2), λ equivale a atenuar o caminho direto (isolamento do dispositivo), não a "mais ganho".

## Conteúdo

- `D192/`, `D768/`: `manifest.json`, `scores.json` (todas as chamadas, com níveis), `reuse_checks.json` (C1: 72/72 bit a bit), `gate.json`, `timing.json`.
- `tables/`: `summary_by_lambda.csv`, `decomposition.csv`, `contrasts_by_case.csv`, `reinforcement_only.csv`, `level_control.csv`, `scores_long.csv`, `closure.json`.
- `figures/`: `fig1_B_vs_lambda`, `fig2_decomposition_auxiva`, `fig3_B_by_angle_d192` (PNG/PDF).
- `logs/`: jobs #34, #37 (válidos) e #35/#36 (falha de caminho na submissão, sem saída), mais `jobs.json`.

## Reprodução

```powershell
# RTX (código 0f046aa)
python aar_pilot/diagnose_lambda_real.py --run <validation-lowlat-128> --parent <tiresias> `
  --output <diagnostic-003> --delay 192 --with-oracle0 --with-level --workers 12 --max-seconds 1500
python aar_pilot/diagnose_lambda_real.py --run <validation-002> --parent <tiresias> `
  --output <diagnostic-003> --delay 768 --diag001 <diagnostic-001> --workers 12 --max-seconds 1200

# Local
python aar_pilot/report_lambda_real.py
```
