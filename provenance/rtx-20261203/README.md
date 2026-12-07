# Snapshot de proveniência — 03/12/2026

`jaes_causal_separators.py`, `jaes_separator_preflight.py`, `jaes_render_validation.py` e `jaes_scene_quality.py` foram recuperados com SCP de `scripts/` do checkout colaborativo na RTX, sem alterar o checkout. Os dois primeiros são idênticos aos SHA-256 `implementation_sha256` de `result.json` (preflight `p090-p091/g105_075`); o renderizador é idêntico ao `code_sha256.renderer` de `plan.json` (`yaw-sigma-causal-v1`). `jaes_oracle_pilot.py`, `jaes_kemar_60deg_sweep.py` e `jaes_geometry_audit.py` são dependências recuperadas de `c32b8cf2199bda0328f49f37823e3a44e3bbca9b` do repositório colaborativo.

Os arquivos permanecem byte a byte para preservar hashes. O piloto usa os motores diretamente por `aar_pilot/separator.py`, reutiliza o renderizador e não executa a antiga avaliação com direto atrasado. A AuxIVA nos motores atualiza continuamente; a do notebook JAES v2 do mestrado ajustava em prefixo e congelava os filtros.
