# diagnostic-009: MASK com template de direção errada: análise

- Jobs na RTX:
  - inferência: #61 e #62 (cell), #67 e #68 (grid);
  - grade λ: #70 e #71 (414 chamadas de MBSTOI cada; 72 checagens de reuso, 0 divergências);
  - vazamento: #72.
- Commit 8afe7c6. Pré-registro: [PREREGISTRATION.md](PREREGISTRATION.md).
- Código: `aar_pilot/report_template.py`. Tabelas em `tables/`.
- Referência δ = 0: escores congelados de `diagnostic-004/D96` e vazamento do 007 (R64).

## Resultado central

B médio da MASK 64/32 (D = 2,18 ms), com o número de cenas > 0 em 18:

| λ (G) | δ = 0 | δ = 4° | δ = 10° | δ_max (média e 3 díades > 0) | δ_max estrito (18/18) |
| --- | --- | --- | --- | --- | --- |
| 1 (10 dB) | −0,014 (2) | −0,015 (0) | −0,020 (0) | não definido: falha já em δ = 0 | — |
| 1,5 (12,6 dB) | +0,014 (18) | +0,012 (18) | +0,007 (14) | ≥ 10° | 4° |
| 2 (14,5 dB) | +0,024 (18) | +0,021 (18) | +0,016 (17) | ≥ 10° | 4° |
| 3 (17,5 dB) | +0,031 (18) | +0,028 (18) | +0,022 (18) | ≥ 10° | ≥ 10° |

Contraste primário ΔB_MASK(δ), pareado por cena:

| λ | ΔB em 4° (cenas < 0) | ΔB em 10° (cenas < 0) |
| --- | --- | --- |
| 1 | −0,0014 (17/18) | −0,0056 (18/18) |
| 2 | −0,0027 (17/18) | −0,0081 (18/18) |

O erro estático de template custa pouco. Em 10° ele tira de 1/4 a 1/3 do B da MASK, e o benefício continua positivo na média nas 3 díades com G ≥ 12,6 dB.

## Hipóteses

- **H14 (custo monotônico): confirmada.**
  - ΔB(10°) < ΔB(4°) ≤ 0 em todo λ (λ = 1: −0,0056 < −0,0014).
  - O sinal é consistente: 17/18 cenas negativas em 4° e 18/18 em 10°.
- **H15 (pior em 20° de separação): confirmada.** ΔB médio por separação em δ = 10°:

  | λ | 20° | 60° | 120° |
  | --- | --- | --- | --- |
  | 1 | −0,013 | −0,002 | −0,002 |
  | 2 | −0,019 | −0,003 | −0,003 |

  Em 4°, a 20° de separação o custo é −0,004 (λ = 1) e −0,007 (λ = 2). Com 20° entre as fontes, 10° de erro põe o template no meio do caminho.
- **H16 (o erro age como vazamento): parcial, e a previsão não é testável nesta grade.**
  - O L_eq mediano da MASK cai com δ: 4,56 → 4,45 → 4,24 dB. Retenção (−3,9 dB) e SAR (13,1 dB) não mudam.
  - Os três L_eq estão abaixo do menor L da superfície do 007 (5 dB), onde o oráculo é grampeado. Por isso o B previsto é o mesmo nos três δ, e |Δ| cresce com δ por construção: 0,062 → 0,063 → 0,067 em 10 dB.
  - A leitura qualitativa (mais vazamento, mesma fidelidade) se sustenta. A quantitativa exigiria a superfície do 007 com L < 5 dB.

## Secundário: AuxIVA

- A AuxIVA não usa o template para separar, só para rotular. O rótulo (primeira decisão) **não mudou** em nenhuma das 18 cenas, nem em 4° nem em 10°: 12 trocas e 6 identidades em cada δ. As margens diminuem com δ, por exemplo 3,7 → 3,2 → 2,2 dB numa cena de 20°.
- O ΔB da AuxIVA é +0,0004 ± 0,001, e não vem do template. Com a política de deadline `drop`, a saída da AuxIVA depende do tempo de cômputo medido: os overruns por cena variam de 0 a 32 entre rodadas.
- Esse é o **piso de ruído de execução** deste bloco, |ΔB| ≤ 0,003. Na MASK os overruns são raros (0 a 2 blocos por cena, iguais entre rodadas na maioria das cenas). O efeito de 10° (−0,006 a −0,009, 18/18) fica acima desse piso. O de 4° (−0,001 a −0,003) fica no limite, mas com sinal consistente em 17/18.

## Leitura para a carta de projeto

- **Erro angular admissível do template:** δ_max ≥ 10° para G ≥ 12,6 dB pelo critério da carta, e 4° pelo critério estrito com G = 12,6 e 14,5 dB. Com G = 10 dB a MASK não tem benefício nem com o template certo, então δ_max não se define.
- **Requisito de rastreamento:** um erro estático de 10° custa menos que o atraso de uma janela a mais.
  - Comparação: de 2,18 para 4,35 ms, a MASK em 14,5 dB cai de +0,024 para +0,006 (006). O erro de 10° tira 0,008.
  - Na MASK, o rastreamento da cabeça é um requisito mais folgado que a latência.
- **Tradução para movimento (ilustração, não medida):** se o template seguir o IMU com latência de controle τ, o erro em rotação de velocidade constante ω é δ = ω·τ.
  - Com τ = 20 ms, δ ≤ 10° admite ω ≤ 500°/s. Isso cobre movimentos de cabeça usuais, mas não os picos de giros rápidos.
  - A aceleração máxima não sai de um erro estático: ela depende do preditor de rastreamento, e fica para um teste com trajetória.

## Limites

- Exploratório, nas mesmas 18 cenas.
- Erro estático e no sentido de B, que é o pior sentido para a máscara. Não é uma trajetória de cabeça.
- Anecoico.
- A superfície do 007 não cobre L < 5 dB.
- O piso de ruído de execução (deadline `drop`) foi estimado pela AuxIVA, não por réplicas da MASK.
