# diagnostic-009: MASK com template de direção errada: pré-registro

Escrito e publicado **antes** de qualquer escore deste bloco (07/12/2026). É o "bloco opcional" do pré-registro 006/007, aprovado pelo Brian em 07/12/2026: "pode colocar tudo na fila para rodar, tudo que ainda falta".

## Por que este teste

A máscara espacial recebe um template da direção do alvo. Na prática, essa direção vem do rastreamento da cabeça (IMU) e da hipótese de que o alvo está à frente, e qualquer erro de rastreamento ou atraso do controle vira um template errado. Este bloco mede quanto do benefício B a MASK perde por grau de erro. Assim ele liga o requisito de separador ao requisito de rastreamento da carta de projeto: um erro angular admissível que, com a latência do controle, vira uma velocidade/aceleração angular máxima da cabeça.

## Desenho

- Mesmas 18 cenas de validação de `validation-lowlat-64` (64/32, D = 96 amostras = 2,18 ms), com a mesma política de deadline (`drop`), a mesma calibração (2 s) e sem salvaguarda: idênticas à referência, exceto pelo template.
- **Template errado:** o template de A é a HRIR medida `δ` graus a partir de A **no sentido de B**. O template de B, a cena e a mistura não mudam. Código: `wrong_template_direction` em `aar_pilot/separator.py` e `--template-offset-deg` em `aar_pilot/run.py`. Em δ = 0 a chamada é a congelada.
- **δ ∈ {4°, 10°}.**
  - **Desvio declarado:** o pré-registro 006/007 previa ±5° e ±10°. O grid horizontal KEMAR a 1,7 m tem passo de 2° (verificado: 180 azimutes, …, −2, 0, 2, …), e 5° não existe medido. Usamos 4°, o vizinho medido mais conservador.
  - O sinal é único e pré-definido: no sentido de B.
- **Os dois métodos rodam.** A AUXIVA não usa o template para separar, apenas para rotular. Sua troca de rótulo com template errado é um resultado secundário. A comparação principal é a MASK.
- **Grade λ por cima,** como em 004/005: `diagnose_lambda_real.py --delay 96 --lambdas 1 1.5 2 3 --with-oracle0`.
- **Vazamento equivalente** (definição do 007, `measure_leakage.py`) para posicionar cada δ no plano D × L da figura 3.

## Contraste e leitura (fixados agora)

- **Primário:** ΔB_MASK(δ) = B_MASK(δ) − B_MASK(0), pareado por cena, em λ = 1 e λ = 2. B_MASK(0) é o escore congelado de `validation-lowlat-64` e de `diagnostic-004/D96`.
- **Erro admissível δ_max(λ):** o maior δ testado tal que o B médio da MASK continue > 0 e as 3 médias por díade > 0 (o mesmo critério de D_max do 006). Se δ = 4° já falhar, δ_max < 4°, e reportamos assim.
- **Secundário:** a mudança de rótulo da AUXIVA (`identity`, primeira decisão) e o ΔL_eq da MASK.

## Hipóteses

- **H14.** ΔB_MASK(10°) < ΔB_MASK(4°) ≤ 0 em média nas 18 cenas: um erro maior custa mais. Motivo: o template de A se aproxima do de B e a máscara deixa passar mais de B.
- **H15.** O custo é maior na separação de 20° do que em 60° e 120°: em 20° de separação, 10° de erro põe o template no meio do caminho entre as fontes.
- **H16.** O L_eq da MASK cai com δ, e a posição (D = 96, L_eq(δ)) prevê B pela superfície do 007 com |Δ| menor que o resíduo da própria MASK em δ = 0. Ou seja, o erro de template age sobretudo como vazamento.

## Custo e execução

- 2 inferências (cell + grid por δ) com MASK + AUXIVA em 64/32: ~9 min cada, ou seja, ~36 min no total.
- 2 grades λ: ~4,5 min cada.
- 1 medição de vazamento: ~1 min.
- **Total ≈ 46 min de fila,** após o 006/007.
- Os jobs `grid` exigem o hash do manifesto do `cell`, então são submetidos depois que o `cell` termina, como em 005.

## Limites

Exploratório, nas mesmas 18 cenas já vistas. Anecoico. Erro estático de template, não uma trajetória de cabeça em movimento. A tradução para velocidade/aceleração angular depende da latência do rastreamento, que não é medida aqui.
