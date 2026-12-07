# diagnostic-001 — extensão diagnóstica do piloto causal

Diretório **somente leitura** derivado de `runs/validation-002/`. Não altera o piloto, a métrica, o controlador nem o contrato; não abre o conjunto de teste e não reexecuta separadores. A leitura completa e as respostas às perguntas de decisão estão em [`ANALYSIS.md`](ANALYSIS.md).

## Conteúdo

- `manifest.json`, `parity.json`, `timing.json` — escopo, paridade exata da métrica e custo medido.
- `controls/<case>.json` — controles de integridade e ganhos efetivos (6 cenas de 60°).
- `gated/<case>__<method>.json` — decomposição `L_gate`/`L_est`/`L_residual` (18 cenas × 2 métodos).
- `sweep/<case>.json` — varredura de atraso do oráculo (6 cenas balanceadas de 60°).
- `tables/` — agregados CSV/JSON, incluindo `summary.json`, `sweep_summary.csv` e a análise complementar local (`complementary.csv`, `target_echo_sweep.csv`, `spectral_ltas.csv`).
- `figures/fig1_oracle_delay.*`, `fig2_gated.*`, `fig3_spectral.*` — PNG e PDF reproduzíveis.

## Achado em uma frase

O `B` negativo sobrevive aos controles de integridade da métrica: é a interferência de caminho relativo da cópia atrasada da fonte-alvo (comb filtering) que consome o ganho de separação. O benefício do oráculo cruza zero em ≈5,5–6 ms (≈240–256 amostras) e o atraso principal de 17,4 ms está bem dentro da região negativa.

## Reprodução

```powershell
# RTX (runner principal)
python aar_pilot/diagnose.py --run <validation-002> --parent <tiresias_aar_benchmark> `
  --output <diagnostic-001> --cache-001 <validation-001> --max-seconds 900

# Local (complementar + figuras)
python aar_pilot/complementary.py --run runs/validation-002 --audio <tmp-wavs> --output runs/diagnostic-001
python aar_pilot/summarize_diagnostics.py --diag runs/diagnostic-001 --run runs/validation-002
python aar_pilot/plot_diagnostics.py --diag runs/diagnostic-001 --run runs/validation-002 `
  --output runs/diagnostic-001/figures --degrees 60
```

Áudio, EARS, KEMAR e SOFA permanecem fora do Git, na RTX.
