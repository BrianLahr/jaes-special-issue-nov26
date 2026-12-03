# Plano experimental para decisão conjunta

> Registro histórico deste snapshot. Para o experimento conjunto acordado, o [plano atual em `tiresias_aar_benchmark/codex/jaes-work`](https://github.com/joaocolombari/tiresias_aar_benchmark/blob/codex/jaes-work/docs/jaes/RESEARCH_PLAN.md) define cenas, oráculos, atenção, métricas e critérios de comparação. Este arquivo documenta hipóteses e pilotos anteriores; divergências exigem revisão antes de qualquer lote JAES.

## Questão e desfechos

**Hipótese de trabalho:** qualidade de separação isolada não prevê necessariamente o ganho do AAR quando erro espacial e atraso da via processada interagem com o caminho direto. Reportar qualidade de separação e efeito final no sistema como desfechos separados. Fixar variável primária e condições antes do lote principal.

## Etapa 1 — coortes e controles

- **EARS/KEMAR:** duas falas anecoicas e HRIRs; congelar falantes distintos em treino/validação/teste, seed, pares, duração, nível relativo, ângulos e versão/hash do SOFA. Evitar que o mesmo falante ou trecho apareça em partições diferentes. Comparar mistura, AuxIVA, TCN e máscara espacial nas mesmas cenas. Assinalar explicitamente quando um método conhece direção/HRIR e quando não conhece.
- **CEC2:** benchmark complementar no conjunto *dev* com DS/MVDR/MWF e 2/6 canais, IDs pré-fixados. Auditar prefixo só com interferência *após* inferência; mostrar todos os casos, subgrupos válidos e inválidos, `failed.json`, duração efetiva e resultados com calibração excluída. Se houver fala concorrente, distinguir B agregado de voz individual.
- Comparar métodos entre coortes somente como estudo de robustez, não fundir médias EARS e CEC2.

## Etapa 2 — métricas e estatística

- Por cena e ouvido: SI-SDR e ΔSI-SDR contra a mesma referência, SIR e perda de alvo com decomposição pós-inferência, erro de ganho e consistência `A+B≈mistura` quando aplicável.
- Pistas espaciais: ITD, ILD, IPD, IACC e erros tempo-frequência ponderados por energia; relatar se a saída retém imagem binaural ou apenas reprojeta uma fonte monofônica.
- Inteligibilidade/qualidade: especificar referências, alinhamento, taxa e população para STOI/ESTOI, MB-STOI/HASPI/HASQI; não chamar proxies de benefício clínico.
- Reamostragem, janelas, transientes, regiões silenciosas e escala devem ser idênticos entre métodos e auditados. Evitar SI-SDR em alvo quase nulo sem indicar energia e duração.
- Agregar por cena, bootstrap pareado com IC95%; sensibilidade a falante/sala, sementes e seleção, incluindo falhas. Não tratar blocos ou dois ouvidos como amostras independentes.

## Etapa 3 — causalidade e tempo

- Explicitar dependência de amostras futuras, duração da janela, hop, FIFO, estado e momento em que o bloco fica disponível. Para o protótipo CEC2 N=512/H=128/44,1 kHz, atraso programado N=11,61 ms, mas pipeline completo deve ser medido.
- Medir tempo por bloco de cada método separadamente (p50/p95/p99/máximo, overrun) mais formação/atualização de filtros, alocações, memória, CPU/GPU, sistema e dispositivo. RTF médio <1 não comprova prazo.
- Com HeadTrack, medir latência ponta a ponta por loopback e responder a movimento; registrar esvaziamentos de fila, latência da placa, atraso do túnel/sensor e qualidade de áudio sob yaw. Não usar a versão compensada para escuta como prova física.

## Etapa 4 — sistema AAR

- Definir $d_e[n]$ (som direto), $\hat s_{j,e}[n]$ (objeto estimado), $D_j$ (atraso absoluto/relativo) e $g_j(\theta)$ em dB. Comparar direto apenas, processado apenas, soma e oráculo; incluir ângulo fora de ±30°, orientação parada e em movimento.
- Relatar ganho de atenção ao alvo, vazamento, cancelamento/comb filtering do caminho direto e preservação espacial. A experiência com fones e áudios pré-gravados não equivale à escuta acústica de duas pessoas presentes.
- Se teste subjetivo for escolhido, construir estímulos e critérios após protocolo ético aprovado; não inferir benefício perceptual apenas de métricas objetivas.

## Gates antes da submissão

1. Identidade e generalização da TCN verificadas em teste independente; referência limpa nunca entra na inferência.
2. Coorte congelada e relatórios reproduzíveis com hashes, IDs, seeds, falhas e CIs.
3. Latência e deadlines mensurados em plataforma especificada; limitações embarcadas explicitadas.
4. Figuras AAR geradas com atraso não compensado, controle oracular e ablações de separação/espacialidade/latência.
5. Manuscrito revisado em conjunto, referências verificadas, contribuições e licença acertadas entre autores.
