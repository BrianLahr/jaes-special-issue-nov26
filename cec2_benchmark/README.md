> **ATUALIZAÇÃO 2026-11-11:** leia primeiro [`README_BENCHMARK_V2.md`](README_BENCHMARK_V2.md). O descobridor de cenas foi corrigido; o atraso físico do processador com FIFO explícita é `N` amostras (não `N-H`); o novo módulo `jaes_sep.benchmark` mede o RTF dos métodos separadamente e gera ICs pareados.

# CEC2: separação espacial **causal** em streaming — DS, MVDR e MWF binaural

Projeto educacional/de pesquisa, para ser colocado na raiz de `mestrado-eesc`. Os três métodos **não** precisam dos arquivos `target`/`interferer` durante a inferência. Utilizam apenas `mixed_CH1` (2 canais) ou `mixed_CH1/CH2/CH3` (6 canais), a 44.1 kHz. Os sinais de referência são carregados em uma **etapa de avaliação separada**, após a inferência.

> **Esta versão não substitui um sistema funcional de AAR em hardware.** Os filtros são causais no sentido de dependerem apenas de amostras já recebidas, mas a execução em tempo real no Python/Windows deve ser **medida** por bloco; hard real-time, consumo de energia, BLE interaural e latência eletroacústica não são demonstrados.

## Os três métodos

1. **DS / phase-aligned Delay-and-Sum:** estimativa espectral de um vetor de transferência relativo (RTF) e soma dos microfones após alinhamento de fase; normalização de resposta sem distorção na referência. Reprojeção da saída monofônica para o par L/R pelos coeficientes RTF. É o controle de complexidade mínima entre os três (não há garantia de boa resolução espacial com 2 microfones).
2. **MVDR / Minimum Variance Distortionless Response:** usa o mesmo RTF e a covariância de interferência para minimizar potência residual preservando resposta ao alvo sob o modelo local em frequência. A imagem binaural é reconstruída via RTF — abordagem simples, mas as pistas da interferência residual podem ser distorcidas.
3. **MWF / Binaural Multichannel Wiener Filter:** estima a **imagem binaural do alvo** com `W = R_t (R_t + μ(R_n+λI))^{-1}`; o termo residual é `mixture - target`. Beneficia-se de covariâncias espaciais sem exigir uma separação monofônica antes da renderização. Os parâmetros de covariância são **estimados causalmente** com uma etapa inicial de calibração.

As três saídas são dois objetos binaurais `A`/`B`. O objeto B é **resíduo**, não uma solução independente de separação da interferência. Nos casos CEC2, “B” pode corresponder a vários interferentes, ruído e música.

### Calibração e hipótese operacional (fundamental)

**Modo padrão: mistura apenas, sem dados limpos.** Assumimos que um trecho inicial do arquivo contém somente interferência (por padrão, 0,15–1,65 s) e que um trecho posterior contém alvo+interferência (2,20–3,30 s). Calculamos, usando APENAS amostras já recebidas:

- `R_n[k]` = covariância média observada no prefixo com interferência;
- `R_mix[k]` = covariância média observada mais tarde;
- `R_t[k] = Π_PSD(R_mix[k] - R_n[k])`, uma **estimativa aproximada**, não o espectro limpo;
- `d[k]` = autovetor principal de `R_t[k]`, normalizado pelo microfone frontal esquerdo.

Os coeficientes são calculados por `finalize_calibration()` **fora da rotina `push()`** no protótipo (em uma aplicação real, isso precisaria ocorrer em thread de menor prioridade, com troca atômica no limite do bloco), e então **congelados**. O cálculo de matrizes tem custo de inicialização `calibration_build_ms_outside_callback` separado do tempo por bloco. Antes disso, o programa emite a mistura atrasada (passthrough), sem alegar separação. As métricas começam **após a calibração**. Os WAVs para escuta são exportados com a latência constante já compensada apenas para comparação temporal; o relatório documenta `N` amostras de latência total com FIFO.

**Risco central:** o CEC2 pode ter início do alvo diferente, cabeça móvel e interferências não estacionárias. Se a janela de calibração contiver alvo ou a covariância de interferência mudar, os resultados podem piorar, inclusive em relação à mistura. O arquivo `manifest.json` registra auditoria do prefixo **usando as referências somente após a execução**; isso não as incorpora à inferência. Ajustar manualmente janelas baseadas em referências da MESMA cena é seleção pós-hoc, não avaliação cega; deve ser declarado e as escolhas devem ser congeladas antes de um conjunto de teste.

Se não houver prefixo sem alvo, **este protótipo não deve ser vendido como auto-calibrado**. Futuramente, substituir por RTFs de HRIR/BRIR medidas, DOA/calibração espacial ou um método de presença de fala causal. Este projeto **não** afirma resolver identificação cega do alvo.

## Instalação (Windows / PowerShell)

Extraia o ZIP na **raiz** de `F:\Brian\Documentos\Mestrado\mestrado-eesc` (ou em outra pasta de estudo). O ZIP contém um subdiretório `jaes_causal_separation/`. Entre nele:

```powershell
cd "F:\Brian\Documentos\Mestrado\mestrado-eesc\jaes_causal_separation"
..\.venv\Scripts\Activate.ps1  # se a .venv estiver na raiz do repositório
python -m pip install -r requirements.txt
python -m pytest -q
```

