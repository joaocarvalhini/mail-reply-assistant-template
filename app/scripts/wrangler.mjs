// Execução do wrangler pelos scripts operacionais (registar-host.mjs,
// emitir-convite.mjs). A app não tem dependências: o wrangler corre por npx.
//
// Windows: desde o Node 18.20.2/20.12.2 (CVE-2024-27980), `execFileSync`
// recusa lançar `npx.cmd` sem `shell: true` — falha com EINVAL antes de o
// wrangler correr. `shell: true` está fora de questão: o argv leva SQL com
// aspas, e passá-lo pelo cmd.exe era abrir a porta a reinterpretação. Por
// isso, no Windows, corre-se o npx-cli.js do npm que vem com o próprio Node,
// com o executável do Node — sem shell nenhuma, argv entregue tal e qual.

import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';

// O programa e o prefixo de argv que antecedem os argumentos do wrangler.
// Puro, para os testes o poderem verificar nas duas plataformas.
export function comandoNpx({
  plataforma = process.platform, node = process.execPath, existe = existsSync,
} = {}) {
  if (plataforma !== 'win32') return { programa: 'npx', prefixo: ['wrangler'] };
  const npxCli = join(dirname(node), 'node_modules', 'npm', 'bin', 'npx-cli.js');
  if (!existe(npxCli)) {
    throw new Error(
      `npx-cli.js não encontrado junto do Node (${npxCli}). Instala o Node com o npm incluído.`,
    );
  }
  return { programa: node, prefixo: [npxCli, 'wrangler'] };
}

// `argv` são os argumentos do wrangler (sem o 'wrangler' em si). Devolve o
// stdout e lança em caso de falha. O stdout é capturado — os preflights
// precisam de o ler —, o stderr fica herdado: o operador vê o erro do
// wrangler ao vivo. Nenhum script passa segredos em argv: o SQL só leva hashes.
export function executarWrangler(argv) {
  const { programa, prefixo } = comandoNpx();
  return execFileSync(programa, [...prefixo, ...argv], {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'inherit'],
  });
}
