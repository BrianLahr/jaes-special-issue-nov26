# diagnostic-010: referência física de ruído (blocking matrix) em redes pequenas, e alvo fora de 0°: pré-registro

Escrito e publicado **antes** de qualquer treino ou escore (08/12/2026), depois dos resultados do 008 (`runs/diagnostic-008/ANALYSIS.md`). Hiperparâmetros congelados aqui, sem busca. O treino é disparado pelo próprio Brian (`train-010.cmd` na RTX). Este documento, o código e os testes ficam no commit que precede o disparo.

## Motivação

No 008, as pistas espaciais explícitas (cos IPD, sin IPD e ILD em 1539 canais) pioraram a rede: NET-SPATIAL teve 18,9 dB de SNR de validação interna, contra 23,6 dB da NET-RAW, com o mesmo tempo de treino. Treino e validação andaram juntos, então não houve overfitting a locutores. Por outro lado, a NET-RAW (2,9 M parâmetros) já chega a 0,002 de B do oráculo atrasado em λ = 1.

A pergunta deixa de ser "pistas espaciais melhoram o teto?" e passa a ser **"conhecimento físico da direção do olhar troca capacidade e tempo de treino?"**, o que importa para XR, onde o modelo roda num dispositivo com pouca energia.

## Perguntas

1. Uma rede ~5,5× menor, que recebe uma referência de ruído calculada pela física, aprende mais rápido e chega mais perto da NET-RAW grande do que a mesma rede pequena sem a referência?
2. Quanto cada rede perde quando o alvo não está exatamente na direção assumida (0°)? Isto testa o overfitting ao cenário (anecoico, KEMAR, alvo a 0°), que o 008 não podia descartar.

## A referência física (`aar_pilot/tasnet.py`, `blocking_reference`)

- Com o par de HRIRs medidas a 0° (h_L0, h_R0), as mesmas que renderizam o alvo no treino:
  **u = h_R0 ∗ x_L − h_L0 ∗ x_R**.
- Para uma fonte a 0°, x_L = s ∗ h_L0 e x_R = s ∗ h_R0, então u = 0 exatamente. Sobra só o interferente, filtrado. É a blocking matrix de um beamformer GSC.
- FIR causal (u[n] usa só x[≤ n]), calculada em float32 mesmo sob AMP. **Não acrescenta latência**: a entrega continua em D = 96 amostras.
- As HRIRs ficam como buffer persistente no `state_dict`: a avaliação usa exatamente as HRIRs do treino.
- u passa por um **terceiro codificador linear** (Conv1d(1, N, 64, passo 32) + ReLU), cuja saída se junta às de L e R antes da norma e do gargalo. As máscaras continuam só sobre E_L e E_R.

## Variantes (tamanho congelado: `SMALL` em `tasnet.py`)

| | NET-SMALL-RAW | NET-SMALL-REF | NET-RAW (008, referência) |
|---|---|---|---|
| N (filtros), gargalo, H | 128, 64, 128 | 128, 64, 128 | 256, 128, 256 |
| TCN | X = 9 × R = 2 | X = 9 × R = 2 | X = 9 × R = 3 |
| Campo receptivo | 1,48 s | 1,48 s | 2,23 s |
| Parâmetros | 531 813 | 548 453 | 2 921 655 |
| Entradas | L, R | L, R, u | L, R |

A única diferença entre as duas pequenas é o canal u: o terceiro codificador (8 192 pesos) e a largura de entrada da norma e do gargalo (testado). Semente, dados, perda, otimizador, lote, época e orçamento são idênticos, e iguais aos do 008 (AdamW 1e-3, ReduceLROnPlateau, clipping 5, AMP, lote 8, 1000 passos por época, validação interna de 256 cenas, early stopping com paciência 10, semente 20261207, mesmos locutores e mesmo gerador de cenas).

**Desvio em relação ao 008:** teto de **3 h por variante** (o 008 usou 6 h), para caber numa noite junto com as avaliações. A comparação com a NET-RAW grande usa a curva dela no `log.csv` do 008, na mesma época e no mesmo tempo decorrido.

## Robustez: alvo fora da direção assumida (`aar_pilot/render_mismatch.py`)

- **Não há outra HRTF na RTX** (só `KEMAR_s.sofa`, uma cabeça e uma distância). Baixar outra base fica para depois, com o ok do Brian.
- Em vez disso: as mesmas 18 cenas congeladas (mesmos trechos EARS, escalas, ganhos AAR e HRIR do interferente), re-renderizadas com o alvo deslocado **δ ∈ {0°, 4°, 10°} em direção ao interferente** (azimute δ · lado). Todas as redes continuam assumindo o alvo a 0°.
- **δ = 0 é o controle:** o render aborta se não reproduzir as imagens congeladas (|erro| ≤ 1e-6). A imagem do interferente é conferida em todo δ.
- Escore igual ao 008 (MBSTOI, NET, ORACLE_D_A e ORACLE0_A, λ ∈ {1; 1,5; 2; 3}), com referência no alvo deslocado e UNPROC recalculado para cada render. No run congelado o UNPROC registrado é mantido e o re-escore é guardado como verificação.
- Redes avaliadas: NET-RAW (008), NET-SMALL-RAW e NET-SMALL-REF.
- Relação com o 009 (MASK com template errado em 4° e 10°): mesma magnitude de erro de direção, mas não a mesma geometria (lá o template se move; aqui o alvo se move). A comparação é qualitativa.

## Hipóteses

- **H21 (velocidade).** A NET-SMALL-REF tem SNR de validação interna maior que a NET-SMALL-RAW em todas as épocas a partir da 3ª, e chega a 20 dB em menos épocas.
- **H22 (capacidade).** Nas 18 cenas congeladas, B da NET-SMALL-REF fica a até 0,01 do B da NET-RAW grande em λ = 1 e λ = 2 (média), e acima do B da NET-SMALL-RAW pareado por cena (≥ 12/18).
- **H23 (robustez da rede grande).** Com δ = 4°, B da NET-RAW cai menos de 0,01 em λ = 1; com δ = 10°, cai mais que isso.
- **H24 (custo da física).** A queda de B de δ = 0 para δ = 10° é maior na NET-SMALL-REF do que na NET-SMALL-RAW, porque o alvo deslocado vaza para u.
- **Controles.** Lag 96 e causalidade com pesos treinados nas duas redes novas; δ = 0 reproduz as imagens congeladas; B da NET-RAW em δ = 0 igual ao do 008 (±0,002).

## Ordem na fila (`train-010.cmd`)

1. Render de δ = 0, 4 e 10 (CPU, minutos).
2. NET-RAW do 008 nos três renders: `infer` + `score` (~3 min cada). Esse resultado sai cedo mesmo se o treino falhar.
3. Treino NET-SMALL-RAW (≤ 3 h) e NET-SMALL-REF (≤ 3 h).
4. As duas redes novas: `infer` + `score` no run congelado `validation-lowlat-64` e nos três renders.

Total estimado: ~7 h.

## Limites

- Uma cabeça (KEMAR), anecoico, alvo perto de 0°, só MBSTOI. As 18 cenas já foram vistas: mapeamento, não confirmação.
- A NET-SMALL-REF usa a HRIR exata do KEMAR do treino e do teste: no 0° casado, u é perfeito. O teste com δ mede parte desse otimismo, mas não troca a cabeça.
- O tempo de cômputo é de lote na GPU; o streaming por bloco na CPU-alvo segue pendente.
