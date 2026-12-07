# diagnostic-002 — ganho × atraso

Extensão **somente leitura** de `runs/validation-002/` e `runs/diagnostic-001/`. Não reexecuta separadores, não altera a métrica oficial, não muda o controle/metodologia e não abre o teste. Análise completa em [`ANALYSIS.md`](ANALYSIS.md).

## Conteúdo

- `manifest.json`, `timing.json` — escopo, reuso, consistência de atraso e custo medido.
- `grid/<case>.json` — grade λ × D por cena (6 cenas de 60°), com níveis RMS/pico.
- `alignment/<case>.json` — sensibilidade ao alinhamento global (3 cenas, λ=1, D=768).
- `tables/` — agregados `grid.csv`, `grid_summary.csv`, `summary.json`, `alignment.csv`.
- `figures/` — heatmap ΔMBSTOI, curvas por díade, fração positiva, alinhamento, espectro e níveis (PNG/PDF).

## Achado em uma frase

O efeito é conjunto em λ e D e **não monotônico em λ**: para D≥2 ms, λ≤0,5 é negativo (λ=0,5 tem mínimo espectral ~0,08, quase cancelamento), enquanto λ=1 é positivo e consistente nas três díades só até ~4 ms (176 amostras); em λ=1, o cruzamento é ≈5,5–6 ms e 17,4 ms é negativo para todo λ. Em λ=1 não há cancelamento absoluto do alvo (mínimo 1,162), então a perda vem da modulação comb / descasamento relativo.

## Reprodução

```powershell
# RTX
python aar_pilot/diagnose_gain.py --run <validation-002> --parent <tiresias> `
  --diag001 <diagnostic-001> --output <diagnostic-002> --max-seconds 1150

# Local
python aar_pilot/plot_gain_delay.py --diag runs/diagnostic-002 --output runs/diagnostic-002/figures
```
