# diagnostic-008: redes causais MIMO TasNet com e sem pistas espaciais: pré-registro

Escrito e publicado **antes** de qualquer treino ou escore (07/12/2026). Hiperparâmetros congelados aqui, sem busca. O treino é disparado pelo próprio Brian (um `.cmd` na RTX). Este documento, o código e os testes ficam no commit que precede o disparo.

## Pergunta

1. Uma rede neural causal, com a mesma latência entregue da MASK 64/32 (D = 96 amostras = 2,18 ms), extrai o alvo da direção do olhar melhor que a MASK e a AuxIVA na composição AAR oficial?
2. Incluir pistas espaciais explícitas (cos IPD, sin IPD, ILD) no treino ajuda, como em Han, Luo & Mesgarani (Interspeech 2021, tabela 1: 8,4 contra 7,3 dB)?
3. Onde cada rede cai no design chart do 006/007 (plano D × L)?

## O que já existia (inventário, `docs/INVENTARIO_TCN_AUXIVA.md`)

- As TCNs v1/v2 do mestrado já usavam IPD/ILD. **Não existe** variante sem pistas, e nenhuma ablação foi registrada no GitHub (`mestrado-eesc`, todas as branches; busca feita em 07/12/2026).
- A TCN v2 tinha 11,61 ms, B = x − A, e foi avaliada em 5 cenas sem AAR. Este bloco substitui aquela comparação.

## Arquitetura (`aar_pilot/tasnet.py`)

- **MIMO Conv-TasNet causal:**
  - Dois codificadores lineares L/R: Conv1d(1, 256, janela 64, passo 32), com ReLU.
  - Norma por quadro sobre os canais (causal), gargalo 1×1 de 128.
  - TCN causal com X = 9 blocos × R = 3 repetições, H = 256, kernel 3, dilatações 1…256, padding só à esquerda, PReLU, sem BatchNorm e sem lookahead.
  - Máscaras sigmoides sobre E_L e E_R, dois decodificadores lineares.
- **Tamanho:** campo receptivo de 3067 quadros = 2,23 s. Parâmetros: NET-RAW 2 921 655; NET-SPATIAL 3 121 725.
- **Saída única:** a imagem binaural do alvo na direção do olhar (0°). Sem PIT, com a identidade resolvida por construção.
- **NET-SPATIAL:** acrescenta cos IPD, sin IPD e ILD (10·log10 da razão de potências / 20, saturado em ±3) de uma STFT só de passado:
  - Janela Hann de 1024 amostras (23,2 ms) **terminando na mesma amostra que o quadro do codificador**, hop de 32.
  - Calculada em float32.
- **NET-RAW:** idêntica sem essas features. Nada mais muda: semente, dados, otimizador, épocas, orçamento e código. Só a largura de entrada da primeira norma e do gargalo difere (testado).
- **Entrega:** o quadro t cobre [32t − 32, 32t + 32), então a saída do decodificador olha no máximo 63 amostras à frente (testado).
  - A saída entregue é esse sinal atrasado de **D = (64 − 32) + 32 + 32 = 96 amostras**: deslocamento WOLA + coleta do bloco + um hop de cômputo. É o mesmo cronograma e a mesma latência da MASK 64/32.
  - O fluxo entregue não depende de nenhuma amostra futura (teste de perturbação nas fases 0, 1 e 31 do hop; repetido com os pesos treinados no estágio `infer`).

### Desvios declarados em relação à especificação do coordenador

1. **fs = 44,1 kHz, e não 16 kHz.** Ganhos:
   - Elimina a reamostragem 44,1↔16 kHz, com sua latência e seu descasamento de fase.
   - Dá à rede exatamente D = 96 amostras, o mesmo da MASK 64/32 com que ela será comparada.
   - Custo: 1378 quadros/s, contra 1000/s a 16 kHz com passo de 16. A janela do codificador é 1,45 ms; a de Han é 4 ms, e a especificação pedia 2 ms.
2. STFT espacial de 23,2 ms (1024), e não 32 ms.
3. **Sem fluxo B:** a rede extrai só o alvo; ŝ_B = 0. O reforço de B (g_B − 1 ≈ 0,05) é retirado também dos oráculos de comparação (ORACLE_D_A, ORACLE0_A).
4. Sem ruído difuso no treino.
5. NET-SPATIAL tem 3,12 M de parâmetros, levemente acima de "1 a 3 M".

## Dados (`aar_pilot/tasnet_data.py`)

- **Mesmo render das cenas de avaliação:** HRIRs MMHR KEMAR horizontais a 1,7 m (`horizontal_hrirs`, mesma origem global de atraso), convolução `fftconvolve`, 44,1 kHz, EARS 48 kHz → 44,1 kHz por `resample_poly(147, 160)`, RMS seco de 0,02.
- **Locutores:**
  - Treino: só o split `train` do manifesto de cenas (`ears-scenes-v2`).
  - Validação interna: os 8 últimos do split `train` (p082–p089).
  - Treino: 81 locutores, 9801 arquivos; validação interna: 968 arquivos.
  - O código **aborta** se qualquer locutor dos splits `validation` ou `test`, ou das 3 díades de validação (p090–p095), entrar. Isso é testado e a lista é gravada em `config.json`.
- **Arquivos:** `rainbow_*`, `sentences_*`, `freeform_speech_*` e `emo_*_sentences`. Não verbais, interjeições, canto e `emo_*_freeform` ficam fora.
- **Cena:**
  - Alvo a 0°.
  - Interferente de outro locutor num azimute medido sorteado com |az| > 10° (grid de 2°, frente e trás).
  - SIR uniforme em [−5, +5] dB.
  - Segmentos de 4 s (176 384 amostras).
  - Mistura on-the-fly e determinística pelo par (semente, índice): o treino retomado vê as mesmas cenas.

