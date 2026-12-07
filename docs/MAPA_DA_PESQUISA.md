# Mapa da pesquisa: de onde viemos, onde estamos e para onde vamos

*07/12/2026. Escrito para não nos perdermos no caminho até a submissão ao JAES (Special Issue "Audio for Extended Reality"). O registro do que cada afirmação sustenta continua em [EVIDENCE.md](EVIDENCE.md), e a proveniência em [PROVENANCE.md](../PROVENANCE.md). Aqui está o raciocínio que liga as peças.*

## 1. A pergunta que organiza tudo

Comecemos com um quebra-cabeça. Pegue a voz da pessoa que você quer ouvir, separe-a **perfeitamente** e some ao que já chega ao ouvido, 10 dB mais forte. A inteligibilidade estimada deveria subir, certo? Afinal, só acrescentamos mais do sinal que queremos.

Pois bem: com o reforço chegando 17,4 ms depois do som direto, ela **cai** (oráculo perfeito: B = −0,121 em MBSTOI). Com 2,18 ms, ela sobe (+0,081). Algo no tempo transforma "mais sinal" em "pior sinal". Quase tudo o que fizemos nesta frente é uma tentativa de entender, medir e contornar esse fato.

Para entendê-lo, precisamos primeiro dizer com precisão do que estamos falando.

## 2. Os termos, antes de usá-los

- **AAR (realidade auditiva aumentada).** O ouvinte já recebe a cena acústica direta, x = x_A + x_B (a voz alvo A e a concorrente B, cada uma convolvida com a HRIR do ouvido). O sistema não substitui essa cena: ele **acrescenta** um reforço.
- **O modelo de sinal** (acordado com o João, e corrigido em 03/12 para não duplicar fontes no ganho unitário):

  y_e[n] = x_e[n] + Σ_j (g_j − 1) · ŝ_j,e[n − D]

  Aqui g_j é o ganho linear de atenção (gaussiana em dB, máximo +10 dB, então g_A − 1 = 2,162), ŝ_j,e é a estimativa da fonte j e D é o atraso com que ela fica disponível. Se g = 1, y = x: sem reforço, nada muda.
- **Causal.** O separador só usa amostras passadas. Num sistema por blocos com FFT de N pontos e hop H = N/2, o reforço chega D = 3H depois do som direto: um hop de janela WOLA, um de coleta e um reservado para o cálculo. 512/256 dá D = 768 amostras (17,4 ms); 128/64 dá 192 (4,35 ms); 64/32 dá 96 (2,18 ms).
- **As condições de referência.** UNPROC é a cena sem reforço. ORACLE0 é o reforço perfeito e sem atraso, um ideal fisicamente impossível. ORACLE_D é o reforço perfeito com o atraso D, o melhor que um sistema causal poderia fazer. PROC é o separador real.
- **A métrica.** MBSTOI, uma **predição** de inteligibilidade binaural, não uma medida de inteligibilidade. Uma predição é a representação de um fenômeno, não o próprio fenômeno, e vale a pena não confundir os dois. O benefício é B = Q(PROC) − Q(UNPROC). Ele se decompõe exatamente: ORACLE0 − UNPROC = B + L_delay + L_res, com L_delay = ORACLE0 − ORACLE_D e L_res = ORACLE_D − PROC. Para a AuxIVA, L_res = L_gate + L_est: o que se perde por não reforçar durante a calibração, mais o que se perde por estimar mal.

## 3. A física do quebra-cabeça: um filtro pente

Olhe só o alvo no oráculo. Com ŝ_A = x_A, o caminho do alvo é

  y_A(t) = x_A(t) + c · x_A(t − D),  com c = g_A − 1.

Isso é um sistema linear e invariante no tempo (LTI). Como todo LTI, ele conserva frequência: não cria componentes novas, só muda amplitude e fase de cada uma. A resposta em frequência é

  H(f) = 1 + c · e^(−i2πfD).

O módulo oscila entre |1 − c| e 1 + c, com período 1/D em frequência: um **filtro pente**. Em 17,4 ms os vales se repetem a cada 57 Hz; em 2,18 ms, a cada 459 Hz. A profundidade da ondulação, 20·log10[(1 + c)/|1 − c|], depende só de c:

| λ (escala do reforço) | c = 2,162 λ | ondulação do pente | atenuação equivalente do direto |
| ---: | ---: | ---: | ---: |
| 0,5 | 1,08 | **28,2 dB** | −6,0 dB |
| 1 | 2,16 | 8,7 dB | 0 dB |
| 1,5 | 3,24 | 5,5 dB | 3,5 dB |
| 2 | 4,32 | 4,1 dB | 6,0 dB |
| 4 | 8,65 | 2,0 dB | 12,0 dB |
| ∞ | ∞ | 0 dB | só reforço |

Três consequências saem diretamente desta tabela, e elas explicam o que medimos:

