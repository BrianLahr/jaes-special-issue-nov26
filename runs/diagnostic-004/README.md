# diagnostic-004: 64/32 (D=96) e mapa B(D, λ)

Pré-registro em [`PREREGISTRATION.md`](PREREGISTRATION.md), publicado antes dos escores. Análise em [`ANALYSIS.md`](ANALYSIS.md).

## Achado em uma frase

Com um separador real (máscara STFT), o λ mínimo para benefício positivo em 18/18 cenas cai com a latência: ≈1,5 (+3,5 dB de isolamento do direto) em 2,18 ms, ≈3 (+9,5 dB) em 4,35 ms, e nenhum em 17,4 ms. A AuxIVA não se beneficia de λ em nenhuma latência; ela é limitada pelo gate de calibração e pela deriva de permutação.

## Para comparação independente

`endpoints.csv` tem um registro por cena × D × λ × condição (`scene_id, dyad, angle, side, D, lambda, condition, Q, UNPROC, B`). D=0 é o ORACLE0 e `lambda=inf` é "só reforço". Sem interpretação.

## Reprodução

```powershell
# RTX: validation-lowlat-64 (código 5cd4de9)
python aar_pilot/run.py --stage cell --n-fft 64 --timeout 400 ... --output <validation-lowlat-64>
python aar_pilot/run.py --stage grid --n-fft 64 --dyads 3 --manifest-sha256 9ebb9c6bcbf0c8e1829755e1a44cc39e6c955c4b83c658867890a5ab158aa4f4 --timeout 1500 ...
python aar_pilot/diagnose_lambda_real.py --run <validation-lowlat-64> --parent <tiresias> --output <diagnostic-004> `
  --delay 96 --manifest-sha256 9ebb9c6bcbf0c8e1829755e1a44cc39e6c955c4b83c658867890a5ab158aa4f4 --with-oracle0 --with-level --workers 12 --max-seconds 1500
# Local
python aar_pilot/report_lambda_real.py --diag runs/diagnostic-004 --delays 96
python aar_pilot/report_lambda_latency.py
```
