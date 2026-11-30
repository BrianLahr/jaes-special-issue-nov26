# Protocolo de comparação para o artigo JAES (rascunho)

## Escopo

**Não alterar o núcleo da SOBRAC:** o Experimento V continua examinando efeito de qualidade de separação e atraso da geração de objetos. Esta extensão testa se três estimadores tradicionais e causais reproduzem, qualitativamente, as perdas observadas com os vazamentos sintéticos; acrescenta os custos computacionais e limitações de calibração. Não há alegação de hardware embarcado.

## Hipóteses e critérios de seleção

- Sinal CEC2 *CH1* possui um par binaural; *CH1+CH2+CH3*, seis canais. Os interferentes do CEC2 podem ser ruído, música ou vários falantes; B é o agregado, não necessariamente uma fonte espacial única.
- A inferência conhece a agenda de calibração e os sinais mistos, mas não conhece os sinais limpos.
- Congelar antecipadamente a lista de cenas, parâmetros STFT, faixas de calibração e `loading`/`speech_weight`. Não ajustar por cena usando o alvo conhecido; isso seria seleção informada pelos rótulos.
- Período de avaliação começa depois do aprendizado do filtro e após o transiente WOLA; considerar a exclusão da calibração no denominador temporal dos resultados.
- Preservar bitrate, amostragem, amplitude e alinhamento do CH1 sem resampling se possível.

## Experimentos mínimos

| ID | Isolamento | Configuração | Por quê? |
|---|---|---|---|
| A | Comparação de classes | DS, MVDR, MWF, 2 mics, mesma cena | Qualidade sob custo próximo |
| B | Disponibilidade espacial | 2 vs 6 mics, configurações idênticas | Ganho de informação espacial (não implica link implementável) |
| C | Latência | N/H pequenos, repetir A | Fronteira qualidade × atraso algorítmico × CPU |
| D | Propagação de erro | Inserir estimativas e **atraso físico** no AAR da SOBRAC | Efeito final no reforço e no target/interferer ratio |

## Métricas (não inferir benefício perceptual só delas)

- `SI-SDR` médio L/R e melhoria sobre o sinal de entrada; `SNR` não invariante a escala;
- `SIR` da estimativa A, utilizando decomposição das contribuições lineares **apenas na avaliação**; `SNR` da contribuição de A para separar preservação de alvo de rejeição de B;
- SI-SDR/SNR do objeto residual B versus `interferer_CH1`;
- STOI/ESTOI frente à imagem alvo de CH1, alinhada; esclarecer porque a medida não é uma nota clínica.
- ILD/IPD erros na estimativa A vs alvo puro, ponderados pela energia do alvo; as métricas são sensíveis a vazamento e distorção;
- `RTF`, p50/p95/p99/pico por bloco, porcentagem acima do prazo, latência total modelada = N (inclui fila explícita de um bloco H; atraso WOLA interno N−H), memória de buffers.

## Figura sugerida

1. Espectrogramas A/B originais versus A/B estimados por DS, MVDR e MWF (escala dB comum).
2. SI-SDR/STOI vs latência de STFT para os três métodos (pelo menos dois valores N/H).
3. Relação entre SI-SDR do separador, `ΔTIR` do sistema AAR e latência física (com vs sem compensação — AAR real deve usar sem compensação).

## Crítica pré-registrada

- Ruído de calibração não estacionário ou alvo ativo no prefixo torna `Rmix−Rn` estimador viesado.
- O erro de separação pode ser dominado por **calibração**, não pela superioridade intrínseca de MVDR/MWF.
- Matriz espacial com 2 canais e fontes próximas pode ser mal condicionada.
- Uma matriz WOLA de filtros independentes por frequência equivale a um sistema linear causal **com atraso finito**, não a filtros que necessariamente possuem suporte temporal de duração N. As caudas da STFT podem gerar variações espectrais.
- Interferência B = mixture − estimate A: o residual pode conter fala A; portanto B não é automaticamente um objeto independente válido para ganhos de AAR.
- Binauralidade preservada por reprojeção com RTF no DS/MVDR é apenas aproximada; a MWF pode alterar as pistas espaciais da interferência. Quantificar isso.
