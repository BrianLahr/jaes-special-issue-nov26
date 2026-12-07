# Piloto causal AAR — validação exploratória (07/12/2026)

Este diretório contém a execução principal do piloto aprovado: comparar máscara STFT causal e AuxIVA online na composição AAR do contrato conjunto, com o **caminho direto sem atraso** e o atraso nativo das estimativas preservado. É validação exploratória, não campanha confirmatória.

## Congelamento e escopo

- Repositório: `BrianLahr/jaes-separators-aar-pilot`, branch `exp/jaes-causal-aar-validation`, revisão de inferência **`8541b93`** (`8541b9323ef9fbfe58e5920ff59439d1ebdda5ef`).
- Contrato conjunto: `joaocolombari/tiresias_aar_benchmark@0cdbfaf305e0d9fc6721c77fc1a788580282ec35`, submódulo `6bb203402e5c31f2d05fa5af57a40fbe706b98de`. O checkout colaborativo não foi alterado.
- Motores: hashes recuperados em `provenance/rtx-20261203/`; `jaes_causal_separators.py` = `53FE89D1…F0878`, idêntico ao `implementation_sha256` do `result.json` RTX.
- Dados: EARS regular read speech + KEMAR `KEMAR_s.sofa` (`aa9cf943…6cd`), anecoico estático, 1,7 m, 0° de elevação, 44,1 kHz, FFT/hop 512/256.
- Split: somente `validation`. Manifesto congelado `manifest.json` (SHA-256 `a03c5785…98c3`), 3 díades disjuntas de falantes, 3 separações (20/60/120°) × 2 lados = **18 cenas pareadas**. Nenhum falante do teste foi aberto.
- Entrada congelada anterior: `validation-001` (SHA-256 `642fb55b…612A`), usada apenas para recuperar estimativas e evitar reexecutar a separação. A composição e o MBSTOI foram recalculados em `validation-002`.

## Linha do tempo de entrega (medida)

| Componente | Amostras | ms a 44,1 kHz |
| --- | ---: | ---: |
| Deslocamento de reconstrução WOLA | 256 | 5,805 |
| Coleta do bloco antes da emissão | 256 | 5,805 |
| Hop reservado ao cálculo | 256 | 5,805 |
| **Atraso total de entrega** | **768** | **17,415** |

- Prazo por bloco = 256 amostras = **5,805 ms**. Blocos medidos: p50 ≤ 0,214 ms, p95 ≤ 0,752 ms, p99 ≤ 0,941 ms, máximo **3,394 ms**; **0 overruns** em 18 cenas × 2 métodos.
- Primeiro reforço: máscara em **17,415 ms**; AuxIVA em **2,0085 s** (decisão única após 2 s arredondados ao hop, sem nova tentativa).
- Fallback para o caminho direto: máscara **0,29%** do intervalo; AuxIVA **33,44%** (o prefixo de inicialização). O fallback aparece na saída entregue e é pontuado integralmente.

## Resultado principal

`B = Q(PROC) − Q(UNPROC)`, `L_delay = Q(ORACLE0) − Q(ORACLE_D)`, `L_residual = Q(ORACLE_D) − Q(PROC)`. `Q` é MBSTOI no intervalo completo da fonte A, com o direto sem atraso. O fechamento `B + L_delay + L_residual = Q(ORACLE0) − Q(UNPROC)` foi verificado por cena em ambos os métodos; erro máximo observado: **0**. Os dois métodos tiveram atraso de 768 amostras e linha do tempo idêntica em todas as cenas; por isso o `ORACLE_D_768` é compartilhado, conforme a regra que só permite compartilhar oráculos atrasados com atrasos e linhas do tempo provados idênticos.

Médias por separação (3 díades × 2 lados = 6 cenas por ponto):

| Método | Sep. | B | L_delay | L_residual |
| --- | ---: | ---: | ---: | ---: |
| AuxIVA online | 20° | −0,0829 | 0,2597 | −0,0015 |
| AuxIVA online | 60° | −0,1300 | 0,2661 | −0,0155 |
| AuxIVA online | 120° | −0,1177 | 0,2647 | −0,0140 |
| Máscara STFT | 20° | −0,1304 | 0,2597 | 0,0461 |
| Máscara STFT | 60° | −0,1666 | 0,2661 | 0,0212 |
| Máscara STFT | 120° | −0,1551 | 0,2647 | 0,0235 |

