# Diagnóstico ganho × atraso — composição AAR (07/12/2026)

Extensão **somente leitura** derivada de `runs/validation-002/` e de `runs/diagnostic-001/`. Não reexecuta separadores, não altera a métrica oficial, não muda o controlador/contrato e **não abre o conjunto de teste**. Responde como o benefício do AAR depende conjuntamente da **intensidade de reforço** (`λ`) e do **atraso** (`D`), mantendo o caminho direto sem atraso.

## Hipótese e desenho

Hipótese: o desempenho negativo pode depender tanto do atraso quanto da relação de amplitude entre o caminho direto e o eletrônico. Ganhos recuperados: `g_A = 3,16227766` (+10,00 dB; coeficiente aditivo 2,16227766) e `g_B ≈ 1,051736` (+0,438 dB; coeficiente 0,051736).

Composição avaliada, sem normalização separada dos caminhos:

```
y[n] = x[n] + λ · Σ_i (g_i − 1) · s_i[n − D]
```

`x` é a mistura direta, `s_i` são as imagens limpas, `λ` escala igualmente as duas fontes (preserva a política de atenção e os ganhos relativos). `λ=0` é o `UNPROC` reutilizado; `λ=1` é o oráculo oficial.

- Atrasos nominais: `0; 2; 4; 5,805; 8; 17,415 ms` → amostras inteiras **0; 88; 176; 256; 353; 768** (efetivos 0; 1,9955; 3,9909; 5,8050; 8,0045; 17,4150 ms).
- `λ ∈ {0,25; 0,5; 1; 1,5; 2}`; 6 cenas balanceadas de 60° (3 díades × 2 lados), mesmas de `diagnostic-001`.
- Referência = fonte A limpa; intervalo de avaliação e MBSTOI oficiais preservados.

**Reuso comprovado:** `λ=1` para os seis atrasos é exatamente `oracle(direct, a, b, gains, D)` já calculado em `diagnostic-001`; os 36 pontos foram reutilizados por hash/manifesto idênticos. Custo: **180 chamadas novas** de MBSTOI (144 na grade + 36 no alinhamento).

## Consistência de atraso e custo

- Todos os 18 registros congelados usam `delay_samples = 768`; `MASK` e `AUXIVA` concordam em todas as cenas. O manifesto mapeia os nominais exatamente para `{0, 88, 176, 256, 353, 768}`.
- Job **#31** (`brian-jaes-gain-delay`): 17:33:45 → 17:46:41 UTC, **774,7 s** (~12,9 min), 180 chamadas, média 4,293 s, p95 4,433 s, exit 0. Teto de 1150 s respeitado; orçamento de 20 min respeitado. Extrapolação prévia ≈ 180 × 4,7 + 45 ≈ 891 s.
- Nenhum WAV foi commitado; áudio na RTX com hashes em `runs/validation-002/audio_sha256.json`.

## Diagnóstico da métrica: alinhamento global × atraso relativo

Subconjunto determinístico: uma cena por díade em 60°, lado `−060` (`p090-p091_-060`, `p092-p093_-060`, `p094-p095_-060`), condição `λ=1`, `D=768`. Convenção declarada: deslocar **somente a referência** por `k` amostras e pontuar; `k` é escolhido pelo **pico de correlação cruzada de energia** (mono, banda completa), **não** pelo máximo de MBSTOI. Controle: deslocar **referência e saída** pelo mesmo `k`.

| lag k | Q ref. deslocada (média) | Q ambas deslocadas (média) |
| ---: | ---: | ---: |
| 0 | 0,6277 | 0,6277 |
| 88 | 0,6533 | 0,6283 |
| 176 | 0,6774 | 0,6268 |
| 256 | 0,6986 | 0,6265 |
| 353 | 0,7192 | 0,6244 |
| 512 | 0,7602 | 0,6276 |
| 768 | 0,8002 | 0,6264 |

