/* Exporta os ícones das quatro direções para brand-lab/icons/, a partir de symbols.js (a única
   geometria). Exploração: nada disto é usado pelo site. Correr a partir de website/:
     node brand-lab/export-icons.mjs
   O teste tests/brand-lab.test.js verifica que os ficheiros continuam iguais ao que este script gera. */
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ids, flatMark, favicon, appIcon } from './symbols.js';

export function iconFiles() {
  const files = {};
  for (const id of ids) {
    files[`${id}-mark.svg`] = flatMark(id);
    files[`${id}-mark-mono.svg`] = flatMark(id, { mono: true });
    files[`${id}-mark-dark.svg`] = flatMark(id, { dark: true });
    files[`${id}-favicon-16.svg`] = favicon(id, 16);
    files[`${id}-favicon-32.svg`] = favicon(id, 32);
    files[`${id}-app-light.svg`] = appIcon(id, { uid: `app-${id}-light-` });
    files[`${id}-app-dark.svg`] = appIcon(id, { theme: 'dark', uid: `app-${id}-dark-` });
  }
  return files;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = path.join(path.dirname(fileURLToPath(import.meta.url)), 'icons');
  await mkdir(out, { recursive: true });
  const files = iconFiles();
  for (const [name, content] of Object.entries(files)) await writeFile(path.join(out, name), content + '\n');
  console.log(JSON.stringify({ out, files: Object.keys(files).length }));
}
