import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { marked } = require('marked');
const katex = require('katex');

const rootDir = path.resolve(import.meta.dirname, '..');

function loadTsClass(relPath, className) {
  let src = fs.readFileSync(path.join(rootDir, relPath), 'utf8');
  // Strip Angular decorator/imports and TypeScript type annotations for Node verification
  src = src
    .replace(/^import .*?;\r?\n/gm, '')
    .replace(/@Injectable\([\s\S]*?\)\s*/g, '')
    .replace(/export class /g, 'class ')
    .replace(/readonly\s+/g, '')
    .replace(/private\s+readonly\s+/g, '')
    .replace(/private\s+/g, '')
    .replace(/\(([^)]*)\)\s*:\s*[A-Za-z0-9_<>\[\]| ]+\s*\{/g, (_m, params) => {
      const cleanParams = params
        .split(',')
        .map((p) => p.trim().split(':')[0].trim())
        .filter(Boolean)
        .join(', ');
      return `(${cleanParams}) {`;
    })
    .replace(/:\s*(?:string|boolean|number|void|any|string\[\])\s*(=|;|\))/g, '$1')
    .replace(/\s+as\s+keyof\s+typeof\s+brackets/g, '')
    .replace(/\s+as\s+any/g, '');

  const wrapped = `${src}\nmodule.exports = ${className};`;
  const mod = { exports: {} };
  vm.runInNewContext(wrapped, { module: mod, exports: mod.exports, console, window: undefined, setTimeout });
  return new mod.exports();
}

const mathService = loadTsClass('src/app/services/math-renderer.service.ts', 'MathRendererService');
const mermaidService = loadTsClass('src/app/services/mermaid.service.ts', 'MermaidService');

// 1. Markdown GFM rendering check (marked)
marked.setOptions({ gfm: true, breaks: true, pedantic: false });
const sampleMarkdown = [
  '# Literary Analysis: Hamlet',
  '',
  '| Act | Theme | Quote |',
  '| --- | --- | --- |',
  '| Act I | Doubt | "To be, or not to be" |',
  '',
  '> *Diagram: Hamlet character relationships*',
  '',
  '```mermaid',
  'flowchart TD',
  'A["Shakespeare\'s Hamlet"] --> B["Claudius (Antagonist)"]',
  '```',
].join('\n');

const afterMermaid = mermaidService.processMermaidInMarkdown(sampleMarkdown);
assert.ok(afterMermaid.includes('<pre class="mermaid">'), 'Fenced mermaid block should normalize to <pre class="mermaid">');
assert.ok(!afterMermaid.includes('mermaid-error-message'), 'Valid mermaid with apostrophe & parentheses should pass');

const afterMath = mathService.processContent(afterMermaid);
const html = marked.parse(afterMath);
assert.ok(html.includes('<h1>Literary Analysis: Hamlet</h1>'), 'Heading should render to <h1>');
assert.ok(html.includes('<table>') && html.includes('<td>Doubt</td>'), 'GFM table should render');
assert.ok(html.includes('<blockquote>'), 'Blockquote should render');
assert.ok(html.includes('<pre class="mermaid">'), 'Mermaid <pre> tag should survive marked.parse');

// 2. LaTeX rendering checks (MathRendererService + KaTeX)
const mathMarkdown = [
  'Inline: $E = mc^2$ and table cell | $v = u + at$ |.',
  'Display:$$a^2 + b^2 = c^2$$',
  'Code should stay untouched: `$PATH` and ```bash\necho $$HOME\n```',
  '$$',
  'f(x) = \\begin{cases}',
  'x^2 & x \\ge 0 \\\\',
  '-x & x < 0',
  '\\end{cases}',
  '$$',
].join('\n');

const processedMath = mathService.processContent(mathMarkdown);
assert.ok(processedMath.includes('$$\na^2 + b^2 = c^2\n$$'), 'Display $$ delimiters must stay intact');
assert.ok(processedMath.includes('| $v = u + at$ |'), 'Table math must not be escaped');
assert.ok(processedMath.includes('`$PATH`'), 'Inline code must be protected');
assert.ok(processedMath.includes('echo $$HOME'), 'Fenced code must be protected');
assert.ok(processedMath.includes('mathjax-block cases-equation'), 'Cases block must wrap for MathJax');

const katexInline = katex.renderToString(mathService.katexOptions.preProcess('50%'), {
  ...mathService.katexOptions,
  displayMode: false,
});
assert.ok(katexInline.includes('50%'), 'KaTeX should render preProcessed percentage cleanly');

const katexDisplay = katex.renderToString('a^2 + b^2 = c^2', {
  ...mathService.katexOptions,
  displayMode: true,
});
assert.ok(katexDisplay.includes('katex-display'), 'KaTeX display mode should render');

// 3. Invalid Mermaid fallback check
const invalidMermaid = mermaidService.processMermaidInMarkdown('<pre class="mermaid">\nnotADiagram\nA --> B\n</pre>');
assert.ok(invalidMermaid.includes('mermaid-error-message'), 'Invalid mermaid type must render error message');

console.log('ALL RENDERING VERIFICATION CHECKS PASSED (marked + KaTeX + MathRendererService + MermaidService)');
