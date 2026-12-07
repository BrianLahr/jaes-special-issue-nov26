# diagnostic-005

AuxIVA com salvaguarda causal de identidade e calibração parametrizável, 64/32 (D = 96).

- `PREREGISTRATION.md`: publicado antes dos escores (`dbcb2c2`).
- `ANALYSIS.md`: medido, veredito das hipóteses H5 a H7 e interpretação.
- `S2/`, `S1/`, `S05/`, `C05/` → `D96/`: saídas de `aar_pilot/diagnose_lambda_real.py` (scores, gate, reuse_checks, manifest, timing). REF reaproveita `runs/diagnostic-004/D96`.
- Runs de inferência: `runs/validation-lowlat-64-{S2,S1,S05,C05}/` (records, manifest; timelines e WAVs ficam na RTX).
- `tables/`, `figures/`, `endpoints.csv` (AuxIVA por configuração e λ, D = 96, mesmo formato de `diagnostic-004/endpoints.csv`): `python -m aar_pilot.report_safeguard`.
- `logs/`: jobs GpuQueue #46 a #57.
