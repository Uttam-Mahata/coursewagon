import { TestBed } from '@angular/core/testing';
import { MathRendererService } from './math-renderer.service';

describe('MathRendererService', () => {
  let service: MathRendererService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(MathRendererService);
  });

  it('preserves display $$...$$ delimiters without corrupting to single $', () => {
    const input = 'Energy equation:$$E = mc^2$$End.';
    const output = service.processContent(input);
    expect(output).toContain('$$\nE = mc^2\n$$');
    expect(output).not.toContain('$\nE = mc^2\n$');
  });

  it('does not escape valid inline math inside Markdown tables', () => {
    const input = '| Variable | Formula |\n| --- | --- |\n| Velocity | $v = u + at$ |';
    const output = service.processContent(input);
    expect(output).toContain('| $v = u + at$ |');
    expect(output).not.toContain('\\$v');
  });

  it('keeps fenced code blocks, inline code, and mermaid blocks untouched', () => {
    const input = [
      'Inline code `$PATH` and `$$not_math$$`.',
      '```bash',
      'echo "$HOME" $$',
      '```',
      '<pre class="mermaid">',
      'flowchart LR',
      'A["Cost $50"] --> B["End"]',
      '</pre>',
      'Actual math: $a^2 + b^2 = c^2$.',
    ].join('\n');

    const output = service.processContent(input);
    expect(output).toContain('`$PATH`');
    expect(output).toContain('`$$not_math$$`');
    expect(output).toContain('echo "$HOME" $$');
    expect(output).toContain('A["Cost $50"] --> B["End"]');
    expect(output).toContain('$a^2 + b^2 = c^2$');
  });

  it('wraps multiline equations and \\begin{cases} in mathjax-block with intact $$', () => {
    const input = [
      '$$',
      'f(x) = \\begin{cases}',
      'x^2 & x \\ge 0 \\\\',
      '-x & x < 0',
      '\\end{cases}',
      '$$',
    ].join('\n');

    const output = service.processContent(input);
    expect(output).toContain('<div class="mathjax-block cases-equation tex2jax_process">');
    expect(output).toContain('$$');
    expect(output).toContain('\\begin{cases}');
  });

  it('escapes trailing bare percentage in katexOptions.preProcess', () => {
    expect(service.katexOptions.preProcess('50%')).toBe('50\\%');
    expect(service.katexOptions.preProcess('10\\%')).toBe('10\\%');
  });
});
