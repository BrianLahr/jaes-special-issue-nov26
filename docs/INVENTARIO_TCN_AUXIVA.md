# Inventário: TCN, AuxIVA e máscara antes da frente de separadores causais (07/12/2026)

Somente leitura. Nenhum notebook foi reexecutado. Os números abaixo vêm de duas fontes, sempre identificadas:

- **[NB]**: o output salvo no próprio notebook (arquivo:célula).
- **[CSV]**: agregação feita por mim sobre os CSVs que o lote salvou. Apenas `groupby/mean`, sem recomputar sinal nem métrica.

Escopo: `mestrado-eesc/notebooks` (branch `research/cec2-pilot-audit-2026-11-24`, HEAD de1d269, com a cópia de trabalho), as saídas na RTX `D:\brian\Python\mestrado-eesc\notebooks\outputs_*` e `F:\...\Mestrado\outputs_ears_mask_iva_JAES.zip`.

## 1. O que existe e o que tem resultado

| Notebook (mestrado-eesc/notebooks) | Outputs salvos no .ipynb | Resultados em disco | Estado |
| --- | --- | --- | --- |
| `EARS_KEMAR_mascaramento_ILD_IPD_causal` | 0 | — | só código |
| `EARS_KEMAR_ICA_AuxIVA_comparacao` | 0 | — | só código |
| `EARS_KEMAR_GRU_binaural_causal` | 0 | — | só código |
| `EARS_KEMAR_TCN_binaural_causal_GPU` (v1) | 0 | — | só código |
| `EARS_KEMAR_TCN_binaural_causal_GPU_v2` | **sim** (cópia de trabalho modificada, não commitada) | checkpoint `ears_kemar_tcn_causal_best.pt` na RTX | **5 cenas** avaliadas |
| `EARS_KEMAR_mask_AuxIVA_benchmark_JAES` (v1) | 0 | `outputs_ears_mask_iva_JAES.zip` (01/12, 19:32) | 72 cenas, **31 falhas** |
| `EARS_KEMAR_mask_AuxIVA_benchmark_JAES_v2` | 0 | RTX `outputs_ears_mask_iva_JAES_v2/` (01/12, 23:17) | 72 cenas, 0 falhas |
| `EARS_KEMAR_separator_only_mask_AuxIVA_TCN_v1` | 0 | RTX `outputs_ears_separator_only_v1/`: só `scene_plan.csv` e `input_audio_manifest.csv` | **nunca produziu métricas**; a TCN nunca foi avaliada nas 72 cenas |
| `Online_AuxIVA_causal_CEC2` | 0 | `mestrado-eesc/online_auxiva_cec2_results.csv` (30 cenas) | resultado em CSV |

Proveniência: os hashes de notebook gravados nos manifestos não batem com as cópias locais:

- v1: manifesto `d70c27c3…`, arquivo local `90b9dff8…`.
- v2: manifesto `561c6b4f…`, arquivo local `614f92c7…`.

O código lido aqui pode, portanto, diferir do que foi executado. As versões executadas provavelmente estão na RTX, mas não as conferi.

## 2. Ficha por modelo

