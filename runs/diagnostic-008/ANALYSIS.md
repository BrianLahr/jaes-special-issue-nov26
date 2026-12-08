# diagnostic-008: resultados (redes causais MIMO TasNet, D = 96 amostras = 2,18 ms)

Treino e avaliação na RTX 3060, jobs #74–#79 da GpuQueue (código 33bef63), 07–08/12/2026. Pesos ficam só na RTX (`diagnostic-008/{raw,spatial}/best.pt`, SHA-256 em `train_summary.json`).

## Treino

| | NET-RAW | NET-SPATIAL |
|---|---|---|
| Parada | teto de 6 h (5 h 44 min) | teto de 6 h (5 h 48 min) |
| Épocas | 42 | 39 |
| Melhor SNR na validação interna | **23,61 dB** (época 42) | 18,88 dB (época 39) |
| Ainda melhorando ao parar | sim (`bad = 0`) | sim (`bad = 0`, lr ainda 1e-3) |

As duas pararam pelo orçamento, não por early stopping: nenhuma convergiu. A NET-SPATIAL é ~10% mais lenta por passo (0,53 contra 0,47 s) e estava ~4,7 dB atrás na mesma época.

## Avaliação nas 18 cenas congeladas (`validation-lowlat-64`)

- **H19 (lag e causalidade): confirmada.** Lag medido 96 em todas as 36 inferências; perturbação com os pesos treinados ok nas duas redes.
- **Vazamento:** L_eq mediano 52,3 dB (RAW) e 44,3 dB (SPATIAL), contra 4,6 dB da MASK 64/32 e 13,6 dB da AuxIVA 64/32 (007). Retenção mediana −0,04 e −0,10 dB.
- **RTF de GPU em lote:** mediana 0,013 (RAW) e 0,015 (SPATIAL). Streaming por bloco na CPU-alvo segue pendente.

### Benefício MBSTOI B (média de 18 cenas)

| λ (G) | NET-RAW | NET-SPATIAL | ORACLE_D_A | ORACLE0_A | MASK 64/32 | AuxIVA 64/32 |
|---|---|---|---|---|---|---|
| 1 (10 dB) | **+0,078** | +0,070 | +0,080 | +0,147 | −0,014 | −0,010 |
| 1,5 (12,6 dB) | **+0,125** | +0,115 | +0,128 | +0,170 | +0,014 | −0,008 |
| 2 (14,5 dB) | **+0,149** | +0,137 | +0,153 | +0,184 | +0,024 | −0,012 |
| 3 (17,5 dB) | **+0,172** | +0,158 | +0,178 | +0,201 | +0,031 | −0,019 |

Pareado por cena (`tables/paired_contrasts.csv`): as duas redes vencem MASK e AuxIVA em **18/18 cenas em todos os λ**; a menor vantagem por cena é +0,048. A NET-RAW vence a NET-SPATIAL em 18/18 cenas em todos os λ (+0,008 a +0,014).

- **H18: confirmada** (L_eq e B maiores que a MASK em λ = 1 e 2, pareado).
- **H17: rejeitada.** A variante com pistas espaciais ficou pior na validação interna (18,9 contra 23,6 dB) e em B. Ressalva: com orçamento fixo e nenhuma das duas convergida, isto compara "6 h de treino", não capacidade final; a SPATIAL fez 3 épocas a menos e ainda estava em lr 1e-3.
- **H20 (resíduo contra o oráculo de vazamento):** com L_eq ≥ 44 dB as redes estão no regime em que o oráculo de vazamento coincide com ORACLE_D_A (L → ∞). Resíduo B_NET − B_ORACLE_D_A em λ = 1: −0,002 (RAW) e −0,010 (SPATIAL), contra −0,062 da MASK em G = 10 dB no 007. Leitura: a NET-RAW praticamente atinge o teto imposto pela latência de 2,18 ms; o que resta até ORACLE0_A (+0,07 em λ = 1) é custo de atraso (L_delay), não de separação. Confirmação formal com a superfície do 007 não foi refeita aqui.

## Ressalvas de comparabilidade

- A rede não tem fluxo B (ŝ_B = 0, desvio 3 do pré-registro); MASK e AuxIVA do 004 incluem o reforço de B. O efeito é pequeno: ORACLE_D do 004 em λ = 1 dá +0,081, contra +0,080 de ORACLE_D_A aqui. UNPROC é idêntico (mesmas cenas, mesmo hash do manifesto).
- As 18 cenas já foram vistas em 001–007: mapeamento, não confirmação. Anecoico, KEMAR, alvo a 0°, só MBSTOI.

## Arquivos

- `raw/`, `spatial/`: `config.json`, `log.csv`, `train_summary.json`.
- `{raw,spatial}-inference/manifest.json`: lag, causalidade, vazamento e RTF por cena (WAVs ficam na RTX).
- `{raw,spatial}-scores/scores.json`: MBSTOI por cena, condição e λ.
- `tables/`: `B_mean_by_lambda.csv`, `paired_contrasts.csv`, `B_net_by_separation.csv`, `inference_by_scene.csv`.
- `logs/job-0000{74..79}.log`.
