# diagnostic-004: piloto 64/32 (D=96) e λ × separadores reais — pré-registro

Escrito e commitado **antes** de qualquer escore do 64/32 (07/12/2026). Adenda a `runs/diagnostic-003/ANALYSIS.md`, cujo protocolo é repetido aqui sem alteração, exceto o atraso.

## Desenho

1. **Piloto `validation-lowlat-64`.** Mesma grade congelada de 18 cenas de validação, mesmo contrato causal (direto sem atraso; WOLA + coleta + um hop de cálculo) e política `drop`. Muda só `n_fft=64` e `hop=32`, com D = 3·32 = **96 amostras (2,177 ms)** e prazo de hop de 0,726 ms. As constantes temporais são reescaladas como no 128/64. Os templates de HRTF usam DTFT amostrada, porque a HRIR (297 amostras) não cabe em 64 (critério: `template_policy` começando por `dtft_sampled_from_`). Primeiro o estágio célula, com checagem de `delay_samples = 96` e `template_policy`, depois a grade.
2. **Variante `keep` (condicional).** Se mais de 5 % dos blocos ativos de algum método estourarem o prazo na `drop`, roda-se também `--deadline-policy keep` como diagnóstico separado (`validation-lowlat-64-keep`). Ela separa o resultado algorítmico da cronometragem em Python/Windows. A `drop` continua sendo o resultado primário.
3. **λ × separadores reais em D=96.** Roda `aar_pilot/diagnose_lambda_real.py` com a mesma grade: λ ∈ {0,5; 1; 1,5; 2; 3; 4} e "só reforço", com as condições ORACLE0, ORACLE_D, ORACLE_D_GATED (gate da AuxIVA), MASK e AUXIVA. Os controles também são os mesmos: C1 (λ=1 reproduz bit a bit os records) e C2 (invariância a nível em 3 cenas de 60°, λ=2). Saída em `runs/diagnostic-004/D96`.

## Endpoints

- **Primário:** B = Q − UNPROC da MASK e da AUXIVA por λ em D=96, com média de 18 cenas, contagem de cenas com B > 0 e média por díade (3).
- **Secundário:** o mapa B(D, λ) para D ∈ {96, 192, 768}, por condição, usando `diagnostic-003` para 192 e 768.
- **Tabela para comparação externa:** `runs/diagnostic-004/endpoints.csv`, sem interpretação, com colunas `scene_id, dyad, angle, side, D, lambda, condition, Q, UNPROC, B` para D ∈ {96, 192, 768}.

## Hipóteses (as de diagnostic-003, para D=96, mais previsões de tendência)

- **H1.** B do oráculo atrasado cresce com λ em D=96.
- **H2.** Com separadores reais, há ótimo interior se o máximo da média de B cair em λ < 4. Em λ grande, y tende a "só reforço".
- **H3.** Para a AuxIVA, L_gate/L_res ≥ 0,25 em λ=1.
- **H4.** Com separadores reais, passar de λ=1 para λ=2 aumenta a média de B e o número de cenas com B > 0.
- **P1 (tendência 768 → 192 → 96).** L_delay em λ=1 cai de novo: menor que 0,085 (D=192) e maior que 0.
- **P2.** L_res cresce de novo: L_res da MASK em λ=1 maior que 0,089 (D=192). A janela de 64 amostras (~689 Hz por bin) é muito menor que a HRIR de 297 amostras, então o modelo de banda estreita fica mais aproximado.
- **P3.** Overruns aumentam em relação ao 128/64 (prazo de 0,726 ms contra 1,451 ms).
- **P4 (sem direção prevista).** Se B da MASK em λ=1 e D=96 será maior ou menor que em D=192 depende de qual efeito domina, P1 ou P2. Fica registrado como pergunta aberta, não como previsão.

## Fora do escopo

Não muda a métrica, a referência (lag 0), o conjunto de validação nem a política de nível. λ ≥ 2 continua sendo condição diagnóstica offline. Calibração da AuxIVA e salvaguarda de identidade ficam para um diagnóstico posterior, com pré-registro próprio.
