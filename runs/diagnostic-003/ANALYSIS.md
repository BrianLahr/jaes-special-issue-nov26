# diagnostic-003: intensidade de reforço λ × separadores reais

## Pré-registro

Escrito e commitado **antes** de qualquer escore deste diagnóstico (07/12/2026). A parte de resultados é acrescentada depois, abaixo, sem editar esta seção.

### Pergunta

`diagnostic-002` mostrou, **só com oráculo** e 6 cenas de 60°, que aumentar a escala de reforço λ amplia a faixa de atrasos D com benefício positivo (λ=1 positivo até ~4 ms; λ=1,5–2 até ~5,8 ms). A pergunta aqui é se isso também vale com os separadores reais (máscara STFT e AuxIVA online), nas 18 cenas e nos dois atrasos já medidos. Não há inferência nova: as estimativas congeladas são recompostas.

### Composição

```
y_λ[n] = x[n] + λ · Σ_i (g_i − 1) · ŝ_i[n]
```

`x` é a mistura direta (sem atraso). `ŝ_i` são os fluxos entregues pelo separador no relógio do direto, já com o atraso de entrega e o fallback embutidos: `<MÉTODO>/estimate_{A,B}.wav`. Os ganhos `g_i` são os do manifesto (g_A = +10 dB; g_B ≈ +0,44 dB). λ=1 é a composição oficial e λ=0 é o `UNPROC`.

λ é uma **mudança de política de nível**, não uma condição clínica. O ganho efetivo do alvo é g_A' = 1 + λ(g_A − 1): λ=1,5 → +12,5 dB; λ=2 → +14,5 dB; λ=3 → +17,5 dB; λ=4 → +19,4 dB, contra o teto de +10 dB da política. De forma equivalente, a razão de amplitude reforço/direto do alvo é r = λ(g_A − 1) = 2,16 λ. Se o MBSTOI for invariante a nível (controle C2), aumentar λ equivale a atenuar o caminho direto por 1/λ, por exemplo com oclusão ou isolamento passivo.

### Entradas (na RTX, sha256 verificado contra os records)

- `validation-lowlat-128` (D = 192 amostras = 4,354 ms; manifesto `de3d7abc…7fee`)
- `validation-002` (D = 768 = 17,415 ms; manifesto `a03c5785…98c3`)

Em cada uma: 18 cenas (3 díades × 20°/60°/120° × ±), `mixture.wav`, `source_{A,B}.wav`, `{MASK,AUXIVA}/estimate_{A,B}.wav` e `AUXIVA/timeline.json` (gate).

### Condições por cena e por D

λ ∈ {0,5; 1; 1,5; 2; 3; 4}.

| Condição | Forma de onda |
| --- | --- |
| `ORACLE_D(λ)` | x + λ Σ (g_i−1) s_i[n−D] |
| `ORACLE_D_GATED(λ)` | idem, com o reforço ativo só nas amostras em que a AuxIVA reforçou (`gate_from_blocks` da timeline) |
| `MASK(λ)`, `AUXIVA(λ)` | x + λ Σ (g_i−1) ŝ_i |
| `*_ONLY` (λ→∞) | Σ (g_i−1) ŝ_i, sem o direto, para ORACLE_D, MASK e AUXIVA |
| `ORACLE0(λ)` | x + λ Σ (g_i−1) s_i (independente de D; calculado uma vez, no job D=192) |

`UNPROC` é reaproveitado dos records.

O conjunto de λ é um superconjunto do proposto ({1; 1,5; 2; 3}). λ=0,5 testa o vale de quase cancelamento (r ≈ 1,08) e λ=4 testa o ótimo interior. O custo extra é pequeno porque as chamadas rodam em paralelo na CPU da RTX.

### Controles de integridade (pré-especificados)

- **C1, reprodução bit a bit.** Recalcular λ=1 tem de reproduzir exatamente os escores congelados: `ORACLE_D_<D>`, `MASK`, `AUXIVA` e `ORACLE0` dos records, e, em D=768, `Q_gated` da AuxIVA em `diagnostic-001`. Qualquer diferença acima de 1e-12 invalida o job.
- **C2, invariância a nível.** Em 3 cenas de 60° (lado −), com D=192, AUXIVA e λ=2, pontuar c·y para c ∈ {0,5; 2}. Se |ΔQ| > 1e-6, a leitura "λ ≡ atenuação do direto" fica invalidada e é relatada.
- Nível: pico, dBFS e fração |y| ≥ 1 por condição. A métrica é a oficial (`mbstoi_score`, como em `diagnose_gain.py`), com a referência A original (lag 0) e a cena inteira.

