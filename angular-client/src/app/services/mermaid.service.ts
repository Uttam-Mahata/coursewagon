import { Injectable } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class MermaidService {
  private readonly VALID_DIAGRAM_TYPES = [
    'graph', 'flowchart', 'sequenceDiagram', 'classDiagram', 'stateDiagram',
    'stateDiagram-v2', 'erDiagram', 'journey', 'gantt', 'pie', 'quadrantChart',
    'requirementDiagram', 'gitGraph', 'c4Diagram', 'C4Context', 'C4Container',
    'C4Component', 'mindmap', 'timeline', 'xychart-beta', 'sankey-beta', 'block-beta'
  ];

  constructor() { }

  /**
   * Validates if a mermaid diagram code has proper syntax
   * @param code The mermaid diagram code to validate
   * @returns True if the code appears to be valid, false otherwise
   */
  validateMermaidCode(code: string): boolean {
    if (!code || typeof code !== 'string') {
      return false;
    }

    // Ignore leading empty lines and %% comment lines when checking diagram type
    const lines = code
      .split('\n')
      .map(l => l.trim())
      .filter(l => l.length > 0 && !l.startsWith('%%'));
    if (lines.length === 0) {
      return false;
    }

    const firstLine = lines[0];
    const hasValidStart = this.VALID_DIAGRAM_TYPES.some(type =>
      firstLine === type || firstLine.match(new RegExp(`^${type}\\b`))
    );

    if (!hasValidStart) {
      console.warn('Invalid mermaid diagram type:', firstLine);
      return false;
    }

    // Check for balanced brackets and double quotes (ignore single quotes/apostrophes in prose)
    const brackets = { '{': '}', '(': ')', '[': ']' };
    const stack: string[] = [];
    let inDoubleQuotes = false;

    for (let i = 0; i < code.length; i++) {
      const char = code[i];

      if (char === '"' && (i === 0 || code[i - 1] !== '\\')) {
        inDoubleQuotes = !inDoubleQuotes;
        continue;
      }

      if (inDoubleQuotes) continue;

      // Support Mermaid asymmetric flag nodes like A>Label] (exclude arrows like -->)
      if (char === '>' && i > 0 && /[A-Za-z0-9_]/.test(code[i - 1])) {
        const lineEnd = code.indexOf('\n', i);
        const restOfLine = lineEnd === -1 ? code.slice(i + 1) : code.slice(i + 1, lineEnd);
        if (restOfLine.includes(']') && !restOfLine.trimStart().startsWith('=')) {
          stack.push(']');
          continue;
        }
      }

      if ('{(['.includes(char)) {
        stack.push(brackets[char as keyof typeof brackets]);
      } else if ('})]'.includes(char)) {
        if (stack.pop() !== char) {
          console.warn('Unbalanced brackets in mermaid diagram');
          return false;
        }
      }
    }

    if (stack.length > 0 || inDoubleQuotes) {
      console.warn('Unclosed brackets or quotes in mermaid diagram');
      return false;
    }

    return true;
  }

  /**
   * Normalize fenced ```mermaid blocks and validate mermaid diagrams in markdown.
   * @param markdownContent The markdown content containing mermaid diagrams
   * @returns Processed markdown with error handling for diagrams
   */
  processMermaidInMarkdown(markdownContent: string): string {
    if (!markdownContent) return '';

    const normalized = markdownContent.replace(
      /```mermaid[ \t]*\r?\n([\s\S]*?)```/gi,
      (_match, diagramCode) => `<pre class="mermaid">\n${diagramCode.trim()}\n</pre>`
    );

    return normalized.replace(
      /<pre class="mermaid">([\s\S]*?)<\/pre>/g,
      (_match, diagramCode) => {
        const trimmedCode = diagramCode.trim();

        if (this.validateMermaidCode(trimmedCode)) {
          return `<pre class="mermaid">\n${trimmedCode}\n</pre>`;
        }

        return '<div class="mermaid-error-message">Diagram cannot be displayed due to syntax errors</div>';
      }
    );
  }
}