| | Máscara ILD/IPD | AuxIVA "congelada" (notebooks) | AuxIVA online CEC2 | GRU | TCN v2 |
| --- | --- | --- | --- | --- | --- |
| Arquitetura | Máscara T-F soft: distância a protótipos ILD/IPD das HRIRs, sigmoide, suavização 0,5, piso 0,03 | IVA Laplace, 20 iterações IP, **ajustada nos 2 s iniciais da mistura e congelada** | IVA com covariâncias recursivas (Ono 2011; Taniguchi 2014), protótipo didático | GRU unidirecional, máscaras complexas L/R | TCN causal no domínio STFT com operador espacial complexo; 645 512 parâmetros; campo receptivo de 125 quadros [NB v2:9] |
| Causalidade | Por bloco, sem futuro | Inferência por bloco, mas o ajuste usa 2 s de prefixo, fora do callback | Online, sem futuro | Por bloco | Por bloco; testes de perturbação e de equivalência batch/stream OK [NB v2:15] |
| Entrada | Mistura L/R e **HRIRs conhecidas** ±30° | Mistura L/R | 2 mics CEC2 `CH1` | Mistura STFT L/R | Mistura STFT L/R, com features IPD/ILD |
| Saída / alvo | 2 imagens complementares (M_B = 1 − M_A) | 2 imagens por re-projeção A = W⁻¹ | 2 componentes | Imagens A (+30°) e B (−30°) | ya e **B = x − ya** (resíduo) [NB v2:9] |
| Perda / treino | — | — | — | Supervisionada em falantes p003–p087 | Espectral, 60 épocas (best na 46), val loss 0,00805 [NB v2:11, v2:13] |
| Dados | EARS + KEMAR ±30° | EARS + KEMAR ±30° | CEC2 | EARS (85/10/12 falantes) + KEMAR ±30° | 13 680/1609/1926 arquivos treino/val/teste [NB v2:7] |
| Identidade A/B | Fixada pelos templates | v1: lateralidade L/R da matriz A (falha se < 1 dB). v2: custo contra os protótipos HRIR ±30° | **Oracular**: permutação escolhida pela SI-SDR contra as referências limpas | Por lado (+30° = A) | Por lado (+30° = A) |
| Latência | N agendado: 5,8 / 11,6 / 23,2 ms (N = 256/512/1024) | idem | N = 512, H = 128 a 16 kHz | 512/256 | Mínimo agendado de 512 amostras = 11,61 ms [NB v2:15] |
| Métrica | SI-SDR alinhado (atraso removido) + AAR com LS-SIR/STOI | idem | SI-SDR e STOI alinhados | SI-SDR alinhado | **SI-SDR alinhado** pelo DELAY, excluindo os 2 s iniciais; nenhum AAR |
| Direto atrasado artificialmente? | Não. Na AAR o objeto entra no relógio agendado N e o direto em 0 (honesto) | Não (idem) | Não há AAR | Não há AAR | Não há AAR: a latência some da métrica pelo alinhamento |

## 3. Números exatos

### 3.1 TCN v2 × AuxIVA congelada, 5 cenas, 512/256

Fonte: `EARS_KEMAR_TCN_binaural_causal_GPU_v2.ipynb`.

ΔSI-SDR médio por cena [NB v2:25]:

| Cena | AuxIVA | TCN |
| --- | ---: | ---: |
| p001/p002 | 15,99 | 24,34 |
| p101/p105 | 20,25 | 18,70 |
| p102/p099 | **4,12** | 22,33 |
| p103/p104 | 23,59 | 22,01 |
| p107/p098 | 19,89 | 22,67 |

Mediana, mín e máx sobre 20 canais [NB v2:25]:

- AuxIVA: 18,44 (1,31 a 26,66).
- TCN: 21,92 (16,17 a 27,90).

STOI de saída × entrada, média por cena [NB v2:22]:

- AuxIVA: 0,858 / 0,766 / 0,843 / 0,912 / 0,952.
- TCN: 0,862 / 0,746 / 0,945 / 0,905 / 0,960.
- Entrada: 0,695 / 0,586 / 0,699 / 0,686 / 0,683.

Falha da AuxIVA em p102/p099 [NB v2:32]:

- Rótulo original +4,12 dB; ordem invertida (diagnóstico oracular) −17,70 dB. Não é troca de identidade, é separação ruim.
- A fonte B tem +2,53 dB de energia no prefixo de calibração em relação à continuação.

Tempo por bloco, p99 [NB v2:20]:

- TCN: 4,4 a 9,8 ms.
- AuxIVA: 0,08 a 0,10 ms.
- Overrun da TCN: 0,29 a 2,51 %. O máximo de 18,4 ms passa do prazo de 5,8 ms.