## Treino (`aar_pilot/train_tasnet.py`)

- **Perda:** −SNR (sensível a escala e a deslocamento) nas duas orelhas, entre o fluxo **entregue** e a imagem binaural limpa do alvo **atrasada exatamente 96 amostras**. Sem busca de lag.
- **Otimização:** AdamW com lr 1e-3 e weight decay 1e-5; ReduceLROnPlateau com fator 0,5 e paciência 3; clipping de gradiente em 5; AMP fp16 com GradScaler (features espaciais e perda em float32).
- **Épocas e parada:** batch 8, época de 1000 passos, validação interna em 256 cenas fixas. Early stopping com paciência de 10 épocas (melhora > 0,001 dB).
- **Checkpoints e logs:** `last.pt` a cada época (retomável), `best.pt` pela validação interna, `log.csv` e `train_summary.json` com o SHA-256 do `best.pt`. Os pesos ficam só na RTX, nunca no git.
- **Teto de 6 h por variante:**
  - O laço para sozinho a 5 h 50 min (tempo acumulado entre retomadas).
  - Um subprocesso com `timeout` de 6 h garante o teto rígido.
- **Semente:** 20261207 nas duas variantes.

## Avaliação (`aar_pilot/evaluate_tasnet.py`)

- **`infer`:** inferência no `best.pt` nas 18 cenas congeladas de `validation-lowlat-64` (manifesto `9ebb9c6b…aa4f4`), a partir da amostra 0, sem calibração. Mede:
  - o lag efetivo por correlação cruzada com o alvo limpo (esperado: 96);
  - a causalidade com os pesos treinados (perturbação em float64 na CPU);
  - o vazamento equivalente e a retenção (definição do 007);
  - o RTF na GPU.
- **`score`:** MBSTOI oficial com referência no alvo limpo, lag 0, [0, N). Condições NET, ORACLE_D_A e ORACLE0_A, para λ ∈ {1; 1,5; 2; 3} (G = 10; 12,55; 14,53; 17,49 dB). Com isso: B, L_delay e L_res.
- **Comparação:** MASK e AUXIVA 64/32 dos diagnostics 004/005 (λ = 1 a 3), e posição no plano D × L do 007.

## Hipóteses

- **H17.** A perda de validação interna da NET-SPATIAL é menor que a da NET-RAW (SNR maior), e B_NET-SPATIAL > B_NET-RAW em λ = 1 nas 18 cenas.
- **H18.** As duas redes têm L_eq mediano maior que a MASK 64/32 (menos vazamento) e B > B_MASK em λ = 1 e λ = 2, pareado por cena.
- **H19.** O lag medido é 96 em todas as cenas, e a causalidade com os pesos treinados se mantém.
- **H20.** O resíduo das redes contra o oráculo de vazamento do 007 é menor em módulo que o da MASK: a distorção da rede é mais bem descrita pelo modelo atraso + vazamento.

## Custo e execução

- Um smoke curto na fila mede o custo por passo e por época e valida o ambiente (`D:\brian\Python\.venv`, torch 2.14.1+cu126): 40 passos em tamanho real, 1 época, 16 cenas de validação, mais `infer` e `score` sobre esse checkpoint. Os números do smoke são de pipeline, não resultados.
- **Treino:** ≤ 6 h por variante, em sequência (RAW e depois SPATIAL), disparado pelo Brian com um único `.cmd`. Logo depois, na mesma fila: `infer` (~1 min) e `score` (216 chamadas de MBSTOI, ~2 min) de cada rede.

## Emenda 1 (07/12/2026, depois do smoke e antes de qualquer treino real)

Só eficiência do carregamento, sem mudança de dados, modelo, perda ou otimização. Motivo: o perfil na RTX (job #69) mediu:

- Passo de GPU isolado: 0,46 s (RAW) e 0,53 s (SPATIAL), com pico de 6,4 e 7,0 GB.
- Partida dos workers do DataLoader no Windows: 44 a 62 s por loader. O código antigo criava dois loaders por época (treino e validação).
- Leitura fria do EARS em F: (48 GB de fala de treino): 0,82 s por lote com 6 workers. Com cache quente e 10 workers: 0,12 s.

Mudanças:

1. Um único loader de treino persistente para o run inteiro. A época e continua vendo exatamente as cenas [e·1000·8, (e+1)·1000·8) do amostrador determinístico, inclusive depois de uma retomada.
2. As 256 cenas da validação interna são renderizadas uma vez e ficam na memória.
3. 12 workers (antes 6) e prefetch 4. A partida dos loaders conta no orçamento de 6 h.

Verificação (smoke2, job #73, NET-SPATIAL, 2 épocas de 150 passos, código 33bef63):

- 0,65 a 0,70 s por passo, com a GPU a 97%. A partida (validação renderizada e workers) custa ~100 s, uma vez só.
- Estimativa: ~12 min por época de 1000 passos. Em 5 h 50 min, ≈ 29 a 31 épocas (NET-SPATIAL) e um pouco mais na NET-RAW, ou seja, ≈ 240 mil cenas de 4 s por variante.

## Limites

- Anecoico, uma HRTF (KEMAR) e o alvo sempre à frente, como no protocolo.
- As 18 cenas de validação já foram vistas em 001–007. Isto é mapeamento, não confirmação.
- O tempo de cômputo é de lote na GPU. Um streaming por bloco de 32 amostras, com tempo medido na CPU-alvo, fica pendente.
- MBSTOI apenas, sem teste de escuta.