- **Deslocar ambas é inerte** (≈0,624–0,628): a métrica é íntegra para um atraso global comum.
- **Deslocar só a referência infla o MBSTOI** de 0,616→0,819, 0,624→0,761 e 0,643→0,821 (+0,14 a +0,20), alinhando a referência ao reforço atrasado e **desalinhando o caminho direto**.
- O lag de energia coincidiu com o máximo de MBSTOI (768) nas três cenas; portanto não há escolha retrospectiva de atraso. Mesmo assim, o valor alinhado é **diagnóstico otimista** e **não** é adotado como primário: os resultados oficiais (sem shift) permanecem primários. Isso separa “alinhamento global da referência” de “compensação do atraso relativo entre caminhos”.

## Resultados

ΔMBSTOI = Q(condição) − Q(UNPROC), 6 cenas. Médias por célula (λ × D):

| λ \ D (ms) | 0 | 1,9955 | 3,9909 | 5,8050 | 8,0045 | 17,4150 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0,25 | +0,057 | −0,025 | −0,024 | −0,044 | −0,057 | −0,064 |
| 0,50 | +0,088 | −0,043 | −0,036 | −0,065 | −0,089 | −0,126 |
| **1,00** | **+0,121** | **+0,065** | **+0,041** | **+0,003** | **−0,033** | **−0,145** |
| 1,50 | +0,138 | +0,106 | +0,078 | +0,041 | +0,001 | −0,141 |
| 2,00 | +0,149 | +0,126 | +0,097 | +0,060 | +0,018 | −0,137 |

O efeito **não é monotônico em λ**. Em `D=0` o benefício cresce com λ (soma coerente). Para `D≥2 ms`, λ=0,25 e 0,5 são **negativos** mesmo em atrasos curtos (λ=0,5 chega a −0,043 em 2 ms), enquanto λ≥1 recupera benefício positivo até 4–8 ms. A ordem λ=0,5 < λ=0,25 em 2 ms mostra um vale: reforço fraco-mas-não-nulo é pior que nenhum ou forte.

Consistência nas três díades (média por díade > 0 em todas):

| Região | Última condição consistente | Margem |
| --- | --- | --- |
| λ=1 (oficial) | **D ≤ 3,9909 ms (176 amostras)**; em 5,805 ms só 2/3 díades | margem mínima +0,029 |
| λ=1,5 | D ≤ 5,8050 ms (256 amostras) | +0,030 |
| λ=2 | D ≤ 5,8050 ms (256 amostras); em 8,0045 ms 2/3 | +0,049 |
| λ≤0,5 | apenas D=0 | — |

Em `D=17,415 ms` **todas** as intensidades são negativas (−0,064 a −0,145): o atraso longo não é recuperável por escala de ganho.

## Interpretação espectral (figura 5)

Filtro equivalente do alvo `H(f) = 1 + λ(g_A−1)e^{−jωD}`. A magnitude mínima em `D=768` é:

- λ=0,25 → 0,459; **λ=0,5 → 0,081** (quase cancelamento absoluto); λ=1 → **1,162**; λ=1,5 → 2,243; λ=2 → 3,324.

Isso explica o vale em λ≈0,5: é o único ponto com cancelamento quase total do alvo em algumas frequências. Para λ≥1 **não há cancelamento absoluto** (mínimo > amplitude do direto = 1), coerente com a observação de que o mínimo do filtro em λ=1 é 1,16227766. A queda em λ≥1 vem, portanto, da **interferência de caminho relativo / modulação comb**, não de anulação absoluta do alvo. A profundidade relativa do comb diminui com λ (λ=1: ~8,7 dB; λ=2: ~4,1 dB), mas o atraso longo continua dominando.

## Níveis e clipping

Todos os picos ficaram abaixo de **−9,8 dBFS** (pior caso λ=2, D=0) e `fraction_abs_ge_1 = 0` em todas as células. Não há clipping nas condições testadas. Os ganhos elevados são **condições diagnósticas offline**, não níveis seguros de reprodução.

## Decisão

**Regiões promissoras (λ=1 oficial):** somente `D ≤ ~4 ms` tem benefício médio positivo e consistente nas três díades; `D≈5,8 ms` é a fronteira; `D≥8 ms` é negativo. Margem para erros de separador: usando a penalidade de estimador observada em `diagnostic-001` (~0,03, conservadora), o benefício líquido aproximado é:

