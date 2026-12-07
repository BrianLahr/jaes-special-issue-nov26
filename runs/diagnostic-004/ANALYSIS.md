# diagnostic-004: 64/32 (D=96) e λ × separadores reais, com o mapa B(D, λ)

Pré-registro em [`PREREGISTRATION.md`](PREREGISTRATION.md), commitado e publicado (`30404be`) antes dos escores. A execução seguiu o pré-registro; desvios estão listados ao final.

## Execução e controles

- Piloto `validation-lowlat-64`: jobs #38 (célula) e #40 (grade), 18/18 válidos (ver `runs/validation-lowlat-64/ANALYSIS.md`). Blocos ativos atrasados ficaram em ≤ 0,02 %, abaixo de 5 %, então a variante `keep` **não foi necessária**.
- λ em D=96: job **#41**, código `5cd4de9`, 600 chamadas MBSTOI, 12 processos, 345 s, exit 0.
- **C1:** 72/72 reproduções bit a bit em λ=1 (`D96/reuse_checks.json`).
- **C2:** ΔQ = 0,0 exato para c·y, c ∈ {0,5; 2} (`tables/level_control.csv`).
- Fechamentos com erro 0 (`tables/closure.json`).
- **ORACLE0(λ):** D=96 e D=192 coincidem em 108/108 pontos, com diferença 0 (`tables/oracle0_cross_check.json`).
- Picos ≤ −4,6 dBFS e nenhuma amostra ≥ 1.

## Medido

### Endpoint primário (D = 96 = 2,177 ms; B médio de 18 cenas, cenas com B > 0 entre parênteses)

| λ (isolamento eq.) | Oráculo D | Máscara | AuxIVA | Máscara por díade |
| ---: | ---: | ---: | ---: | --- |
| 0,5 (−6 dB) | −0,036 (0) | −0,027 (0) | −0,045 (0) | −0,022 / −0,023 / −0,036 |
| 1 (0 dB) | +0,081 (18) | −0,014 (2) | −0,010 (6) | −0,018 / −0,002 / −0,022 |
| 1,5 (+3,5 dB) | +0,129 (18) | **+0,014 (18)** | −0,008 (6) | +0,012 / +0,016 / +0,013 |
| 2 (+6 dB) | +0,153 (18) | **+0,024 (18)** | −0,011 (6) | +0,023 / +0,022 / +0,025 |
| 3 (+9,5 dB) | +0,178 (18) | **+0,031 (18)** | −0,019 (6) | +0,031 / +0,027 / +0,034 |
| 4 (+12 dB) | +0,191 (18) | **+0,033 (18)** | −0,024 (6) | +0,034 / +0,029 / +0,037 |
| só reforço | +0,233 (18) | +0,036 (18) | −0,256 (0) | — |

A AuxIVA tem B > 0 só nas 6 cenas de 20° (por ângulo, em λ=2: +0,052 / −0,045 / −0,042).

### Endpoint secundário: mapa B(D, λ) (`tables/surface_B_D_lambda.csv`; figura central)

| λ | Máscara D=96 | D=192 | D=768 | Oráculo D=96 | D=192 | D=768 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0,5 | −0,027 (0) | −0,041 (0) | −0,102 (0) | −0,036 (0) | −0,024 (0) | −0,110 (0) |
| 1 | −0,014 (2) | −0,031 (0) | −0,151 (0) | +0,081 (18) | +0,058 (18) | −0,120 (0) |
| 1,5 | +0,014 (18) | −0,006 (6) | −0,162 (0) | +0,129 (18) | +0,099 (18) | −0,111 (0) |
| 2 | +0,024 (18) | +0,006 (13) | −0,165 (0) | +0,153 (18) | +0,121 (18) | −0,103 (0) |
| 3 | +0,031 (18) | +0,016 (18) | −0,166 (0) | +0,178 (18) | +0,143 (18) | −0,094 (2) |
| 4 | +0,033 (18) | +0,020 (18) | −0,167 (0) | +0,191 (18) | +0,155 (18) | −0,088 (2) |

### Decomposição da AuxIVA em D=96 (`tables/decomposition.csv`)

| λ | L_delay | L_gate | L_est | L_res | L_gate / L_res |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0,062 | 0,038 | 0,053 | 0,091 | 0,41 |
| 2 | 0,025 | 0,073 | 0,091 | 0,165 | 0,45 |
| 4 | 0,013 | 0,096 | 0,119 | 0,215 | 0,45 |

## Veredito do pré-registro

| | Resultado |
| --- | --- |
| H1 (oráculo cresce com λ em D=96) | **Confirmada**: +0,081 → +0,191, 18/18 desde λ=1 |
| H2 (ótimo interior com separadores reais) | **Máscara: refutada.** Cresce monotonicamente e satura rumo ao "só reforço" (+0,036). **AuxIVA: confirmada pelo critério** (máximo −0,008 em λ=1,5, caindo para −0,024 em λ=4), puxada pelas duas cenas com deriva de identidade, que pioram com λ. Sem `p094-p095_-060` (análise não pré-registrada), a AuxIVA fica em platô entre −0,001 e −0,012 |
| H3 (L_gate/L_res ≥ 0,25 em λ=1) | **Confirmada**: 0,41 |
| H4 (λ 1→2 aumenta média e contagem) | **Máscara: confirmada** (−0,014 com 2 cenas → +0,024 com 18). **AuxIVA: refutada** (−0,010 → −0,011, 6 → 6) |
| P1 (L_delay cai de novo, > 0) | **Confirmada**: 0,062 (contra 0,085) |
| P2 (L_res da máscara sobe de novo) | **Confirmada, mas pouco**: 0,095 (contra 0,089) |
| P3 (mais overruns que no 128/64) | **Refutada**: menos overruns (máscara 2 contra 42; AuxIVA 54 contra 156) |
| P4 (aberta) | Em λ=1 a máscara melhora de D=192 para D=96 (−0,031 → −0,014): a queda de L_delay domina a alta de L_res |