### Saídas por cena

- B = Q − UNPROC para cada condição.
- L_delay(λ) = ORACLE0(λ) − ORACLE_D(λ).
- L_gate(λ) = ORACLE_D(λ) − ORACLE_D_GATED(λ).
- L_est(λ) = ORACLE_D_GATED(λ) − AUXIVA(λ).
- L_res(λ) = ORACLE_D(λ) − PROC(λ).
- Fechamentos verificados: ORACLE0(λ) − UNPROC = B + L_delay + L_res, e L_res = L_gate + L_est.

Tabelas por díade (3), por ângulo e contagem de B > 0. **Sem p-valores nem ICs populacionais.** Figuras PNG/PDF: B(λ) por método e D, e a decomposição em D=192.

### Hipóteses

- **H1 (oráculo).** B_ORACLE_D cresce com λ em D=192 e em D=768 no intervalo λ ∈ [1, 4]. Em D=768, `diagnostic-002` sugere que continua negativo para todo λ.
- **H2 (separadores reais).** λ amplifica junto com o alvo o vazamento e o erro de estimação, então B_PROC(λ) pode ter um ótimo interior. Em λ grande, y tende a `*_ONLY`. Critério: há ótimo interior se o máximo da média sobre as 18 cenas cair em λ < 4.
- **H3 (gate).** Para a AuxIVA em D=192, uma parte relevante de L_res é L_gate, vinda dos 2 s de calibração sem reforço. Critério: L_gate/L_res ≥ 0,25 em λ=1.
- **H4 (resposta direta à pergunta).** Com separadores reais em D=192, aumentar λ de 1 para 2 aumenta o número de cenas com B > 0 e a média de B. Se não aumentar, a extensão da faixa vista no oráculo não se transfere.

### Não faz parte

Não roda separadores, não muda o contrato causal nem a métrica, não abre o conjunto de teste e não faz alinhamento da referência. A decisão de política (adotar λ > 1) fica fora deste diagnóstico: é uma escolha de nível de reprodução com implicações de segurança auditiva.

## Execução

- Código `0f046aa` (worktree por SHA na RTX, bundle relativo a `3c00e54`, SHA256 conferido). Testes locais: 49 passaram, incluindo a paridade oficial.
- Job **#34** (D=192, com ORACLE0(λ) e controle C2): 600 chamadas MBSTOI, 12 processos, 351 s, exit 0. Custo medido 4,9 s por chamada isolada (6,9 s em paralelo); projeção de 343 s contra teto de 1500 s.
- Jobs **#35 e #36** falharam em ~3 s por um erro de digitação no caminho de `--diag001` no script de submissão (faltava `\`), antes de criar qualquer saída. Ficam preservados em `logs/`.
- Job **#37** (D=768): 486 chamadas, 289 s, exit 0, teto de 1200 s.
- **C1 aprovado**: 144/144 reproduções bit a bit em λ=1 (diferença 0). Foram 72 por atraso: `ORACLE_D`, `MASK`, `AUXIVA`, `ORACLE0` e, em D=768, `Q_gated` de `diagnostic-001`.
- **C2 aprovado**: c·y com c ∈ {0,5; 2} deu ΔQ = 0,0 exato nas 3 cenas. **O MBSTOI é invariante a nível**, então λ equivale exatamente a atenuar o caminho direto por 1/λ.
- Fechamentos: erro máximo 0,0 em ORACLE0 − UNPROC = B + L_delay + L_res e em L_res = L_gate + L_est.
- Nenhum WAV commitado. Áudio, timelines e entradas ficam na RTX.

## Resultados

B = Q − UNPROC, média das 18 cenas (n de cenas com B > 0 entre parênteses). Tabela completa: `tables/summary_by_lambda.csv`.

**D = 192 (4,354 ms)**

| λ | Oráculo D=0 | Oráculo D | Oráculo D com gate | Máscara | AuxIVA |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0,5 | +0,103 | −0,024 (0) | −0,023 (0) | −0,041 (0) | −0,038 (0) |
| 1 | +0,143 | +0,058 (18) | +0,026 (18) | −0,031 (0) | −0,010 (6) |
| 1,5 | +0,165 | +0,099 (18) | +0,047 (18) | −0,006 (6) | −0,002 (7) |
| 2 | +0,178 | +0,121 (18) | +0,056 (18) | **+0,006 (13)** | −0,000 (7) |
| 3 | +0,194 | +0,143 (18) | +0,065 (18) | **+0,016 (18)** | −0,001 (8) |
| 4 | +0,204 | +0,155 (18) | +0,069 (18) | **+0,020 (18)** | −0,003 (8) |
| só reforço | — | +0,194 (18) | — | **+0,026 (18)** | −0,217 (0) |

