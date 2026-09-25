import { cp, mkdir, readFile, writeFile, readdir, rm, lstat, realpath } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { renderPage } from '../components/page.js';
import { renderDirection } from '../direction/page.js';
import { renderClaridade } from '../claridade/page.js';
import { renderHome } from '../claridade/home/page.js';
import { renderSimples } from '../claridade/simples/page.js';
import { validatePricing, pricing } from '../content/pricing.js';

const root=path.resolve(fileURLToPath(new URL('..',import.meta.url)));
const output=path.join(root,'dist');
const allowed=['main.js','styles.css','styles','components','content','motion','scenes','services','assets','vendor','direction','claridade'];
validatePricing(pricing);
// This directory is generated, and can only be replaced inside this website.
if(path.dirname(output)!==root||path.basename(output)!=='dist')throw new Error('Destino de build inválido.');
try{
 const info=await lstat(output);
 if(info.isSymbolicLink()||await realpath(output)!==output)throw new Error('O destino de build não pode ser uma ligação.');
 await rm(output,{recursive:true});
}catch(error){if(error.code!=='ENOENT')throw error}
await mkdir(output,{recursive:true});
for(const item of allowed)await cp(path.join(root,item),path.join(output,item),{recursive:true});
const shell=await readFile(path.join(root,'index.html'),'utf8');
await writeFile(path.join(output,'index.html'),shell.replace('<div id="app"></div>',`<div id="app">${renderPage()}</div>`));
const directionShell=await readFile(path.join(root,'v3.html'),'utf8');
await writeFile(path.join(output,'v3.html'),directionShell.replace('<div id="direction-app"></div>',`<div id="direction-app">${renderDirection()}</div>`));
const claridadeShell=await readFile(path.join(root,'claridade.html'),'utf8');
await writeFile(path.join(output,'claridade.html'),claridadeShell.replace('<div id="claridade-app"></div>',`<div id="claridade-app">${renderClaridade()}</div>`));
const homeShell=await readFile(path.join(root,'claridade-home.html'),'utf8');
await writeFile(path.join(output,'claridade-home.html'),homeShell.replace('<div id="claridade-app"></div>',`<div id="claridade-app">${renderHome()}</div>`));
// Simplified direction, two comparable variants: the same page, A and B differ only in material.
for(const variant of ['a','b']){
 const simplesShell=await readFile(path.join(root,`claridade-simples-${variant}.html`),'utf8');
 await writeFile(path.join(output,`claridade-simples-${variant}.html`),simplesShell.replace('<div id="claridade-app"></div>',`<div id="claridade-app">${renderSimples()}</div>`));
}
async function total(dir){let bytes=0,files=0;for(const file of await readdir(dir,{withFileTypes:true})){const p=path.join(dir,file.name);if(file.isDirectory()){const t=await total(p);bytes+=t.bytes;files+=t.files}else{bytes+=(await lstat(p)).size;files++}}return {bytes,files}}
console.log(JSON.stringify({output,...await total(output),prerendered:true}));
