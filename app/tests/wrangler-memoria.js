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
    const statements = sql.split(';').map((parte) => parte.trim()).filter(Boolean);
    if (!argv.includes('--json') || statements.length === 0) throw new Error('esperado --json e SQL');
    db.sqlite.exec('BEGIN');
    try {
      const respostas = statements.map((parte) => {
        const statement = db.sqlite.prepare(parte);
        const devolveLinhas = /^\s*(SELECT|PRAGMA)\b/i.test(parte) || /\bRETURNING\b/i.test(parte);
        const results = devolveLinhas ? statement.all() : (statement.run(), []);
        return { results, success: true, meta: { changes: /^\s*(SELECT|PRAGMA)\b/i.test(parte) ? 0 : results.length } };
      });
      db.sqlite.exec('COMMIT');
      return JSON.stringify(respostas);
    } catch (erro) {
      db.sqlite.exec('ROLLBACK');
      throw erro;
    }
  }
  return { executar, argvVistos };
}