**D = 768 (17,415 ms)**

| λ | Oráculo D | Oráculo D com gate | Máscara | AuxIVA |
| ---: | ---: | ---: | ---: | ---: |
| 0,5 | −0,110 (0) | −0,082 (0) | −0,102 (0) | −0,085 (0) |
| 1 | −0,120 (0) | −0,097 (0) | −0,151 (0) | −0,110 (0) |
| 2 | −0,103 (0) | −0,096 (0) | −0,165 (0) | −0,120 (0) |
| 4 | −0,088 (2) | −0,094 (0) | −0,167 (0) | −0,126 (0) |
| só reforço | −0,069 (2) | — | −0,168 (0) | −0,324 (0) |

**Decomposição da AuxIVA em D=192** (`tables/decomposition.csv`; figura 2)

| λ | L_delay | L_gate | L_est | L_res | L_gate / L_res |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0,085 | 0,032 | 0,036 | 0,068 | 0,47 |
| 2 | 0,058 | 0,065 | 0,056 | 0,121 | 0,54 |
| 4 | 0,049 | 0,086 | 0,072 | 0,158 | 0,54 |

**Por díade e por ângulo, D=192**:
- Máscara em λ=3: díades +0,007, +0,020 e +0,021, positiva e consistente nas 3, e positiva em 18/18 cenas.
- AuxIVA em λ=2: díades +0,021, +0,001 e −0,022. Por ângulo: +0,050 a 20°, −0,046 a 60° e −0,003 a 120°.
- A cena com troca de identidade da AuxIVA (`p094-p095_-060`, ver `validation-lowlat-128/ANALYSIS.md`) **piora com λ**: −0,124 em λ=1 e −0,301 em λ=4, porque reforça o falante errado.
- Análise de sensibilidade sem essa cena (17 cenas, não pré-registrada): AuxIVA −0,003 / +0,008 / +0,013 / +0,015 / +0,015 para λ = 1 / 1,5 / 2 / 3 / 4, com 6 a 8 cenas positivas. A díade 3 fica em +0,005…+0,016.

### Veredito das hipóteses

- **H1, confirmada em D=192.** B do oráculo atrasado cresce monotonicamente com λ, de +0,058 em λ=1 a +0,155 em λ=4, positivo em 18/18. **Em D=768 não se confirma**: o oráculo permanece negativo para todo λ (−0,120 a −0,088; 2/18 positivos só em λ ≥ 3), como `diagnostic-002` antecipava. Em λ=0,5, D=192 é negativo (−0,024): o vale de quase cancelamento.
- **H2, parcialmente refutada.** A máscara **não tem ótimo interior** até λ=4: B cresce monotonicamente e satura rumo ao limite só-reforço (+0,026). A AuxIVA fica plana (−0,010 → −0,000 → −0,003); o máximo numérico em λ=2 está dentro de ±0,003, o que não é um ótimo interpretável. Pelo critério pré-registrado o máximo cai em λ < 4, mas a diferença é desprezível; o que aparece é um platô, não um ótimo.
- **H3, confirmada.** Em λ=1, L_gate/L_res = 0,47 ≥ 0,25: metade do residual da AuxIVA em D=192 são os 2 s de calibração sem reforço. A fração cresce com λ (0,54), porque o gate desliga um reforço que agora é útil. Em D=768 o sinal se inverte (L_gate = −0,024): ali o gate **protege**, como em `diagnostic-001`.
- **H4, confirmada para a máscara e marginal para a AuxIVA.** De λ=1 para λ=2 em D=192: máscara −0,031 → +0,006 e cenas positivas 0 → 13; AuxIVA −0,010 → −0,000 e 6 → 7 cenas. O critério formal (média e contagem aumentam) é atendido pelos dois, mas o ganho da AuxIVA é ~0,01 e não muda o sinal.

### Interpretação (medido → física)

