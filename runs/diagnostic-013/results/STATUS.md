# diagnostic-013: resultados recuperados em 10/12/2026 (atualizado 18:25 BRT)

Cópias, só leitura, de `D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-013\<REDE>` (RTX-A) e, para a SMALL-RAW-L16, da RTX-B. Arquivos copiados: `config.json`, `log.csv`, `train_summary.json`, `infer-*/manifest.json` e `score-*/scores.json`. Nenhum wav e nenhum `.pt`. A análise está em `analysis/` (`analyze_013.py`).

## Estado de cada rede

| Rede | Treino (60 épocas) | Melhor val. interna (dB) | Escores disponíveis |
|---|---|---|---|
| SMALL-RAW | completo (RTX-B) | −20,72 (época 60) | d00, d04, d10, lote1 |
| SMALL-RAW-JIT4 | completo (RTX-B) | −19,72 (época 60) | d00, d04, d10, lote1 (#224 terminou 15:45 BRT) |
| SMALL-REF-L16 | completo (#222) | −22,25 (época 60) | d00, d04, d10, lote1 |
| SMALL-REF-JIT4-L16 | completo (#223) | −21,09 (época 60) | d00, d04, d10, lote1 |
| SMALL-RAW-L16 | época 57/60 na RTX-B às 18:21 BRT, fim ~18:55 | −22,10 (época 56) | nenhum; escore depois do fim do treino |
| NET-RAW | completo (#225, 42 → 60) | −24,74 (época 59) | d00, d04, d10, lote1 |

Fila da RTX-A às 18:23 BRT: #222–#225 completos (exit 0); fila vazia. Nenhum passo não finito em nenhum treino. Em todas as redes completas, o melhor de validação está na época 60, ou seja, a curva ainda descia no fim do orçamento.
