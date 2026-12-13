import { Injectable } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class MathRendererService {
  
  readonly katexOptions = {
    throwOnError: false,
    preProcess: (equation: string): string => {
      // Preserve comments with a line terminator. Treat bare percentages on
      // the final line as literal text so they cannot swallow the equation.
      const lastLine = equation.lastIndexOf('\n') + 1;
      return equation.slice(0, lastLine)
        + equation.slice(lastLine).replace(/(?<!\\)((?:\\\\)*)%/g, '$1\\%');
    },
  };

  /**
   * Process markdown content to handle math expressions
   * Uses a mixed approach:
   * - KaTeX for inline and simple equations
   * - MathJax for multiline/complex equations
   * 
   * @param content Markdown content with LaTeX expressions
   * @returns Processed content
   */
  processContent(content: string): string {
    if (!content) return '';

    // 1. Protect fenced code blocks, <pre class="mermaid"> blocks, and inline code
    const protectedBlocks: string[] = [];
    const protect = (segment: string): string => {
      const token = `___PROTECTED_BLOCK_${protectedBlocks.length}___`;
      protectedBlocks.push(segment);
      return token;
    };

    let processed = content
      .replace(/```[\s\S]*?```/g, (m) => protect(m))
      .replace(/<pre class="mermaid">[\s\S]*?<\/pre>/g, (m) => protect(m))
      .replace(/`[^`\n]+`/g, (m) => protect(m));

    // 2. Preserve escaped dollar signs
    processed = processed.replace(/\\\$/g, '___ESCAPED_DOLLAR___');

    // 3. Special handling for cases/piecewise functions (use callback to keep $$ intact)
    processed = this.processCasesEquations(processed);

    // 4. Wrap multiline $$...$$ equations for MathJax (avoiding double-wrapping cases)
    processed = processed.replace(/\$\$([\s\S]*?)\$\$/g, (match, equation) => {
      if (equation.includes('\\begin{cases}')) {
        return match;
      }
      if (equation.includes('\n')) {
        return `<div class="mathjax-block tex2jax_process">\n$$${equation}$$\n</div>`;
      }
      return match;
    });

    // 5. Ensure display $$...$$ blocks sit on their own lines (using callbacks so $$ stays $$)
    processed = processed
      .replace(/([^\n])\$\$/g, (_m, prev) => `${prev}\n$$`)
      .replace(/\$\$([^\n])/g, (_m, next) => `$$\n${next}`)
      .replace(/\n{3,}/g, '\n\n');

    // 6. Restore escaped dollar signs and protected code/mermaid blocks
    processed = processed.replace(/___ESCAPED_DOLLAR___/g, '\\$');
    processed = processed.replace(
      /___PROTECTED_BLOCK_(\d+)___/g,
      (_m, idx) => protectedBlocks[Number(idx)] ?? ''
    );

    return processed;
  }

  /**
   * Special processing for cases/piecewise functions which are common in fuzzy logic
   * @param content Content to process
   * @returns Processed content with properly formatted cases
   */
  private processCasesEquations(content: string): string {
    return content.replace(
      /\$\$([\s\S]*?\\begin\{cases\}[\s\S]*?\\end\{cases\}[\s\S]*?)\$\$/g,
      (_match, equation) =>
        `<div class="mathjax-block cases-equation tex2jax_process">\n$$${equation}$$\n</div>`
    );
  }
  
  /**
   * Manually trigger MathJax rendering after component updates
   * This should be called in ngAfterViewInit or after content changes
   */
  renderMathJax(): void {
    if (typeof window !== 'undefined' && (window as any).MathJax) {
      const MathJax = (window as any).MathJax;
      setTimeout(() => {
        MathJax.typesetPromise && MathJax.typesetPromise();
      }, 100);
    }
  }
} 