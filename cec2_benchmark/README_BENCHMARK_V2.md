# Correção do CEC2 + Benchmark estatístico — DS / MVDR / MWF

**Data:** novembro de 2026 · **Objetivo:** comparar três famílias clássicas de estimadores espaciais em streaming para uma extensão **modesta** do Experimento V da SOBRAC. **Não há resultados reais do CEC2 neste pacote**: o disco F: está no computador do pesquisador.

## 1. Diagnóstico da falha "No scenes found"

A correção v3 identifica duas falhas anteriores: o diretório CEC2 é `clarity_CEC2_data/clarity_data/dev/scenes` **e os arquivos da versão local utilizam `S06001_mix_CH1.wav` (não `*_mixed_CH1.wav`)**. Agora ambos os padrões `*_mix_CH1.wav` e `*_mixed_CH1.wav` são aceitos, com prioridade para `_mix` quando coexistirem.

No PowerShell, a partir da raiz do projeto:

```powershell
python -m jaes_sep.cli --cec2-root "F:\Brian\Datasets\CEC2" --diagnose
```

Ou diretamente no disco:

```powershell
Get-ChildItem "F:\Brian\Datasets\CEC2" -Recurse -File -Filter "*_mix_CH1.wav" |
    Select-Object -First 5 -ExpandProperty FullName
```

Se nada for encontrado, verifique se `clarity_CEC2_data` foi extraído (o pacote `.tgz` pode ainda estar compactado), se há outra unidade, e se os WAVs da versão core v1_1 estão presentes. Uma pasta com `metadata/` somente não basta.

## 2. Instalação no mestrado-eesc

Extraia o ZIP na raiz `F:\Brian\Documentos\Mestrado\mestrado-eesc`, substituindo a pasta anterior `jaes_causal_separation` (pode guardar backup se houver modificações locais).

```powershell
cd "F:\Brian\Documentos\Mestrado\mestrado-eesc\jaes_causal_separation"
..\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m jaes_sep.cli --cec2-root "F:\Brian\Datasets\CEC2" --diagnose
```

### Uma única cena, para verificar o fluxo

```powershell
python -m jaes_sep.cli `
  --cec2-root "F:\Brian\Datasets\CEC2" `
  --n-scenes 1 --channels 6 --seconds 0
```

O comando anterior usa os três métodos no mesmo loop. Seu RTF é **cumulativo** e não deve ser utilizado para comparar o custo individual entre métodos.

## 3. Benchmark estatístico pareado (recomendado)

**Piloto:**

```powershell
python -m jaes_sep.benchmark `
  --cec2-root "F:\Brian\Datasets\CEC2" `
  --out outputs_jaes_benchmark\pilot `
  --n-scenes 5 --seed 2026 --channels 2,6 `
  --n-fft 512 --hop 128 --seconds 0 `
  --audio-scenes 2 --bootstrap 500
```

**Lote principal:** o número de cenas é uma escolha de amostragem e não garante poder estatístico; use 120 para iniciar, avalie variabilidade e faça análise de sensibilidade com a coorte completa se possível. Antes do lote principal, fixe a configuração e não altere parâmetros olhando resultados da mesma coorte.

```powershell
python -m jaes_sep.benchmark `
  --cec2-root "F:\Brian\Datasets\CEC2" `
  --out outputs_jaes_benchmark\main `
  --n-scenes 120 --seed 2026 --channels 2,6 `
  --n-fft 512 --hop 128 --seconds 0 `
  --audio-scenes 3 --bootstrap 2000
```

**Notebook:** `notebooks/02_CEC2_benchmark_estatistico_causal.ipynb` contém auditoria da estrutura, comandos de piloto/lote, leitura de métricas, espectrogramas e áudios para escuta. Os exemplos são as **primeiras três cenas da seleção aleatória fixa**, não as três que ficaram melhores.

**Para pré-fixar uma lista de cenas em um arquivo:** `--include-ids scene_ids.txt` (um ID por linha). Para ver a seleção sem processar: `--list-only`.

## 4. O que cada método estima

- `das`: alinhamento espacial de fase e soma; o RTF de interesse é estimado a partir das covariâncias disponíveis. **Não é um Delay-and-Sum de steering geométrico conhecido.**
- `mvdr`: estimação multicanal da imagem do alvo a partir da restrição MVDR e da covariância da interferência.
- `mwf`: estimação linear MMSE da imagem binaural do alvo a partir das matrizes de covariância.

Todos produzem **A = alvo estimado** em L/R e **B = mistura de referência atrasada − A**. O segundo não é separado independentemente: ele pode conter componentes do alvo. Isso é uma restrição séria para o controlador por objetos do AAR e deve aparecer na Discussão.

As matrizes são estimadas causalmente: (1) `0.15–1.65 s` supostamente só interferência; (2) `2.20–3.30 s` supostamente mistura; (3) filtros fixados após 3.30 s. Até então, o sistema emite passthrough. **Não se trata de separação cega da fonte desejada**, e a calibração pode falhar quando o alvo começa cedo ou não está ativo na segunda janela. Os `*_target*` e `*_interferer*` só auditam essa premissa após a inferência, sem corrigir filtros.

O CEC2 pode ter múltiplos interferentes, reverberação e cabeça rotativa. Não supor interferente pontual único nem RTF estacionário.

## 5. Causalidade e real-time