1. **O efeito de λ observado no oráculo transfere-se para separadores reais apenas perto da fronteira de atraso.** Em 4,35 ms, aumentar λ torna a máscara positiva (de 0/18 para 18/18 cenas em λ ≥ 3). Em 17,4 ms nenhuma escala resgata nada, e os separadores reais **pioram** com λ, porque amplifica-se junto o erro de estimação (L_est cresce de 0,013 para 0,032).
2. **Por C2, λ não é "mais ganho"; é razão reforço/direto.** Aumentar λ equivale a atenuar o caminho acústico direto (oclusão ou isolamento passivo do dispositivo XR). O limite λ→∞ ("só reforço") é o dispositivo fechado. Isso dá uma leitura de projeto: **com D ≈ 4 ms, um dispositivo mais isolado do direto tira benefício positivo até de uma máscara simples**; com o direto dominante (λ ≤ 1), o comb filtering vence.
3. **A AuxIVA é limitada por dois fatores que λ não resolve:** o gate de calibração (metade do residual) e a troca de identidade numa cena, que λ amplifica. Isso aponta para inicialização/calibração mais curta e para uma salvaguarda de identidade, não para nível.
4. **Ressalva da métrica.** "Oráculo só reforço" em D=768 é −0,069 com 2/18 positivos: uma cópia **perfeita** do alvo realçado, só atrasada 17 ms, pontua abaixo do não processado porque a referência não é atrasada. Parte de L_delay em D=768 é, portanto, sensibilidade do MBSTOI a latência pura, não só interferência comb; em D=192 esse termo é pequeno (só reforço +0,194, contra +0,143 do oráculo D=0 com direto). O mesmo vale para o diagnóstico de alinhamento de `diagnostic-002`. Atraso pura pode afetar a percepção (sincronia audiovisual, por exemplo), mas o MBSTOI não modela isso de modo validado.

### Hipótese (não testada aqui)

- Que o benefício da máscara com λ ≥ 2 em 4,35 ms se mantenha em mais díades, com cabeça móvel, sala ou escuta real.
- Que dispositivos XR reais ofereçam a atenuação do direto equivalente: λ=2 corresponde a ~6 dB de isolamento, λ=4 a ~12 dB.
- Que encurtar a calibração da AuxIVA recupere L_gate sem aumentar as trocas de identidade.

### Limitações

- 3 díades e 18 cenas, com os lados ± quase espelhados; sem ICs nem significância.
- Métrica única (MBSTOI) com referência sem atraso.
- Os níveis efetivos de λ ≥ 2 (+14,5 dB ou mais no alvo) excedem a política de +10 dB e são condições diagnósticas offline, não de reprodução segura. Nenhum pico ≥ 1,0 foi registrado; o pico máximo foi −4,6 dBFS (`scores_long.csv`).
- O conjunto de λ é um superconjunto do proposto ({1; 1,5; 2; 3}); a análise sem a cena trocada não foi pré-registrada.

## Errata (07/12/2026, publicada com `diagnostic-005`; o texto acima foi mantido como estava)

1. **H1 em D = 768 foi classificada errado.** O pré-registro dizia "B_ORACLE_D cresce com λ … no intervalo λ ∈ [1, 4]". As médias de 18 cenas crescem estritamente: −0,1205 → −0,1113 → −0,1035 → −0,0938 → −0,0882 (λ = 1; 1,5; 2; 3; 4; `tables/contrasts_by_case.csv`). Então **H1 foi satisfeita nos pontos testados também em 17,4 ms**. O que não acontece em 17,4 ms é **B > 0** (0/18 até λ = 2; 2/18 em λ ≥ 3), que é outra afirmação e não fazia parte de H1. Ressalvas: o crescimento é da média; cena a cena há quedas pequenas (até −0,005 entre λ = 1 e 1,5, e −0,0006 entre 1,5 e 2). Fora do intervalo pré-registrado, λ = 0,5 → 1 cai (−0,110 → −0,121).
2. **Q0 e Q_D são dois pontos de Q(ℓ), não limites dela.** ORACLE0 (atraso 0) e ORACLE_D (atraso D) são a mesma curva de qualidade em função do atraso do reforço avaliada em dois pontos. Não há garantia de que Q(ℓ) seja monotônica entre eles, nem de que ORACLE0 seja um teto para outras latências ou outro λ. L_delay = Q0 − Q_D é uma diferença entre dois pontos, não uma perda "máxima".
3. **"λ = isolamento" deve ser lido como "atenuação equivalente de banda larga do caminho direto"** (*equivalent broadband direct-path attenuation*, 20·log10 λ dB). A equivalência só vale **sob a invariância de escala do MBSTOI** (controle C2, verificada aqui) e para **atenuação plana em frequência**. Oclusão, isolamento passivo ou ANC reais têm resposta dependente da frequência, e a equivalência com dispositivos XR não foi testada.
