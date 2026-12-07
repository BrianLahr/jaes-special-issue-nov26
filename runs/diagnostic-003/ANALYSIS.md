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

(preenchido após os jobs)

## Resultados

(preenchido após os jobs)