1. **O vale de λ = 0,5.** Com c ≈ 1, os vales do pente quase zeram o alvo em várias frequências. Por isso λ = 0,5 foi negativo em todas as latências testadas, até em 2 ms (diagnostic-002).
2. **Por que aumentar λ ajuda.** Quando c ≫ 1, H(f) ≈ c · e^(−i2πfD): módulo quase constante e fase quase linear. Fase linear não distorce, só atrasa. O pente vira uma **linha de atraso**. Aumentar λ, ou, o que dá no mesmo, atenuar o som direto por 1/λ, troca distorção espectral por um simples atraso.
3. **Por que λ é "isolamento".** O MBSTOI é invariante a escala (controle C2: ΔQ = 0 exato para c·y). Então multiplicar o reforço por λ equivale a dividir o caminho direto por λ. **Ressalva importante:** a leitura correta é "atenuação equivalente, plana e de banda larga, do caminho direto". Oclusão, isolamento passivo ou ANC reais dependem da frequência, e a equivalência com dispositivos XR não foi testada (errata de 003/004).

Duas observações de domínio de validade, porque é aí que costumamos nos enganar:

- **Isso é exato só para o oráculo.** Um separador real não é LTI: o ganho e os filtros adaptativos variam no tempo, e a estimativa contém vazamento e distorção. O pente continua sendo a explicação do comportamento médio, não a descrição completa.
- **A métrica também "sente" o atraso puro.** O MBSTOI compara envelopes em quadros de ~25,6 ms contra uma referência sem atraso. Em 17,4 ms, o próprio oráculo **só com reforço** (nenhum pente, só atraso) dá −0,069. Uma parte da perda em 17,4 ms é, portanto, desalinhamento com a referência, e não necessariamente perda de inteligibilidade para uma pessoa. Em 2 a 4 ms esse efeito é pequeno. Precisamos dizer isso no artigo.

## 4. De onde viemos (antes desta frente)

- **SOBRAC 2026** (Carlet, Lahr et al.): benchmark de AAR guiada pela orientação da cabeça na plataforma Tiresias. IMU/BLE, BRIRs medidas, largura σ da atenção, atraso de controle, vazamento e atraso da estimativa. A conclusão que nos trouxe até aqui: o atraso de **controle** é tolerado (80 ms → ≤ 1,35 dB de TIR), mas o atraso da **estimativa** não: 20 ms já excedia o critério de STOI, mesmo com separação ideal. O artigo terminava pedindo testes com atrasos de separador abaixo de 20 ms.
- **Plano JAES** (`tiresias_aar_benchmark`, branch `codex/jaes-work`, `docs/jaes/RESEARCH_PLAN.md`): o João é dono do pipeline comum (cenas EARS + MMHR-HRIR, oráculos, atenção, métricas). O plano tem quatro perguntas:
  1. Existe uma política simples de σ dependente da geometria? Resposta analítica: σ ≈ 0,4·Δ até 120°, depois corrigida.
  2. Qual é a superfície de tolerância a atraso e vazamento?
  3. **Onde os separadores reais caem nessa superfície?**
  4. Quanta perda residual vem de supressão do alvo, distorção e erro espacial?
  
  As duas contribuições declaradas são o envelope espacial e a comparação entre falhas controladas e separadores reais. O contrato de integração (`BRIAN_HANDOFF.md`) exige duas estimativas binaurais **independentes** (não B = mistura − A), atraso nativo preservado e identidade A/B reportada.
- **Sua frente** é a pergunta 3, e parte da 4: os separadores reais (máscara espacial ILD/IPD e AuxIVA online; a TCN fica pendente), causais, dentro do pipeline comum.
- **Piloto causal de 07/12** (`validation-002`, antes de eu assumir): 3 díades e 18 cenas, com o direto sem atraso e D = 768. B foi negativo em 36/36 comparações (AuxIVA −0,110, máscara −0,151), com 0 overruns. A AuxIVA acertou a identidade em 18/18.
- **diagnostic-001**: a métrica está íntegra. A perda persiste com o oráculo (ORACLE_D − UNPROC = −0,121), e o benefício do oráculo cruza zero entre 5,5 e 6 ms. O fallback da AuxIVA (33%, os primeiros 2 s) **protege** em vez de causar a perda.
- **diagnostic-002**: grade λ × atraso com o oráculo. É o resultado que você lembrava, "λ maior amplia a faixa de atrasos úteis". O efeito não é monotônico em λ (o vale de 0,5).

## 5. O que fizemos juntos (07/12)