Resumo por método (18 cenas):

| Método | B médio | faixa de B | L_delay médio | L_residual médio | B > 0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| AuxIVA online | **−0,1102** | −0,1532 … −0,0741 | 0,2635 | −0,0103 | 0/18 |
| Máscara STFT | **−0,1507** | −0,1876 … −0,1108 | 0,2635 | +0,0302 | 0/18 |

Médias absolutas: `UNPROC` 0,733; `ORACLE0` 0,876; `ORACLE_D` 0,612; AuxIVA 0,623; máscara 0,582. `ORACLE0 − UNPROC = +0,143`; `ORACLE_D − UNPROC = −0,1205`.

**Leitura:** com o direto sem atraso, o próprio oráculo atrasado fica abaixo da mistura não processada. Nenhum dos dois separadores supera `UNPROC` em nenhuma das 36 comparações método–cena. O termo dominante é `L_delay` (0,221 … 0,296), não a qualidade de separação. AuxIVA fica próxima do teto do oráculo atrasado (`L_residual ≈ 0`); a máscara fica um pouco abaixo desse teto.

### Sensibilidade ao hop de cálculo (dados já congelados)

A captura `validation-001` usou a mesma composição causal, mas sem reservar o hop de cálculo: atraso de **512 amostras = 11,610 ms**. Ela não é o resultado principal e não foi reexecutada; serve para verificar se o sinal depende do hop reservado.

| Atraso de entrega | B AuxIVA | B máscara | L_delay | ORACLE_D − UNPROC | B > 0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 512 (sem hop de cálculo) | −0,075 | −0,105 | 0,203 | −0,060 | 0/36 |
| 768 (principal) | −0,110 | −0,151 | 0,264 | −0,121 | 0/36 |

O sinal negativo e a ordem entre métodos se mantêm. O hop reservado amplia a penalidade, mas não a cria: **mesmo o piso de 512 amostras já fica abaixo do não processado**. Portanto, apenas eliminar o hop de cálculo não resolve; é preciso reduzir o atraso algorítmico ou mudar o alinhamento/composição. Artefatos em `sensitivity-512/`.

## Diagnóstico da separação (alinhada, não é o desfecho principal)

| Método | ΔSI-SDR L | ΔSI-SDR R | retenção A | vazamento A | ILD RMSE | IPD RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AuxIVA online | +10,16 dB | +9,37 dB | −0,98 dB | 24,28 dB | 1,48 dB | 13,09° |
| Máscara STFT | +6,80 dB | +6,92 dB | −3,05 dB | 10,69 dB | 2,63 dB | 22,48° |

- Identidade A/B: AuxIVA **18/18 disponível** e **18/18 correta** na auditoria pós-hoc; máscara 18/18 pela ordem fixa de template. Uma cena AuxIVA (60°, `p094-p095_-060`) teve uma troca de sinal em janela de 1 s, sem troca global.
- Os separadores, portanto, separam bem na comparação alinhada. O sinal negativo de `B` vem da composição causal, não de falha grosseira de separação.

## Controle legado alinhado (apenas diagnóstico)

Na primeira cena (`p090-p091_-020`), o diagnóstico que atrasa também o direto e as referências (composição alinhada) inverte o sinal:

| Condição | Máscara | AuxIVA |
| --- | ---: | ---: |
| B alinhado (legado) | +0,0451 | +0,1074 |
| B causal (principal) | −0,1351 | −0,0905 |

Esse contraste não é resultado principal e não deve ser misturado à tabela causal. Ele mostra que o custo é do atraso relativo entre direto e estimativa, não do separador isolado.

## O que foi medido e o que permanece hipótese

**Medido neste piloto:** atraso de entrega de 768 amostras; 0 overruns no prazo de 5,805 ms; B negativo em 36/36 comparações; L_delay ≈ 0,264; B também negativo no piso de 512 amostras (0/36, L_delay ≈ 0,203); identidade AuxIVA 18/18; separação alinhada positiva; reversão de sinal no controle alinhado de uma cena.

