# MBSTOI mais rápido: profiling e versão vetorizada (08/12/2026)

## Onde vai o tempo

Medido na RTX (32 processadores lógicos) com uma cena real do diagnostic-011: `profile_reference.py`, saída em `profile_reference.txt`.

- **Fila (`gpuqueue.py`):** o custo do worker é desprezível. Ele faz poll a cada 2 s e os jobs entram em sequência sem espera.
- **MBSTOI domina os jobs de escore.**
  - Lambda D96: 594 chamadas × 3,96 s, com 12 processos, em 203 s de parede.
  - Superfície: 1620 chamadas × 3,96 s em 541 s.
  - Juntos (λ, superfície e vazamento), esses jobs são ~30 dos ~50 min de cada lote do 011.
- **Dentro do MBSTOI (pyclarity), 89% do tempo é o laço Python duplo de `equalisation_cancellation`:**
  - 15 bandas × ~980 quadros = 14 715 iterações;
  - cada iteração avalia 12 expressões pequenas em grade 100 τ × 40 γ;
  - ~3,2 milhões de chamadas de função por escore.

## O que muda (`aar_pilot/fast_mbstoi.py`)

Mesmo algoritmo e mesmos parâmetros. Cada expressão da grade depende do quadro só por alguns escalares, como Σ L·ρ e Σ L₁L₂. Por isso:

- Esses escalares são calculados para todos os quadros de uma vez.
- As grades E_xx e E_yy são montadas por broadcasting, em blocos de 32 quadros.
- E_xy é avaliado só no ponto (τ, γ) escolhido.
- O laço do better-ear e o da envoltória de 1/3 de oitava também ficaram vetorizados.
- Reamostragem, remoção de silêncio e STFT continuam sendo as funções originais do pyclarity.

## Resultado

**Exatidão** (`check_fast.py`, 42 chamadas em 6 cenas sorteadas dos lotes 1–8):

- Condições testadas: mistura, ORACLE0, ORACLE_D, MASK e AuxIVA com reforço, e estimativas puras.
- Diferença máxima de **3,3e-16**: 20 de 42 iguais bit a bit e o resto no último bit do double.

**Velocidade:**

| | por chamada | 12 processos | 16 processos |
|---|---|---|---|
| referência (pyclarity) | 4,41 s | 1,69 cham./s | 2,06 cham./s |
| vetorizada | 0,60 s (**7,3×**) | 5,32 cham./s (**3,1×**) | 6,16 cham./s (**3,0×**) |

- **Medição de throughput** (`throughput.py`): 72 chamadas, incluindo a leitura dos WAVs. As linhas da vetorizada foram medidas com `OPENBLAS_NUM_THREADS=1`.
- **Processos em paralelo:** o ganho cai de 7× para ~3× porque a versão vetorizada é limitada por banda de memória. Por isso 16 processos rendem mais que 24.
- **Melhor combinação:** vetorizada com 16 processos e `OPENBLAS_NUM_THREADS=1`, cerca de **3,6×** o throughput atual (12 processos, referência).

## Ainda não ligado nos pipelines

Os scripts de escore têm controles de igualdade exata contra escores congelados (por exemplo, λ = 1 deve reproduzir o run original bit a bit), e a versão vetorizada difere no último bit. Para usá-la é preciso:

1. uma opção `--mbstoi fast`, registrada no manifesto;
2. comparar com tolerância de 1e-12 em vez de igualdade.

## Próximos candidatos (não medidos ainda)

- **Cache da referência:** nos jobs de λ, superfície e vazamento, todas as condições de uma cena usam o mesmo sinal limpo. A reamostragem dele e a grade E_xx poderiam ser calculadas uma vez por cena. Estimativa: mais ~30–40%.
- **Estágio `grid` (`run.py`, ~6,5 min por run):** ainda não perfilado. Ele também chama o MBSTOI, então deve ganhar com a troca; os separadores em si não foram medidos.
