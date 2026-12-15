// Packs Paper Studio's 17 script files into ONE small file and its 4 style sheets into one, so the Questions
// page makes 2 requests instead of 21. Runs automatically before "npm run build" (and "npm run dev").
import { rolldown } from 'rolldown';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../public/paper-studio');
mkdirSync(path.join(root, 'bundle'), { recursive: true });

const bundle = await rolldown({ input: path.join(root, 'js/app.js'), logLevel: 'warn' });
await bundle.write({ file: path.join(root, 'bundle/app.js'), format: 'esm', minify: true });
await bundle.close();

const css = ['app', 'paper', 'tests', 'embedded']
  .map((n) => readFileSync(path.join(root, `css/${n}.css`), 'utf8'))
  .join('\n')
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .replace(/\s*\n\s*/g, '\n');
writeFileSync(path.join(root, 'bundle/app.css'), css);
console.log('Paper Studio bundled.');
