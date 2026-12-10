/* A page never picks colours of its own: every state takes its word, tone and icon from STATES in src/labels.ts, and
   colours live in src/styles.css. This check fails the build when a page brings its own tone map back.

   Run: npm run lint:design (CI runs it with the frontend build). */
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const pages = join(root, 'src', 'pages');

const RULES = [
  { re: /\btype\s+\w*Tone\w*\s*=/, why: 'a tone vocabulary of its own: use Tone or Presence from labels.ts' },
  { re: /Record<[^>]*\b(Tone|TileTone)\b/, why: 'a map from values to tones: add the values to STATES in labels.ts' },
  { re: /\btone:\s*['"`][a-z]+['"`]/, why: 'a tone written into an object: add the state to STATES in labels.ts and use stateOf()' },
  { re: /['"`]#[0-9a-fA-F]{3,8}['"`]/, why: 'a colour in a page: colours live in styles.css' },
];

const files = (dir) => readdirSync(dir, { withFileTypes: true })
  .flatMap((e) => (e.isDirectory() ? files(join(dir, e.name)) : /\.tsx?$/.test(e.name) ? [join(dir, e.name)] : []));

const problems = [];
for (const file of files(pages)) {
  readFileSync(file, 'utf8').split(/\r?\n/).forEach((line, i) => {
    for (const { re, why } of RULES) {
      if (re.test(line)) problems.push(`${relative(root, file)}:${i + 1}  ${why}\n    ${line.trim()}`);
    }
  });
}

if (problems.length) {
  console.error(`${problems.length} design problem(s) in src/pages:\n\n${problems.join('\n')}`);
  process.exit(1);
}
console.log('design check: no tone maps or colours in src/pages');
