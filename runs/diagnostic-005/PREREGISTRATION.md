# diagnostic-005: correção da AuxIVA (salvaguarda de identidade + calibração curta) — pré-registro

Escrito e publicado **antes** de qualquer escore desta correção (07/12/2026), depois de `diagnostic-004` ter mostrado a deriva de permutação da AuxIVA em `p094-p095_-060` e `-120`.

## Aviso de exploração (declarado)

Os hiperparâmetros R, K e a duração da calibração estão sendo escolhidos **no mesmo conjunto de validação** (3 díades) em que a falha foi observada. Qualquer melhora aqui é **exploratória** e precisa de confirmação em díades novas (validação nova ou teste congelado) antes de entrar como resultado do artigo.

## Mudanças no algoritmo (código depois deste commit)

- **A. Salvaguarda causal de identidade.** Depois da primeira decisão, a cada R = 0,5 s (arredondado para cima até um hop), aplica-se a mesma regra `assign_by_spatial_templates` (margem ≥ `MARGIN_DB` = 1 dB) sobre a matriz de mistura **atualmente estimada** (`engine.mixing_matrix()`). Só usa a mistura passada e os templates de HRIR medidos; nunca stems limpos.
  - Histerese: o rótulo troca só se a permutação oposta vencer com margem ≥ 1 dB em **K = 2 reavaliações consecutivas**. Uma reavaliação ambígua mantém o rótulo vigente e zera a contagem.
  - A troca vale só para blocos ainda não emitidos.
  - Se a decisão inicial foi ambígua ou de prefixo silencioso, a mesma regra (K = 2 confiantes consecutivas) adota o primeiro rótulo.
  - Cada reavaliação (amostra, custos, margem, rótulo proposto) e cada troca ficam registradas no record.
- **B. Calibração parametrizável** (`calibration_seconds`), com o mesmo arredondamento para hop.
- **C. Compatibilidade.** O padrão (2,0 s, sem salvaguarda) continua bit-idêntico, com testes de igualdade em 512/256, 128/64 e 64/32. Novos testes: invariância de prefixo com a salvaguarda ligada (inclusive em torno de uma troca), histerese, registro das trocas e o teste existente de não acesso a stems.

## Desenho

| Configuração | Calibração | Salvaguarda |
| --- | ---: | --- |
| `REF` (existente, reaproveitada) | 2,0 s | não |
| `S2` | 2,0 s | sim |
| `S1` | 1,0 s | sim |
| `S05` | 0,5 s | sim |
| `C05` | 0,5 s | não |

- **FFT:** 64/32 (D = 96) primeiro. 128/64 (D = 192) só se a projeção total couber em ~60 min de fila; caso contrário, fica registrado como não executado.
- **Cenas e contrato:** as 18 cenas de validação, política `drop`, inferência nova por configuração. A máscara também é reinferida porque o runner sempre roda os dois métodos (desvio menor: ela serve de controle de determinismo/tempo e é idêntica em algoritmo à `REF`).
- **Grade λ para cada configuração:** `diagnose_lambda_real` com λ ∈ {1; 1,5; 2; 3; 4} e "só reforço". ORACLE_D_GATED é recalculado porque o gate muda com a calibração. ORACLE_D e ORACLE0 são recalculados e conferidos contra `diagnostic-004` (devem coincidir bit a bit).

## Endpoints

Todos para a AuxIVA, por configuração e λ:
- B (média de 18 cenas, contagem B > 0, média por díade);
- L_gate e L_est;
- número de trocas da salvaguarda por cena;
- fração de janelas de 1 s com identidade errada. Esta é diagnóstico pós-hoc com stems, **só no avaliador** (`reference_window_margins_db` < 0); o separador nunca a vê.

## Hipóteses

- **H5.** A salvaguarda (`S2` contra `REF`) elimina os intervalos de identidade errada em `p094-p095_-060` e `-120`: a fração de janelas erradas cai de ≥ 0,5 para ≤ 0,25 nas duas. Ela não cria trocas espúrias: nenhuma cena correta em `REF` passa a ter janela errada que não tinha.
- **H6.** Encurtar a calibração reduz L_gate aproximadamente na proporção do tempo sem reforço (fallback ≈ calibração/6 s), mas pode aumentar os erros iniciais de identidade (`C05` contra `S05` mostra o efeito da salvaguarda com calibração curta).
- **H7.** Com as duas mudanças (melhor entre `S1` e `S05`), a AuxIVA em D = 96 tem B > 0 em λ ≥ 2 na maioria das cenas (≥ 10/18).

## Fora do escopo

Métrica, referência, conjunto de cenas, máscara, política de nível, contrato causal.