**Hipótese, não testada aqui:** que reduzir o atraso, alinhar o direto ou mudar a composição aditiva recupere o benefício; que o padrão se mantenha em mais díades, outras separações, cabeça móvel, sala reverberante ou escuta real; que MBSTOI preveja benefício perceptual. O piloto não estima ICs populacionais, não faz testes de significância e não trata as 18 cenas como independentes.

## Limitações

- 3 díades (6 falantes), 18 cenas pareadas; unidade de análise é a díade. Sem ICs, sem significância, sem generalização populacional.
- Uma única cena tem o diagnóstico alinhado; ele não é uma curva nem um resultado confirmatório.
- MBSTOI é proxy de inteligibilidade; ITD e IACC não foram usados (implementações não validadas). ILD/IPD vêm das métricas do contrato.
- A máscara é complementar (`M_B = 1 − M_A`) e permanece rotulada como tal; apenas AuxIVA é independente.
- O oráculo atrasado não é teto garantido; aqui ele ficou abaixo de `UNPROC`, o que é justamente o achado.
- Sem loopback de hardware, sem cabeça móvel, sem sala; a linha do tempo é a do fluxo de blocos, não uma medição eletroacústica ponta a ponta.
- O piloto não abre o conjunto de teste e não deve ser promovido a campanha confirmatória sem decisão metodológica.

## Recomendação para a campanha definitiva

Não executar a campanha definitiva com esta composição e esta linha do tempo como estão. O efeito medido é grande e de sinal contrário: o atraso relativo de 17,4 ms consome o ganho de separação e coloca o sistema abaixo do não processado. Antes de dimensionar a campanha, é necessário decidir explicitamente uma das rotas:

1. **Reduzir o atraso algorítmico** (FFT/hop menores), não apenas sobrepor o cálculo: o piso de 512 amostras já produziu B negativo em 36/36. Repetir este piloto após a mudança; é mudança de projeto, não ajuste de análise.
2. **Alinhar o caminho direto** à estimativa (composição legada) e assumir que o AAR deixa de ser "direto sem atraso"; exige aprovação metodológica conjunta.
3. **Mudar a composição** para não somar uma cópia atrasada coerente ao direto sem atraso; também é mudança de contrato.
4. **Assumir o efeito causal negativo como desfecho científico** e dimensionar a campanha para quantificar `L_delay` e a diferença entre métodos, incluindo o controle alinhado como diagnóstico.

O piloto sustenta o dimensionamento (efeito de atraso grande; contraste entre métodos pequeno), mas não autoriza, sozinho, uma alegação de robustez nem a escolha do separador.

## Orçamento e execução

| Job | Função | Início → fim | Duração | Saída |
| --- | --- | --- | ---: | ---: |
| #25 | célula completa (1 cena) | 14:47:22 → 14:48:16 | 54 s | 0 |
| #26 | grade das 18 cenas | 14:48:40 → 14:55:32 | 412 s | 0 |
| #27 | retiming (falha de checagem de hash) | 14:59:07 → 14:59:17 | 10 s | 1 |
| #28 | retiming definitivo | 15:01:30 → 15:06:17 | 287 s | 0 |

Computação científica total ≈ **763 s (12,7 min)** de um orçamento de 30 min; espera de fila ≤ 1 s em todos os jobs. A falha do #27 foi uma checagem de proveniência (o WAV reescrito difere apenas no cabeçalho), não um resultado científico; a saída foi preservada em `validation-002-aborted` na RTX e o código passou a reutilizar os WAVs byte a byte.

## Arquivos e reprodução

- `manifest.json`: manifesto congelado; `records/*.json`: resultados brutos por cena; `scenes/*/*/timeline.json`: traço completo de blocos; `audio_sha256.json`: hashes dos WAVs mantidos na RTX.
- `contrastes.csv`: B/L_delay/L_residual por cena e método; `resumo_diades.csv`, `resumo_separacoes.csv`, `condicional_identidade_correta.csv`; `completude.json`.
- `fig1_contrastes.{png,pdf}`, `fig2_identidade.{png,pdf}`, `fig3_separacao_e_aar.{png,pdf}`: geradas por `python aar_pilot/report.py runs/validation-002 --dyads 3`.
- `logs/`: logs dos jobs, metadados da fila e manifesto da execução anterior.
- Áudio e dados EARS/KEMAR/SOFA permanecem fora do Git, na RTX, com hashes em `audio_sha256.json`.
