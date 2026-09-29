// Adaptador de testes: uma D1 em memória sobre node:sqlite, com a interface
// do binding D1 (prepare/bind/run/first/all). As migrations, o ledger e os
// testes de isolamento correm assim contra SQL real, em vez de um falso por
// tabela que só conhece as queries de hoje.
//
// Duas bases, como em produção (§3.8): a APP D1 das migrations de app/, e a
// INTAKE D1 das migrations do website — o control plane lê lá o onboarding
// que o convite carrega, e o schema é o mesmo ficheiro que o website aplica.

import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';

const RAIZ_APP = dirname(dirname(fileURLToPath(import.meta.url)));
const RAIZ_WEBSITE = join(dirname(RAIZ_APP), 'website');

function migracoesDe(raiz) {
  const pasta = join(raiz, 'migrations');
  return readdirSync(pasta).filter((f) => f.endsWith('.sql')).sort()
    .map((f) => join(pasta, f));
}

export function ficheirosMigracao() {
  return migracoesDe(RAIZ_APP);
}

// Comentários `--` fora antes de cortar por ';': há prosa com pontos e
// vírgulas nos cabeçalhos. O SQL das migrations não usa '--' nem ';'
// dentro de literais.
function statementsDe(ficheiro) {
  const sql = readFileSync(ficheiro, 'utf8');
  const semComentarios = sql.split('\n')
    .map((linha) => {
      const i = linha.indexOf('--');
      return i === -1 ? linha : linha.slice(0, i);
    })
    .join('\n');
  return semComentarios.split(';').map((s) => s.trim()).filter(Boolean);
}

export function aplicarMigracoes(sqlite, ficheiros = ficheirosMigracao()) {
  for (const ficheiro of ficheiros) {
    for (const statement of statementsDe(ficheiro)) {
      try {
        sqlite.exec(statement);
      } catch (erro) {
        // ALTER TABLE ADD COLUMN não tem IF NOT EXISTS em SQLite: em
        // re-aplicação manual, «duplicate column name» é a prova de que a
        // coluna já existe — equivalente ao IF NOT EXISTS das outras
        // statements. Qualquer outro erro continua a falhar alto.
        if (!/duplicate column name/i.test(erro.message)) throw erro;
      }
    }
  }
}

// Semântica ESTRITA de produção para os testes de migration: qualquer erro
// aborta e nada é engolido. É com isto que se prova que uma migration falha
// limpa — sem depender do «duplicate column name» tolerado acima, que existe
// só para a re-aplicação idempotente da suite.
export function aplicarFicheiroEstrito(sqlite, ficheiro) {
  for (const statement of statementsDe(ficheiro)) sqlite.exec(statement);
}

export function ficheiroMigracao(nome) {
  const ficheiro = ficheirosMigracao().find((f) => f.endsWith(nome));
  if (!ficheiro) throw new Error(`migration não encontrada: ${nome}`);
  return ficheiro;
}

export function d1Memoria({ migrar = true } = {}) {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec('PRAGMA foreign_keys = ON');
  if (migrar) aplicarMigracoes(sqlite);
  return adaptar(sqlite);
}

// A INTAKE D1 do website, com o schema real de website/migrations. É só de
// leitura para o control plane; os testes escrevem nela para montar o
// onboarding que o convite carrega.
export function d1IntakeMemoria() {
  const sqlite = new DatabaseSync(':memory:');
  aplicarMigracoes(sqlite, migracoesDe(RAIZ_WEBSITE));
  return adaptar(sqlite);
}

function adaptar(sqlite) {
  return {
    sqlite,
    prepare(sql) {
      return {
        args: [],
        bind(...args) { this.args = args; return this; },
        async run() {
          const resultado = sqlite.prepare(sql).run(...this.args);
          return {
            success: true,
            meta: { changes: Number(resultado.changes), last_row_id: Number(resultado.lastInsertRowid) },
          };
        },
        async first() {
          return sqlite.prepare(sql).get(...this.args) ?? null;
        },
        async all() {
          return { results: sqlite.prepare(sql).all(...this.args) };
        },
      };
    },
    // Como a D1: tudo-ou-nada. Se uma statement falha, as anteriores do
    // mesmo batch fazem rollback — é isso que torna SETTLE + RELEASE
    // atómicos na liquidação.
    async batch(statements) {
      sqlite.exec('BEGIN');
      const resultados = [];
      try {
        for (const statement of statements) resultados.push(await statement.run());
        sqlite.exec('COMMIT');
        return resultados;
      } catch (erro) {
        sqlite.exec('ROLLBACK');
        throw erro;
      }
    },
  };
}