Leitura da época [NB v2:23, v2:30]: a TCN parece melhor na mediana e não colapsa em p102/p099. Mas são **5 cenas**, e a seção 4 explica por que essa vantagem não é transferível.

### 3.2 Máscara × AuxIVA congelada, 72 cenas, 12 locutores

Fonte: [CSV] `outputs_ears_mask_iva_JAES_v2/`. As linhas "contraste" e "AAR LS-SIR" vêm dos CSVs-resumo salvos pelo próprio notebook.

| N/H | ΔSI-SDR máscara | ΔSI-SDR AuxIVA | Contraste AuxIVA − máscara (IC95 bootstrap por locutor) | Canais AuxIVA com ΔSI-SDR < 0 |
| --- | ---: | ---: | --- | ---: |
| 256/128 | 8,76 | 10,93 | +2,17 (−8,12 a +8,52) | 19,1 % |
| 512/256 | 9,25 | 11,00 | +1,75 (−10,66 a +9,83) | 18,1 % |
| 1024/512 | 9,38 | 8,60 | −0,79 (−13,43 a +7,91) | 19,1 % |

- Retenção do alvo por LS [CSV]: máscara −1,6 a −1,7 dB; AuxIVA −0,4 a −0,6 dB.
- AuxIVA, auditoria de atribuição [CSV `auxiva_assignment_audit.csv`]: a troca post-hoc seria preferida em 2 dos 216 ajustes; "alguma fonte degradada" em 46 dos 216.

**A mesma rodada em composição AAR.** STOI monaural contra a fala-alvo limpa, yaw 0, sem atraso extra, média sobre as cenas [CSV]:

| N | Direto | Oráculo alinhado (D = 0) | Oráculo atrasado (D = N) | Máscara | AuxIVA |
| --- | ---: | ---: | ---: | ---: | ---: |
| 256 (5,8 ms) | 0,744 | 0,850 | 0,778 | 0,740 | 0,753 |
| 512 (11,6 ms) | 0,744 | 0,850 | 0,718 | 0,695 | 0,693 |
| 1024 (23,2 ms) | 0,744 | 0,850 | 0,629 | 0,625 | 0,601 |

AAR em LS-SIR, ganho sobre o direto, IC95 [NB-resumo `aar_paired_contrasts.csv`]:

- AuxIVA: +0,36 / +0,15 / +0,12 dB.
- Máscara: −0,04 / +0,12 / +0,00 dB.
- Todos os intervalos cruzam zero.

**v1** (`outputs_ears_mask_iva_JAES.zip`) [CSV]:

- 31 de 216 ajustes de AuxIVA falharam com "identity ambiguous" (6 / 11 / 14 em 256 / 512 / 1024).
- A célula de resumo exige `fail.empty`, então **nenhum resumo válido foi gerado**.
- Sobre os casos sobreviventes, a AuxIVA tem ΔSI-SDR médio de 13,5 / 15,3 / 14,8 dB contra 8,9 / 9,4 / 9,5 da máscara. Isso é viés de sobrevivência: as cenas difíceis saíram da média.

### 3.3 AuxIVA online no CEC2, 30 cenas

Fonte: [CSV] `mestrado-eesc/online_auxiva_cec2_results.csv`.

- ΔSI-SDR do alvo: média −1,30 dB, mediana −1,07 (−6,17 a +2,80).
- ΔSTOI: média −0,039 (−0,210 a +0,079).
- p95 do bloco: 1,38 ms. 1 deadline perdido em 30 cenas.
- Permutação oracular (1,0) escolhida em 10 de 30 cenas. Mesmo **com identidade de oráculo**, a média piora a entrada.

### 3.4 Afirmações anteriores sem fonte arquivada

- README:26 e EVIDENCE:8 dizem que o diagnóstico da TCN nas vozes do João (±30°) foi positivo. É uma saída de sessão, sem arquivo nem manifesto. Não verificável aqui.
- O HANDOFF diz que a rede causal inicial (GRU) não superou a AuxIVA. Não há output nem CSV da GRU. Não verificável.

