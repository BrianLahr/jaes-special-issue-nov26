# Proveniência

- Origem: `BrianLahr/mestrado-eesc`, branch `research/cec2-pilot-audit-2026-11-24`, commit `17777fcf5ecb09195b527b745558482a07820f02`.
- `cec2_benchmark/**` corresponde a `jaes_causal_separation/**` do commit de origem, preservado como snapshot, exceto o nome da pasta.
- `notebooks/**` corresponde aos notebooks de mesmo nome sob `notebooks/**` do commit de origem. O índice no README distingue experimentos, não demonstra execução.
- Checkpoint `notebooks/ears_kemar_tcn_causal_best.pt` **não foi copiado**: no Git, esse caminho é um pointer LFS de 132 bytes, enquanto o arquivo materializado no PC do pesquisador tem aproximadamente 2,61 MB. Para reproduzir, clone o repo de origem no commit citado e execute `git lfs pull`. Antes de transportar o modelo para este repo, validar integridade, procedência de treinamento, condições de uso e espaço LFS.
- `KEMAR_s.sofa` (MMHR-HRIR), EARS e CEC2 ficam nos discos do pesquisador, fora do controle de versão. Não embutir áudios, SOFA, resultados brutos ou cache em commits.
- O [HeadTrack do portfolio](https://github.com/BrianLahr/my-portfolio/tree/main/headtrack) integra checkpoint, HRIR, áudio pré-gravado e orientação do telefone. Está fora deste snapshot por ser outra aplicação e possuir histórico/implantação próprios. Integração futura requer benchmark de latência e qualidade separado.

Para migração com história por caminho, usar `git filter-repo` ou `git subtree split` com verificação de LFS em vez de afirmar que esta cópia preserva `git blame`. Esta consolidação registra explicitamente o commit original e mantém arquivos de fonte, mas um novo repositório iniciado com um commit de importação terá história local nova.