- STFT por buffer circular lógico, com janelas completas já recebidas; WOLA causal. N=512, H=128 e 44.1 kHz → atraso interno WOLA `N−H=384` amostras, **mais um bloco FIFO de H=128**: `D_total=N=512` amostras (**11,61 ms**); hop=**2,902 ms**. A versão anterior informava 8,71 ms e não representava adequadamente o momento de disponibilização do bloco.
- `rtf_active = wall time medido dentro de push() / duração de áudio` **por método individual**, após filtros disponíveis; inclui análise, filtragem, síntese e escrita de arrays; exclui leitura WAV, STOI, gráficos, armazenamento, overhead do SO e build das matrizes.
- `p99_active_ms`, `max_active_ms`, `overrun_active_pct` confrontam tempo medido de callback com hop de 2.902 ms. RTF < 1 não garante deadline.
- `calibration_build_ms` é medido em separado; o processador realiza essa computação **sincronamente entre push()** na simulação. Uma aplicação hard-real-time precisa executar a atualização fora da thread de áudio, com swap atômico em boundary. **Nenhuma afirmação de execução sem dropouts em hardware real foi validada**.
- O benchmark de 6 microfones assume disponibilidade centralizada/sincronizada. Em dois aparelhos auditivos distribuídos isso requer comunicação interaural não modelada aqui.

## 6. Resultados e integridade

Os arquivos em `outputs_jaes_benchmark/main/` são:

| Arquivo | Conteúdo |
|---|---|
| `selected_scene_ids.txt` | Identificadores sorteados com seed fixa, antes de pontuações |
| `run_config.json` | Parâmetros, versão Python, plataforma e seed |
| `summary.csv` | **Uma linha por cena×número de microfones×método**, incluindo SI-SDR, SIR, SNR, STOI, ESTOI, ILD/IPD, RTF e deadline |
| `failed.json` | Todas as condições que falharam (não ocultar) |
| `aggregates.csv` | Média/mediana/quartis, IC95% por bootstrap de cenas; IC por cluster de sala se metadados existem |
| `paired_differences.csv` | MVDR−DS, MWF−DS e 6ch−2ch nas **mesmas cenas**, com IC95% |
| `calibration_audit.csv` | Avaliação retrospectiva das hipóteses de calibração |
| `calibration_subgroups.csv` | Todas as cenas; apenas prefixo válido; apenas prefixo inválido |
| `figure_*.png` | Distribuições resumidas com IC95% por cenas |
| `listening_samples/<SCENE>/<2ch\|6ch>/` | Referências, mistura, A/B estimados por método, PNGs e WAVs com ganho comum |

### Como interpretar os intervalos de confiança

- Bootstrap por **cena** preserva a unidade de análise; não trate milhares de blocos ou dois ouvidos como observações independentes.
- Bootstrap por **sala** (se disponível) dá uma análise de sensibilidade à dependência entre cenas de um mesmo ambiente. Falta ainda considerar clustering por falante, se o objetivo for inferência para novas vozes.
- Uma grande fração de cenas com `calibration_audit_pass=False` é **falha da hipótese de configuração**, não autorização para selecionar somente as cenas boas e anunciar desempenho geral. Mostre ambos os subconjuntos, mais o agregado completo.
- `si_sdr_improvement_db` é comparado com o CH1 original, utilizando mesma referência e alinhamento. `stoi_mean`/`estoi_mean` utilizam a imagem reverberante do alvo como proxy, não medida clínica.
- `sir_improvement_db` faz uma decomposição **pós-inferência**: passa as contribuições conhecidas pelo filtro congelado, para identificar interferência residual e supressão do alvo. Essa operação não é usada para construir o filtro.
- A seleção fixa não produz, por si só, representatividade estatística universal do universo de aparelhos auditivos. Especificar população: cenas CEC2 *dev* e critérios do estudo.

## 7. Para a extensão do JAES

Contribuição defensável: caracterizar como erros/latência de estimadores tradicionais repercutem no AAR com medição e síntese acústica controladas. **Não substituir o núcleo da SOBRAC**. Resultados CEC2 são testes adicionais de separação, não prova do dispositivo Tiresias. A integração com a equação de reforço AAR deve **preservar a latência física** dos filtros, que os WAVs desta pasta compensam apenas para escuta. Se qualquer algoritmo causar distorção excessiva ou perder o deadline, reportar isso, sem selecionar somente exemplos favoráveis.

Referências de estrutura de dados:
- https://claritychallenge.org/docs/cec2/data/cec2_data
- https://claritychallenge.org/clarity/recipes/cec2/README.html


## V4 — cenas curtas após calibração

O benchmark V3 descartava cenas quando restavam menos de **2 s** após a janela fixa
de calibração (3,30 s), o atraso WOLA e uma margem de 50 ms. Isso não implica
falha no filtro: é um critério de duração de avaliação. A V4 usa
`--min-score-s 1.0` (configurável, mínimo absoluto de 0,5 s) e registra
`score_duration_s` para cada condição. Trechos curtos tornam STOI/ESTOI
e estimativas de separação mais instáveis; não compare cenas de duração
muito diferente sem explicitar essa limitação. **Não mova automaticamente a
calibração com base no instante verdadeiro de entrada do alvo**: seria uma
informação oracular. O prefixo assumido deve ser auditado usando as referências
apenas após a inferência.

```powershell
python -m pytest -q
python -m jaes_sep.benchmark `
  --cec2-root "F:\Brian\Datasets\CEC2" `
  --out outputs_jaes_benchmark\pilot_v4 `
  --n-scenes 5 --seed 2026 --channels 2,6 `
  --seconds 0 --min-score-s 1.0 --audio-scenes 2 --bootstrap 500
```

Agora os WAVs são exportados para as primeiras duas cenas com avaliação
executada, e não somente para os dois primeiros IDs selecionados (que
poderiam falhar antes da exportação).

**Causalidade ≠ cumprimento de deadline:** saída de cada bloco depende apenas
das amostras recebidas; RTF por método e p99/overrun por bloco são medidas
de replay offline. A calibração de matrizes não integra os tempos por bloco
e ainda precisaria de agendamento apropriado numa aplicação realmente online.