| D (ms) | benefício λ=1 | líquido após ~0,03 de erro |
| ---: | ---: | ---: |
| 0 | +0,121 | +0,091 |
| 1,9955 | +0,065 | +0,035 |
| 3,9909 | +0,041 | +0,011 |
| 5,8050 | +0,003 | −0,027 |
| 8,0045 | −0,033 | −0,063 |
| 17,4150 | −0,145 | −0,175 |

**Configurações de baixa latência (D = N + H):**

| FFT/hop | D amostras | D efetivo | Leitura |
| --- | ---: | ---: | --- |
| 512/256 (atual) | 768 | 17,415 ms | negativo |
| 256/128 | 384 | 8,707 ms | ~−0,04; provavelmente insuficiente |
| 128/64 | 192 | 4,354 ms | ~+0,034 bruto, ~+0,004 líquido; margem fina |
| 64/32 | 96 | 2,177 ms | ~+0,063 bruto, ~+0,033 líquido; melhor margem |

Recomendação para o próximo piloto: testar **64/32** como candidato primário e **128/64** como secundário, medindo `B` vs `UNPROC` e a varredura de oráculo; **não** presumir que funcionarão — 64/32 tem resolução de ~689 Hz e 128/64 ~345 Hz, muito mais grosseiras que 512/256 (~86 Hz), o que pode degradar a separação. `256/128` (8,7 ms) cai na região negativa e não é recomendado como primeira aposta.

## Medido, interpretação e hipótese

**Medido:** reuso exato de λ=1; ΔMBSTOI por λ×D nas 6 cenas; não monotonicidade em λ com vale em λ≈0,5; cruzamento em ≈5,5–6 ms para λ=1; região consistente nas 3 díades até 4 ms (λ=1) e 5,8 ms (λ=1,5–2); mínimo espectral 1,162 em λ=1; ausência de clipping; alinhamento só da referência infla o MBSTOI em +0,14…+0,20, enquanto deslocar ambas é inerte.

**Interpretação física:** em λ≥1 não há cancelamento absoluto do alvo; a perda vem da modulação comb e do descasamento temporal da cópia atrasada. Em λ≈0,5 há cancelamento quase total em algumas frequências. Aumentar λ estende a região positiva em atraso, mas muda a política de amplificação e não é gratuito.

**Hipótese não testada:** que 64/32 ou 128/64 preservem separação suficiente; que o padrão se mantenha em mais díades, outras separações, cabeça móvel, sala ou escuta real; que λ ajustado em tempo de execução seja viável; que MBSTOI preveja inteligibilidade. Sem ICs, sem significância, sem campanha definitiva.

## Limitações

- 6 cenas de 60° (3 díades); unidade de análise é a díade. Sem IC nem generalização populacional.
- Varredura só do oráculo; nenhum separador foi executado em outros atrasos/ganhos.
- O alinhamento diagnóstico é otimista por construção e não é resultado primário.
- MBSTOI é proxy; não houve métrica perceptual validada.
- `λ` é escala diagnóstica do reforço, não uma proposta de nível de reprodução.

## Arquivos e reprodução

- `manifest.json`, `timing.json`; `grid/<case>.json`; `alignment/<case>.json`; `tables/grid.csv`, `grid_summary.csv`, `summary.json`, `alignment.csv`.
- Figuras: `figures/fig1_heatmap.*` (ΔMBSTOI), `fig2_curves.*` (por díade), `fig3_fraction_positive.*`, `fig4_alignment.*`, `fig5_spectral.*`, `fig6_levels.*` (PNG/PDF).
- RTX: `python aar_pilot/diagnose_gain.py --run <validation-002> --parent <tiresias> --diag001 <diagnostic-001> --output <diagnostic-002> --max-seconds 1150`.
- Local: `python aar_pilot/plot_gain_delay.py --diag runs/diagnostic-002 --output runs/diagnostic-002/figures`.
