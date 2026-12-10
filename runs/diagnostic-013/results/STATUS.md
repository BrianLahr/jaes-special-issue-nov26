# diagnostic-013: resultados recuperados em 10/12/2026, ~15:45 BRT

Cópias, só leitura, de `D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-013\<REDE>` (RTX-A) e, para a SMALL-RAW-L16, da RTX-B. Arquivos copiados: `config.json`, `log.csv`, `train_summary.json`, `infer-*/manifest.json` e `score-*/scores.json`. Nenhum wav e nenhum `.pt`. A análise está em `analysis/` (`analyze_013.py`).

## Estado de cada rede

| Rede | Treino (60 épocas) | Melhor val. interna (dB) | Escores disponíveis |
|---|---|---|---|
| SMALL-RAW | completo (RTX-B) | −20,72 (época 60) | d00, d04, d10, lote1 |
| SMALL-RAW-JIT4 | completo (RTX-B) | −19,72 (época 60) | d00, d04, d10, lote1 (#224 terminou 15:45 BRT) |
| SMALL-REF-L16 | completo (#222) | −22,25 (época 60) | d00, d04, d10, lote1 |
| SMALL-REF-JIT4-L16 | completo (#223) | −21,09 (época 60) | d00, d04, d10, lote1 |
| SMALL-RAW-L16 | época 42/60 na RTX-B, fim ~19:00 BRT | −20,84 (época 40) | nenhum; o escore ainda vai ser submetido |
| NET-RAW | na fila (#225), 42 → 60 + escore | — | nenhum |

Fila da RTX-A às 15:50 BRT: #224 completo (exit 0), #225 (NET-RAW 42 → 60 + escore) rodando. Nenhum passo não finito em nenhum treino. Em todas as redes completas, o melhor de validação está na época 60, ou seja, a curva ainda descia no fim do orçamento.
