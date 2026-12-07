# Diagnóstico do efeito causal — atraso, gate e métrica (07/12/2026)

Extensão diagnóstica **somente leitura** do piloto causal congelado. Não reexecuta separadores, não altera a métrica oficial, não muda o controlador/contrato e **não abre o conjunto de teste**. Todo o material parte de `runs/validation-002/` (manifesto `a03c5785…98c3`, revisão de inferência `8541b93`) e de áudio já materializado na RTX.

O objetivo é responder se o `B` negativo vem do caminho direto sem atraso, de sensibilidade do MBSTOI ou de fatores metodológicos. A resposta curta: **o efeito é físico e sobrevive a todos os controles de integridade da métrica; a degradação é a interferência de caminho relativo (comb filtering) criada pela cópia atrasada da própria fonte-alvo, e não uma falha de medição.**

## Escopo e congelamento

- Código novo, sem dependências: `aar_pilot/diagnostics.py` (conversão de atraso, deslocamento, oráculo com gate, decomposição, resposta comb, STOI/LSD auxiliares), `aar_pilot/diagnose.py` (runner RTX), `aar_pilot/complementary.py` (STOI/LSD/espectro local), `aar_pilot/plot_diagnostics.py` (figuras).
- Revisões: `6141520` (primeira submissão, job #29 falhou na importação antes de qualquer cálculo) → `dee923f` (job #30, sucesso). A falha do #29 é preservada no log e não gera resultado.
- RTX: `D:\brian\Python\jaes\brian-causal-aar-validation\dee923f…`, snapshot de `tiresias_aar_benchmark@0cdbfaf` (checkout colaborativo intocado), `pyclarity 0.9.0`.
- Áudio de entrada: `validation-002/scenes/<case>/` (WAVs hasheados em `audio_sha256.json`); nenhum WAV foi copiado para o Git. Os 30 WAVs das 6 cenas de varredura foram copiados para um diretório temporário local apenas para a análise complementar.
- Fechamento aritmético verificado em todas as cenas: `L_gate + L_est = L_residual`, erro máximo **0**.

## Auditoria da métrica efetivamente usada

Caminho oficial: `aar_benchmark.metrics.mbstoi_score` → `clarity.evaluator.mbstoi` **0.9.0** (`mbstoi.py` SHA-256 `b78439d9…a9fe`, `mbstoi_utils.py` `de19b280…6b644`). Auditoria do código instalado:

- Reamostragem para 10 kHz com `scipy.signal.resample`, comprimento `int(L*10000/44100+1)`; remoção de quadros silenciosos guiada pela **referência limpa**; STFT 256/512 a 10 kHz; 15 bandas de terço de oitava a partir de 150 Hz; busca de envelope temporal (EC); melhor ouvido; média.
- **Sem normalização explícita de ganho de saída.** Guarda de razão de norma > 50 dB retorna 0.
- Nenhuma inconsistência exigiu mudança; a implementação foi usada sem modificação e apenas documentada.

Controles de integridade (6 cenas balanceadas de 60°; valores médios):

| Controle | MBSTOI médio | Leitura |
| --- | ---: | --- |
| referência limpa contra si | **1,0000** | métrica íntegra |
| atraso global 768 amostras, sem compensar | 0,6709 | MBSTOI não é invariante a atraso relativo |
| atraso global 768, referência e saída compensadas | **1,0000** | atraso comum é invisível |
| mistura direta com ganho unitário | **0,7733** | **idêntico ao `UNPROC`** (erro 0) |
| eco unitário de alvo `a + 1·a_D` | 0,7906 | cópia atrasada de igual amplitude não prejudica |
| eco ponderado `a + (g_A−1)·a_D` | 0,7066 | **o reforço de +6,7 dB já prejudica sem interferente** |
| alvo + eco + interferente | 0,6281 | combinação com B presente |
| `ORACLE0` recomputado | 0,8939 | fecha com o registro |
| `ORACLE_D` recomputado | 0,6278 | fecha com o registro |

Paridade exata na cena `p090-p091_+060` (registro vs recomputado): `UNPROC` 0,779539, `ORACLE0` 0,912701, `ORACLE_D` 0,617064, `MASK` 0,595712, `AUXIVA` 0,636273 — **erro absoluto máximo 0,0** em cinco condições. Isso elimina erro de reconstrução/composição como explicação.

Ganhos efetivos confirmados em todas as 18 cenas: `g_A = 3,16228` (+10,00 dB, reforço +6,70 dB) e `g_B ≈ 1,05174` (+0,438 dB, reforço −25,72 dB). O interferente é praticamente inalterado; o efeito é do alvo.

## Varredura de atraso (figura 1)

Oráculo perfeito recomposto com atraso nominal `0; 0,5; 1; 2; 3; 4; 5,8; 8; 11,61; 17,415 ms`, convertido explicitamente em amostras inteiras (`0; 22; 44; 88; 132; 176; 256; 353; 512; 768`). Condições idênticas reaproveitadas: `D=0` → `ORACLE0`; `D=768` → `ORACLE_D_768`; `D=512` → `ORACLE_D_512` de `validation-001` (imagens-fonte verificadas por hash).

| nominal (ms) | amostras | Q médio | benefício médio vs UNPROC | faixa |
| ---: | ---: | ---: | ---: | ---: |
| 0,000 | 0 | 0,8939 | **+0,1206** | +0,1060 … +0,1332 |
| 0,498 | 22 | 0,8624 | +0,0891 | +0,0803 … +0,0978 |
| 1,000 | 44 | 0,8584 | +0,0851 | +0,0759 … +0,0903 |
| 1,995 | 88 | 0,8378 | +0,0645 | +0,0544 … +0,0704 |
| 2,993 | 132 | 0,8231 | +0,0498 | +0,0388 … +0,0603 |
| 3,991 | 176 | 0,8146 | +0,0413 | +0,0279 … +0,0504 |
| 5,805 | 256 | 0,7760 | **+0,0027** | −0,0091 … +0,0090 |
| 8,005 | 353 | 0,7405 | **−0,0328** | −0,0444 … −0,0142 |
| 11,610 | 512 | 0,6900 | −0,0833 | −0,1068 … −0,0465 |
| 17,415 | 768 | 0,6278 | −0,1455 | −0,1649 … −0,1090 |

O benefício decresce **monotonicamente** nas três díades e cruza zero perto de **5,5–6 ms (≈240–256 amostras)**. O atraso principal (17,415 ms) está bem dentro da região negativa. Não se assume monotonicidade: a tabela mostra o valor medido; a tendência é consistente, mas local.

## Decomposição com oráculo com gate (figura 2)

`ORACLE-D-GATED` é a separação perfeita habilitada **exatamente nos instantes em que o método real reforçou**; fora disso a saída é a mistura direta. `L_gate = Q(ORACLE-D) − Q(ORACLE-D-GATED)`, `L_est = Q(ORACLE-D-GATED) − Q(PROC)`, `L_residual = Q(ORACLE-D) − Q(PROC)`.

| Método | Q(ORACLE-D) | Q(GATED) | Q(PROC) | L_gate | L_est | L_residual | gate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Máscara STFT | 0,6122 | 0,6122 | 0,5820 | 0,0000 | **+0,0302** | **+0,0302** | 99,71% |
| AuxIVA online | 0,6122 | 0,6358 | 0,6225 | **−0,0236** | **+0,0133** | **−0,0103** | 66,56% |

Leitura:

- **Máscara:** o gate é praticamente total (0,29% de fallback), então `L_gate = 0`. Todo o resíduo é estimador — e é **positivo**: a máscara real supera o oráculo atrasado em 0,03. Ainda assim fica 0,151 abaixo de `UNPROC`, porque a composição atrasada é ruim.
- **AuxIVA:** o fallback cobre **exatamente 33,44%** da cena (prefixo de inicialização, `[0, 88576)` ≈ 2,01 s), idêntico em 18/18. Durante o fallback a saída é a mistura direta; desligar o reforço ali **melhora** o MBSTOI em 0,024 (`L_gate < 0`). O estimador custa 0,013. Resultado líquido: AuxIVA fica a 0,010 do oráculo atrasado.
- Portanto o fallback **não é a causa** do resultado negativo; ele é levemente **protetor**. A causa é o reforço atrasado em si.

## Diagnóstico complementar (figura 3)

STOI por ouvido (`pystoi` 0,4.1) e distância log-espectral (LSD) nas 6 cenas balanceadas de 60°. A implementação de LSD é local e simples (Hann 2048/512), usada como diagnóstico, não como métrica perceptual validada.

| Condição | STOI médio | LSD médio (dB) |
| --- | ---: | ---: |
| UNPROC | 0,7396 | 17,77 |
| ORACLE0 | 0,8684 | 19,76 |
| ORACLE-D (768) | 0,7052 | 20,08 |
| GATED 768 · máscara | 0,7052 | 20,08 |
| GATED 768 · AuxIVA | 0,7084 | 19,43 |
| MASK | 0,6815 | 20,76 |
| AUXIVA | 0,6940 | 19,87 |
| eco de alvo 768 | 0,8134 | 11,65 |
| reforço só de A (768) | 0,7055 | 20,07 |
| reforço só de B (768) | 0,7390 | 17,78 |

O STOI reproduz qualitativamente o MBSTOI: `ORACLE-D` (0,705) abaixo de `UNPROC` (0,740), `ORACLE0` acima. Reforçar só o alvo já derruba o STOI de 0,740 para 0,706; reforçar só o interferente (`g_B−1 = 0,052`) é praticamente neutro (0,739). A resposta comb estacionária oscila entre +1,3 e +10 dB com entalhes profundos, e a LSD cresce monotonicamente com o atraso (7,4 dB a 0,5 ms → 11,6 dB a 17,4 ms). **A concordância objetiva não é validação perceptual.**

## Medido, interpretação física e hipóteses

**Medido neste diagnóstico:** paridade exata da métrica; referência contra si = 1,0; atraso comum compensado = 1,0; mistura unitária = `UNPROC`; cruzamento do benefício do oráculo em ≈5,5–6 ms; `L_gate` negativo para AuxIVA e nulo para a máscara; fechamento `L_gate+L_est=L_residual` com erro 0; fallback AuxIVA = 33,44% fixo; STOI/LSD na mesma direção.

**Interpretação física:** o reforço soma ao direto uma cópia da fonte-alvo atrasada e amplificada (+6,7 dB). Para atrasos de vários milissegundos isso é um filtro comb de ~9 dB de modulação; o MBSTOI, que não é invariante a atraso relativo, penaliza a distorção e o descasamento temporal. Com atraso pequeno a soma é praticamente coerente e o ganho de +10 dB no alvo ajuda; com atraso grande a cópia vira interferência e o ganho se perde.

**Hipótese, não testada aqui:** que reduzir o atraso total para ≤~5,8 ms (≤256 amostras) recupere benefício com um separador real; que um hop menor não degrade a separação; que o padrão se mantenha em mais díades, outras separações, cabeça móvel, sala reverberante ou escuta real; que MBSTOI/STOI prevejam inteligibilidade perceptual. O piloto não estima ICs nem significância e não trata as 18 cenas como independentes.

## Respostas às perguntas de decisão

1. **A degradação persiste após os controles de integridade da métrica?** **Sim.** Referência contra si = 1,0, atraso comum compensado = 1,0, mistura unitária idêntica ao `UNPROC` e paridade exata (erro 0). Ainda assim `ORACLE-D − UNPROC = −0,121` e ambos os métodos ficam abaixo de `UNPROC` (máscara −0,151; AuxIVA −0,110). Não é artefato de métrica nem de reconstrução.
2. **Quanto do resíduo da AuxIVA está ligado ao fallback?** O fallback é **33,44% fixo** (primeiros ≈2,01 s). Ele **melhora** o MBSTOI em 0,024 em relação a reforçar sempre; o estimador custa 0,013; líquido −0,010 vs oráculo atrasado. Ou seja, o fallback **não causa** o resultado negativo — ele o atenua; a causa é a composição atrasada.
3. **Para quais atrasos o oráculo traz benefício?** Positivo até ≈**5,8 ms (256 amostras)** — +0,121 a 0 ms, +0,041 a 4 ms, +0,003 a 5,8 ms — e negativo a partir de ≈**8 ms** (−0,033), piorando até −0,146 a 17,4 ms. Cruzamento em ≈5,5–6 ms.
4. **Há região promissora que justifique separadores de janela menor?** Existe uma faixa positiva estreita, mas o piso atual da pipeline (WOLA 256 + coleta 256 = 512 amostras, mesmo com cálculo zero) já está em **−0,083**. Alcançar ≤256 amostras exige reduzir o hop/frame (p.ex. 128) **e** um separador que funcione nesse hop; é mudança de projeto, não ajuste de análise, e não está garantida.
5. **Experimento mínimo seguinte.** Um piloto dedicado de baixa latência: uma configuração com hop 128 e atraso total ≤256 amostras, nas mesmas 6 cenas balanceadas de 60°, medindo `B` vs `UNPROC` e a varredura de oráculo. Só se o cruzamento se mantiver positivo vale dimensionar um separador de janela menor. Antes disso, não promover à campanha definitiva com a linha do tempo atual.

## Orçamento e execução

| Job | Função | Início → fim | Duração | Saída |
| --- | --- | --- | ---: | --- |
| #29 | 1ª submissão (falha de importação, antes de calcular) | 15:45:02 → 15:45:06 | 4 s | 1 |
| #30 | diagnóstico completo | 15:46:00 → 15:55:42 | **580,5 s** | 0 |

- 130 chamadas MBSTOI, média **4,45 s**/chamada, p95 4,61 s. Decisão de **não estender** às 18 cenas: a extrapolação pedia 441 s e restavam 319 s de margem sob o teto de 900 s. A varredura ficou nas **6 cenas balanceadas de 60°** (3 díades × 2 lados), escolhidas só pela geometria, independentes de desempenho anterior.
- A decomposição com gate e os controles usaram as **18 cenas**. Computação desta extensão ≈ 580 s; orçamento remoto restante respeitado.

## Arquivos e reprodução

- `manifest.json`, `parity.json`, `timing.json`; `controls/`, `gated/`, `sweep/` (JSON por cena); `tables/` (CSV/JSON agregados e complementares).
- Figuras: `figures/fig1_oracle_delay.{png,pdf}`, `fig2_gated.{png,pdf}`, `fig3_spectral.{png,pdf}`.
- RTX (runner): `python aar_pilot/diagnose.py --run <validation-002> --parent <tiresias_aar_benchmark> --output <diagnostic-001> --cache-001 <validation-001> --max-seconds 900`.
- Local (complementar): `python aar_pilot/complementary.py --run runs/validation-002 --audio <tmp-wavs> --output runs/diagnostic-001`.
- Figuras: `python aar_pilot/plot_diagnostics.py --diag runs/diagnostic-001 --run runs/validation-002 --output runs/diagnostic-001/figures --degrees 60`.
- Áudio, EARS, KEMAR e SOFA permanecem fora do Git, na RTX, com hashes em `runs/validation-002/audio_sha256.json`.

## Limitações

- 3 díades; 18 cenas pareadas; sem IC nem significância. A varredura de atraso cobre 6 cenas de 60°.
- O oráculo atrasado não é teto garantido; aqui ele fica abaixo de `UNPROC`, que é o achado.
- A varredura é só do oráculo: não mede separadores reais em outros atrasos (proibido reexecutar separadores).
- MBSTOI/STOI são proxies; LSD é diagnóstico local simples. Nenhuma métrica perceptual validada (ITD/IACC) foi usada.
- A máscara é complementar (`M_B = 1 − M_A`); apenas AuxIVA é independente.
- Sem loopback de hardware, cabeça móvel ou sala; a linha do tempo é a do fluxo de blocos.