Caso utilize outro ambiente, ative-o antes do `pip install`.

## Executar um caso real

```powershell
python -m jaes_sep.cli --cec2-root "F:\Brian\Datasets\CEC2" --n-scenes 1 --seconds 8 --channels 2 --out outputs_jaes_sep
```

Forçar uma cena e comparar os **seis** microfones (CH1/2/3 L/R):

```powershell
python -m jaes_sep.cli --cec2-root "F:\Brian\Datasets\CEC2" --scene-id S00001 --seconds 8 --channels 6 --out outputs_jaes_sep
```

Se uma cena não estiver na instalação, descubra sua ID no notebook ou via `python -c "from jaes_sep.data import discover,DEFAULT_ROOT; print([x.name for x in discover(DEFAULT_ROOT)[:10]])"`.

Varredura conservadora (parâmetros **fixados antes** de rodar o lote):

```powershell
python -m jaes_sep.cli --cec2-root "F:\Brian\Datasets\CEC2" --n-scenes 20 --seconds 8 --channels 2 --no-audio --no-plots
```

Os resultados ficam em `outputs_jaes_sep/<SCENE_ID>/<2ch|6ch>/`:

- `metrics.csv` e `manifest.json` com hipóteses, números e caminhos de entrada.
- `reference_target.wav`, `reference_interference.wav`, `mixture.wav`.
- `das_target.wav`, `das_interference.wav`, `mvdr_*`, `mwf_*`.
- `waveforms.png`: quatro linhas, duas colunas — **originais A/B e estimativas A/B de cada método**.
- `spectrograms.png`: mesma organização e **mesma escala dB** para todos.
- `audio_gain.txt`: fator único de escala PCM_24 para todos os áudios (sem normalização individual).

O banco também gera `summary.csv` e `failed.json` para processamento em lote.

## Modo sem CEC2 (teste sintético)

```powershell
python -m scripts.make_synthetic --out data_synthetic
python -m jaes_sep.cli --cec2-root data_synthetic --n-scenes 1 --seconds 6.4 --n-fft 256 --hop 64 --out example_outputs
```

**Este teste sintético não representa o CEC2 e não deve ser usado como evidência de resultados científicos para o JAES.** É apenas um sinal de verificação de causalidade, formato dos arquivos, métricas e funcionamento.

## Notebook

`notebooks/01_CEC2_DS_MVDR_MWF_causal.ipynb` inclui derivação, leitura do CEC2, gráficos, audição e uma comparação paramétrica. Quando o drive `F:` não estiver disponível, ele executa sobre a cena sintética e **identifica claramente isso**.

## Regras de integridade da avaliação

1. Nunca usar `*_target_*.wav` ou `*_interferer_*.wav` na função `CausalSpatialBank.push` ou para calibrar os filtros principais.
2. As referências só são usadas para métricas, reconstrução das contribuições após a inferência, avaliação da premissa de prefixo e oráculos de análise se futuramente implementados.
3. Separar efeitos: (a) identificação do RTF, (b) limitações dos três filtros, (c) variabilidade da cena e orientação, (d) atraso algorítmico + eletrônica (não medido).
4. `RTF < 1` e baixa mediana por quadro **não bastam**: compare p99 e `max` com deadline `H/fs`, contando também o custo de calibração.
5. Normalizar o volume de cada áudio isoladamente mascararia o desempenho. Manter ganho comum.
6. `STOI/ESTOI` frente à imagem reverberante do alvo do CH1 serve como **proxy objetivo**, não equivalência com audiometria ou teste subjetivo, nem critério validado do AAR completo.
7. Um separador com interferência residual reduzida não necessariamente preserva ILD/IPD; o resultado AAR final depende também da sincronização do reforço com o caminho acústico direto.
8. Acesso simultâneo aos seis microfones bilaterais requer comunicação/sincronização não demonstrada por este código. Benchmark de seis canais é **limite com informação adicional**, não viabilidade do Tiresias provada.

## Antes de levar ao JAES

- Auditar prefixo de silêncio do alvo nas cenas escolhidas; congelar IDs e calibração para o benchmark.
- Comparar 2 e 6 canais **nos mesmos cenários** com configuração temporal igual.
- Executar condições `N=256,H=64`, `N=512,H=128` em amostras reais, medindo latência e qualidade.
- Caso a performance caia em presença de movimento da cabeça, reportar a falha; não escondê-la escolhendo exemplos favoráveis.
- Posteriormente, integrar ao AAR usando o **áudio com atraso físico não compensado**, mantendo as referências isoladas para avaliação pós-hoc.

## Fontes

- Clarity CEC2 data description: https://claritychallenge.org/docs/cec2/data/cec2_data
- Van den Bogaert, Doclo, Wouters & Moonen, JASA 2009, DOI: 10.1121/1.3023069.
- Souden, Benesty & Affes, IEEE TASLP 2010, DOI: 10.1109/TASL.2009.2025790.
- Frost, Proceedings of the IEEE 1972, DOI: 10.1109/PROC.1972.8817.

O código é uma implementação de estudo dessas **famílias**. Não replica integralmente algoritmos com rastreamento de covariâncias e preservação de pistas espaciais desses artigos.
