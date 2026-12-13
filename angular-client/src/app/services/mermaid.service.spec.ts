import { TestBed } from '@angular/core/testing';
import { MermaidService } from './mermaid.service';

describe('MermaidService', () => {
  let service: MermaidService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(MermaidService);
  });

  it('normalizes fenced ```mermaid blocks to <pre class="mermaid">', () => {
    const md = 'Intro\n```mermaid\nflowchart TD\nA["Start"] --> B["End"]\n```\nOutro';
    const out = service.processMermaidInMarkdown(md);
    expect(out).toContain('<pre class="mermaid">\nflowchart TD\nA["Start"] --> B["End"]\n</pre>');
    expect(out).not.toContain('```mermaid');
  });

  it('accepts stateDiagram-v2, timeline, sequenceDiagram, apostrophes, and asymmetric flags', () => {
    expect(service.validateMermaidCode('stateDiagram-v2\n[*] --> Active')).toBeTrue();
    expect(service.validateMermaidCode('timeline\n1600 : "Shakespeare\'s Hamlet"')).toBeTrue();
    expect(service.validateMermaidCode('flowchart LR\nA[Don\'t stop] --> B>Flag]')).toBeTrue();
    expect(service.validateMermaidCode('%% comment\nsequenceDiagram\nAlice->>Bob: Hi')).toBeTrue();
  });

  it('replaces invalid diagram syntax with error message fallback', () => {
    const md = '<pre class="mermaid">\nunknownType\nA -> B\n</pre>';
    const out = service.processMermaidInMarkdown(md);
    expect(out).toContain('mermaid-error-message');

    expect(service.validateMermaidCode('flowchart TD\nA[Unclosed --> B')).toBeFalse();
  });
});