## 4. Por que a AuxIVA e a TCN pareciam melhores na época

1. **Métrica alinhada, não AAR.** ΔSI-SDR, SDR e STOI de objeto foram medidos com a estimativa deslocada pelo atraso do separador (TCN v2:20/22; benchmark v1/v2: `measure`, `out[D+start:…]`). A latência, que é o custo central do AAR, some da métrica. Quando a mesma rodada v2 compõe o AAR no relógio agendado, nenhum separador passa do direto em STOI além de +0,009, e em 11,6 ms todos (inclusive o oráculo) ficam abaixo do direto (tabela 3.2). É o mesmo pente/atraso que o diagnostic-006 vai mapear.
2. **A AuxIVA dos notebooks não é online.** Os filtros foram ajustados nos 2 s iniciais da própria cena de teste e congelados. A cena é estática (anecoica, ±30° fixos, sem cabeça móvel), então a matriz do prefixo continua exata até o fim. É o melhor caso possível para um método congelado. A versão online no CEC2 dá −1,30 dB de média (3.3), e o motor online do pipeline atual dá B < 0 (diagnostic-003 a 005).
3. **A identidade foi resolvida com informação privilegiada ou descartada.** v1: ambiguidade vira falha e a cena sai da média (31/216, viés de sobrevivência). v2: atribuição por protótipos das HRIRs da geometria conhecida. CEC2 online: permutação escolhida pela referência limpa. Nenhuma dessas versões enfrentou a deriva de permutação vista em 005.
4. **B = mistura − A na TCN.** A soma reconstrói a mistura por construção, então só A é realmente estimada, e B herda o erro. Isso viola o contrato de estimativas independentes do avaliador oficial (`independent_binaural_source_estimates`). A máscara complementar (M_B = 1 − M_A) tem o mesmo problema.
5. **O teste da TCN não é cego.** Os hiperparâmetros foram escolhidos depois de pilotos nas cenas reservadas [NB v2:30, separator_only:0]. O mesmo KEMAR e os mesmos ±30° aparecem em treino, validação e teste, então a rede pode ter aprendido a matriz espacial dessa geometria [NB v2:23].
6. **Amostra minúscula para a TCN.** 1 cena principal e mais 4 (20 canais correlacionados). A avaliação nas 72 cenas (`separator_only_v1`) nunca rodou. A única diferença robusta nessas 5 cenas (p102/p099) é uma falha de calibração da AuxIVA, não uma virtude da TCN.
7. **Geometria fácil e fixa.** ±30° simétrico, anecoico, uma HRTF. A máscara e a v2 da AuxIVA conhecem os protótipos. Nada disso cobre os 20°/60°/120°, o alvo frontal e a cabeça móvel do pipeline atual.
8. **Latência e tempo real otimistas.** A TCN tem mínimo de 11,61 ms agendados (acima do orçamento de ~5 ms que o diagnostic-001 sugere) e overrun de até 2,5 % por bloco. A AuxIVA tem um ajuste de 250 a 290 ms na GPU antes do primeiro bloco.
9. **ICs largos.** Mesmo nas 72 cenas, o contraste AuxIVA − máscara tem IC95 de cerca de ±10 dB em todas as FFTs, ou seja, sem diferença demonstrada.

## 5. Consequência para a frente atual

- O que sobrevive dos notebooks: (i) a máscara é estável (0 % de canais negativos, 0 falhas); (ii) em AAR honesto, já em 01/12 o oráculo atrasado caía abaixo do direto a partir de 11,6 ms, coerente com o diagnostic-001 e com a hipótese H8 do 006.
- A TCN só entra no artigo se cumprir o contrato: estimativas A e B independentes, teste cego em díades novas, a geometria do pipeline comum, latência ≤ D_max e MBSTOI no pipeline. Até lá, é trabalho futuro (MAPA_DA_PESQUISA §5).
- Não citar 11,00 ou 21,92 dB de ΔSI-SDR como desempenho de separador para AAR sem as ressalvas 1 a 4.
