# diagnostic-013: redes finais do artigo, com orçamento comum de 60 épocas

Pré-registro, 09/12/2026. Decisões do Brian em 09/12: lista de redes, 60 épocas com retomada, G = 20 dB nominal e nenhum λ.

## Redes

| Rede | Variante | Encoder L/S | Entrega | Jitter | Origem |
|---|---|---|---|---|---|
| NET-RAW | raw (FULL) | 64/32 | 96 amostras (2,18 ms) | 0 | retomada do 008, época 42 → 60 |
| SMALL-RAW | small-raw | 64/32 | 96 | 0 | retomada do 010, época 58 → 60 |
| SMALL-RAW-JIT4 | small-raw | 64/32 | 96 | ±4° | retomada do 010, época 26 → 60 |
| SMALL-RAW-L16 | small-raw | 16/8 | 24 amostras (0,54 ms) | 0 | do zero até 60 |
| SMALL-REF-L16 | small-ref (pista u) | 16/8 | 24 | 0 | do zero até 60 |
| SMALL-REF-JIT4-L16 | small-ref | 16/8 | 24 | ±4° | do zero até 60 |

- **Fixo em todas:** batch 8, lr 1e−3, AdamW, ReduceLROnPlateau, 1000 passos por época, semente e sampler determinístico, AMP.
- **Orçamento:** exatamente 60 épocas, com early stopping desligado e sem teto de horas. O modelo final é o melhor de validação interna dentro das 60 épocas (`best.pt`). A partir de agora há um checkpoint por época.
- **Retomadas:** continuam do `last.pt`, com otimizador, scheduler e posição do sampler, numa cópia da pasta original. As pastas do 008 e do 010 ficam intactas.
- **Mudanças de velocidade, sem efeito na dinâmica do treino:**
  - `cudnn.benchmark` e TF32 (matmuls);
  - `oaconvolve` no lugar de `fftconvolve` na renderização das cenas (iguais a ≤ 1e−10, com teste);
  - workers do DataLoader ajustados aos núcleos livres.
- **Arquitetura das redes L16:** é a da SMALL, com o mesmo TCN de 2 × 9 blocos; muda só o encoder (L = 16, S = 8).
  - O campo receptivo, em quadros, é o mesmo; em segundos cai para 0,37 s (contra 1,48 s).
  - O custo sobe para 5,4–5,6 GFLOP/s, contra 1,42 da SMALL L64 (`tools/flops.py`, `runs/diagnostic-012/flops.csv`).

## Hipóteses

- **H1 (rede menor):** a SMALL-RAW não perde para a NET-RAW em B (G = 20 dB, δ = 0°). O teste é a diferença de B entre elas com IC 95% por bootstrap de díade; é sustentada se o limite inferior ficar acima de −0,01.
- **H2 (jitter):** com o alvo deslocado (δ = 4° e 10°), B(SMALL-RAW-JIT4) > B(SMALL-RAW), e em δ = 0° o custo do jitter é pequeno (|ΔB| < 0,01).
- **H3 (pista espacial com janela curta):** com L = 16 a pista u devolve o que a janela curta perde.
  - B(SMALL-REF-L16) > B(SMALL-RAW-L16) em δ = 0°;
  - B(SMALL-REF-L16) ≥ B(SMALL-RAW), a rede L64, graças à menor latência;
  - a referência do teto é o oráculo atrasado: em G = 10 dB, B = +0,107 em D = 24 contra +0,080 em D = 96 (varredura #211, 18 cenas).
- **H3b:** a SMALL-REF-JIT4-L16 mantém H3 e dá robustez em δ = 4°.

## Escore

- **MBSTOI:** `--mbstoi numba`, o fast_mbstoi com a busca EC em Numba. É idêntico ao fast numpy; isso é verificado em 6 cenas reais antes do uso (`tools/check_numba_mbstoi.py`, |dQ| ≤ 1e−12).
- **Lei de ganho:** cabeça no alvo, g_A = 10^(G/20), ŝ_B = 0, em G = 20 dB (nominal) e 10 dB.
- **Condições:** NET, ORACLE_D_A (o oráculo com o mesmo atraso de entrega da rede: 96 ou 24) e ORACLE0_A.
- **Cenas:**
  - as 18 do validation-lowlat-64 re-renderizadas com δ = 0°, 4° e 10° (render-d00/d04/d10 do 010);
  - as 18 do lote 1 (p096–p101, `diagnostic-011/b1-n64`, só δ = 0°).
- **Encadeamento:** cada rede, ao terminar, roda a inferência e o escore em seguida (`tools/run_final_nets.py`, configuração em `final_nets.json`).

## Execução

- Primeiro um smoke de tempo (`tools/speed_probe.py`): tempo por passo de cada arquitetura sozinha e de 2 ou 3 redes juntas, com uso de GPU e memória.
- Se treinar em paralelo aumentar a vazão total, as redes L16 (o caminho crítico) rodam juntas num mesmo job e as retomadas vêm depois. Senão, tudo roda em série.
- O plano final da fila e os ETAs ficam registrados no relatório de submissão.
