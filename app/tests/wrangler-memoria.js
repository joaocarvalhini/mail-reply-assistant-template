// Um `wrangler d1 execute` falso para os scripts operacionais: recebe o argv
// que o script mandaria ao wrangler, corre o `--command` contra a D1 em
// memória da base nomeada (SQL real, node:sqlite) e devolve o que o
// `--json` do wrangler devolve — [{ results, success, meta }].
//
// Serve para provar os scripts ponta a ponta sem wrangler nem Cloudflare: o
// SQL que eles geram é o que a base real receberia. Guarda também todo o argv
// visto, para os testes provarem que nenhum segredo lá entrou.

export function wranglerMemoria(bases) {
  const argvVistos = [];
  function executar(argv) {
    argvVistos.push(argv);
    const [d1, execute, base] = argv;
    if (d1 !== 'd1' || execute !== 'execute') throw new Error(`comando não suportado: ${argv.join(' ')}`);
    const db = bases[base];
    if (!db) throw new Error(`base desconhecida: ${base}`);
    const indice = argv.indexOf('--command');
    if (indice === -1) throw new Error('sem --command');
    const sql = argv[indice + 1];
    const statement = db.sqlite.prepare(sql);
    const results = /^\s*(SELECT|PRAGMA)\b/i.test(sql) ? statement.all() : (statement.run(), []);
    return JSON.stringify([{ results, success: true, meta: {} }]);
  }
  return { executar, argvVistos };
}
