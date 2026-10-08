# Snapshot de documentação para estudo no ChatGPT

Este ramo é uma cópia documental para consulta. Foi criado diretamente de
`origin/main` em `5ff6d3c559abdcfb4085c4893225f8a71e177cd1`, com documentos
copiados da `main` local em `8dcedb6cb21b10dba31f688378d3ad838af153cc`
em 2026-10-08. Os commits de desenvolvimento posteriores a `origin/main`
não fazem parte do histórico deste ramo. O código herdado da base remota não
deve ser tomado como a implementação correspondente aos documentos mais recentes.

## Atualização

1. Confirmar os HEADs reais de `origin/main` e da `main` local, o estado das
   worktrees e a ausência de alterações locais por preservar. Registar o commit
   da `main` escolhido como fonte para que o snapshot seja reproduzível.
2. Na worktree exclusiva deste ramo, comparar a documentação do commit fonte
   com o conteúdo atual. Copiar somente caminhos Markdown explícitos e
   relevantes, sem copiar diretórios inteiros. Não importar `inbox/`,
   `work-logs/`, dados de lojas, código ou configuração de deploy.
3. Rever cada ficheiro novo ou alterado para credenciais, tokens, segredos,
   dados pessoais e dados de clientes. Verificar nomes, tipos e conteúdo no diff
   completo contra a base remota. Se houver dúvida, excluir o conteúdo e
   resolver antes de publicar.
4. Confirmar que o diff contém apenas documentação autorizada e que
   `git diff --check` passa. Criar um commit documental neste ramo; nunca fazer
   merge, rebase ou cherry-pick da `main` local. Não mexer nas worktrees do
   Dev Supervisor.
5. Revalidar o histórico e o diff final. Fazer push apenas após aprovação humana
   explícita para essa publicação. Depois, confirmar no ChatGPT que o conector
   GitHub consegue ler um ficheiro exclusivo deste ramo.

A base `origin/main` já contém `docs/project-memory/inbox/` e
`docs/project-memory/work-logs/`; este ramo não os promove a fontes canónicas.
A ligação do conector ao repositório pode expor também ficheiros herdados da
base remota.