## Interpretação

1. **O compromisso λ × latência existe e se transfere para um separador real (máscara).** O λ mínimo para a máscara ficar positiva em 18/18 cenas e nas 3 díades cai com a latência:
   - ≈ 1,5 (+3,5 dB de isolamento) em 2,18 ms;
   - ≈ 3 (+9,5 dB) em 4,35 ms;
   - não existe em 17,4 ms.

   Essa é a forma verificável da observação anterior de que λ maior amplia a faixa de atrasos úteis. Ela vale para um separador real, mas só **abaixo de ~5 ms**.
2. **Por C2, λ é a razão reforço/direto**, ou seja, isolamento do caminho acústico direto, não ganho. A leitura de projeto para XR: o benefício depende conjuntamente da latência e do quanto o dispositivo atenua o som direto. Com o direto dominante (λ ≤ 1, aberto), mesmo 2 ms com separação real não melhoram a inteligibilidade estimada.
3. **A AuxIVA não se beneficia de λ** em nenhuma latência. Três motivos medidos:
   - o gate de calibração de 2 s responde por ~40–45 % do residual;
   - o erro de estimação cresce com λ (L_est 0,053 → 0,119);
   - há deriva de permutação em 2 cenas da díade 3 depois de uma decisão de identidade confiante, que λ amplifica.

   O gargalo da AuxIVA é **identidade/inicialização**, não nível nem latência.
4. **Metodologia.** Sem o direto ("só reforço"), o oráculo em D=96 dá +0,233, acima do oráculo sem atraso *com* o direto (+0,143 em λ=1). Em D=768 dá −0,069. O MBSTOI com referência sem atraso penaliza latência pura de forma crescente; até ~4 ms esse termo é pequeno, em 17 ms é grande. Isso afeta todas as comparações entre latências e precisa ser declarado.

## Hipótese (não testada)

- Que uma salvaguarda de identidade (reavaliação causal periódica dos templates sobre a matriz de mistura) e uma calibração mais curta tornem a AuxIVA positiva como a máscara.
- Que o isolamento equivalente (dB = 20·log10 λ) corresponda a oclusão/ANC realizáveis em dispositivos XR.
- Que o padrão valha com cabeça móvel, sala e escuta real.

## Desvios e incidentes

- Job #39 (grade) falhou por truncamento de argumentos no script de submissão e foi resubmetido como #40, sem nenhuma saída parcial.
- No primeiro preparo do worktree, um erro de escape criou um worktree com o nome literal `..$SHA` dentro do clone de bundles. Removi e recriei antes de qualquer execução. O clone (sem checkout, só `.git`) não foi alterado de outra forma.
- A análise de sensibilidade sem a cena com troca de identidade não estava pré-registrada.

## Limitações

- 3 díades e 18 cenas, com os lados ± quase espelhados; sem ICs.
- MBSTOI único com referência sem atraso.
- λ ≥ 2 excede a política de +10 dB; é condição offline.
- Cronometragem em Python/Windows.

## Arquivos

- `endpoints.csv`: tabela por cena para comparação externa. Colunas `scene_id, dyad, angle, side, D, lambda, condition, Q, UNPROC, B`; D=0 é o `ORACLE0` (independente de D); `lambda = inf` é "só reforço". Tem 1566 linhas, sem interpretação.
- `D96/`: escores brutos, reuso, gate e tempo.
- `tables/`: tabelas agregadas.
- `figures/`: figuras, com a central em `fig_central_B_latency_lambda`.

## Errata (07/12/2026, publicada com `diagnostic-005`; o texto acima foi mantido como estava)

1. **H1 em D = 768 (`diagnostic-003`) foi classificada errado como refutada.** As médias crescem estritamente em λ ∈ [1, 4] (−0,1205 → −0,1113 → −0,1035 → −0,0938 → −0,0882). H1 foi satisfeita nos pontos testados também em 17,4 ms; o que não acontece em 17,4 ms é B > 0, que é outra afirmação. O veredito de H1 em D = 96 aqui (confirmada) não muda. Detalhes em `runs/diagnostic-003/ANALYSIS.md`, Errata.
2. **Q0 e Q_D são dois pontos de Q(ℓ), não limites dela.** O mapa B(D, λ) deste diagnóstico amostra três latências (2,18; 4,35; 17,4 ms) e o atraso zero. Nada garante monotonicidade ou tetos entre esses pontos, e interpolações na figura central são só guias visuais.
3. **"Isolamento equivalente" (coluna "λ (isolamento eq.)" e os valores em dB do texto) deve ser lido como atenuação equivalente de banda larga do caminho direto** (*equivalent broadband direct-path attenuation*, 20·log10 λ dB). Vale só sob a invariância de escala do MBSTOI (C2) e com atenuação plana. Correspondência com oclusão/ANC de dispositivos XR reais não foi testada.