| Etapa | O que foi feito | O que aprendemos |
| --- | --- | --- |
| Baixa latência (`3c00e54`) | FFT/hop parametrizados; constantes reescaladas no tempo; HRTF por DTFT amostrada; política de prazo drop/keep | Dá para descer a 2,18 ms sem mudar o algoritmo |
| 128/64 e 64/32 (`36c1492`, `cd91491`) | Pilotos causais na RTX | L_delay cai, mas L_res sobe. Com λ = 1, B continua levemente negativo (≈ −0,01) |
| diagnostic-003 (λ × separadores, D = 192 e 768) | Pré-registrado; λ ∈ {0,5…4} e "só reforço"; controles C1 e C2 | A máscara fica positiva em D = 192 com λ ≥ 2. A AuxIVA fica em platô. Em 17,4 ms nada fica positivo |
| diagnostic-004 (64/32 e mapa B(D, λ)) | Pré-registrado; endpoints para auditoria independente | **Resultado central:** o λ mínimo para a máscara dar 18/18 cenas positivas é ≈1,5 em 2,18 ms, ≈3 em 4,35 ms e nenhum em 17,4 ms. Latência e isolamento se trocam um pelo outro |
| diagnostic-005 (correção da AuxIVA) | Salvaguarda causal de identidade + calibração curta; pré-registrado; exploratório | A deriva em p094-p095 −60°/−120° é invisível à regra de templates (dois ajustes ruins com margem grande). A salvaguarda corrige erros de calibração curta. Calibrar cedo troca L_gate por L_est. A AuxIVA continua negativa na média |

Em uma frase: **a separação causal real só traz benefício previsto quando a latência é de poucos milissegundos e o caminho direto é suficientemente atenuado; a máscara espacial entrega isso, e a AuxIVA online ainda não.**

## 6. Onde precisamos de cuidado (o que ainda não sabemos)

1. **Tensão com o plano comum.** O RESEARCH_PLAN trata o atraso da estimativa como diagnóstico de implementação, fora das análises principais, justamente "porque introduz filtro pente". Mas um separador causal **sempre** tem D > 0, então a pergunta 3 não se responde com D = 0. Precisamos combinar com o João como o atraso entra no artigo. Proposta: a superfície de tolerância ganha o eixo D (ou λ·D), e os separadores reais entram nela com o D medido.
2. **λ > 1 excede a política de +10 dB.** No pipeline, λ é uma condição diagnóstica offline. Para virar recomendação de projeto, a leitura tem de ser "isolar o direto" (dispositivo XR fechado ou ANC), não "aumentar o ganho". Isso combina com o tema XR, mas precisa ser escrito como hipótese de projeto, com a ressalva de atenuação plana.
3. **Amostra pequena.** São 3 díades e 18 cenas, sem IC; os ± são quase espelhados. Tudo o que temos é piloto. O plano prevê ~30 díades disjuntas por falante para a campanha definitiva.
4. **A métrica sente o atraso puro** (seção 3). Uma checagem com HASPI (monaural; marcada como implementada no plano do João) ou com a referência alinhada, só como diagnóstico, ajudaria a separar física de artefato.
5. **Identidade da AuxIVA.** Falta um critério de confiabilidade absoluto (custo do melhor ajuste espacial), a testar em díades novas. Até lá, a AuxIVA entra no artigo como limitação identificada.
6. **Independência.** A auditoria independente (OpenCode/DeepSeek, branch `exp/jaes-independent-audit`) ficou para depois. `diagnostic-004/endpoints.csv` está pronto para ela.

## 7. O que temos pela frente (até a submissão, ~1 semana)

Em ordem de prioridade, com o que cada passo decide:

1. **Combinar com o João o lugar do atraso no artigo** (item 6.1). Sem isso, o resultado central não tem onde entrar. Decisão de vocês dois, antes de qualquer job novo.
2. **Congelar a máscara causal como PROC principal** em 64/32 e 128/64, e rodá-la nas cenas do pipeline comum (contrato de `BRIAN_HANDOFF.md`). Os separadores já escrevem `estimate_A/B.wav` + `result.json` com `delay_samples`.
3. **Confirmar o resultado central em díades novas** (o teste congelado ou um lote de validação maior), para que "λ ≥ 1,5 em 2,18 ms" deixe de ser exploratório. Ele é o candidato a figura principal.
4. **Checagem da métrica:** só reforço em D = 96/192 com HASPI, para delimitar o artefato de alinhamento.
5. **Escrita:** o pente da seção 3 é a explicação física que o artigo precisa. É curto, exato para o oráculo e explica o vale, o papel de λ e o porquê da latência. A AuxIVA entra como limitação, e a TCN como trabalho futuro, a menos que ela já cumpra o contrato.
6. A auditoria independente, quando houver cota, sobre `endpoints.csv`.

## 8. Decisões que são suas

- O atraso entra como eixo da superfície do artigo, ou como seção própria de "separadores reais causais"? (com o João)
- A AuxIVA fica no artigo como contraexemplo documentado, ou sai?
- Vale gastar fila da RTX em díades novas agora (passo 3) ou primeiro integrar ao pipeline comum (passo 2)? Minha recomendação: o passo 2 primeiro, porque o passo 3 deve ser feito já no pipeline comum, para não repetir trabalho.
