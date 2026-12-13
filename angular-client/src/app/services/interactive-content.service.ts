import { Injectable } from '@angular/core';

type SandboxLanguage = 'python' | 'javascript';

interface SandboxRunResult {
  stdout: string;
  stderr: string;
  timedOut?: boolean;
  durationMs: number;
}

declare global {
  interface Window {
    loadPyodide?: (config?: { indexURL?: string }) => Promise<any>;
  }
}

const PYODIDE_INDEX_URL = 'https://cdn.jsdelivr.net/pyodide/v0.27.4/full/';
const PYODIDE_SCRIPT_URL = `${PYODIDE_INDEX_URL}pyodide.js`;
const JS_EXECUTION_TIMEOUT_MS = 5000;

@Injectable({
  providedIn: 'root'
})
export class InteractiveContentService {
  private pyodidePromise: Promise<any> | null = null;
  private activeModalCleanup: (() => void) | null = null;
  private stylesInjected = false;

  /**
   * Attaches a subtle zoom/SVG-export toolbar and click-to-zoom handler
   * to all rendered Mermaid SVG diagrams within the container.
   */
  enhanceMermaidDiagrams(container: HTMLElement | null): void {
    if (!container || typeof document === 'undefined') {
      return;
    }

    this.ensureStyles();

    const svgs = container.querySelectorAll<SVGSVGElement>('.mermaid svg');
    svgs.forEach((svg, index) => {
      if (svg.getAttribute('data-mermaid-enhanced') === 'true') {
        return;
      }

      const host = (svg.closest('.mermaid') as HTMLElement | null) || svg.parentElement;
      if (!host) {
        return;
      }

      svg.setAttribute('data-mermaid-enhanced', 'true');
      host.classList.add('cw-mermaid-host');
      svg.style.cursor = 'zoom-in';
      svg.setAttribute('title', 'Click to zoom and pan diagram');

      const toolbar = document.createElement('div');
      toolbar.className = 'cw-mermaid-toolbar';

      const zoomBtn = document.createElement('button');
      zoomBtn.type = 'button';
      zoomBtn.className = 'cw-mermaid-btn';
      zoomBtn.textContent = 'Zoom';
      zoomBtn.title = 'Open interactive zoom & pan view';
      zoomBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        this.openMermaidModal(svg, `diagram-${index + 1}.svg`);
      });

      const downloadBtn = document.createElement('button');
      downloadBtn.type = 'button';
      downloadBtn.className = 'cw-mermaid-btn';
      downloadBtn.textContent = 'SVG';
      downloadBtn.title = 'Download diagram as SVG';
      downloadBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        this.downloadSvg(svg, `diagram-${index + 1}.svg`);
      });

      toolbar.appendChild(zoomBtn);
      toolbar.appendChild(downloadBtn);
      host.appendChild(toolbar);

      svg.addEventListener('click', () => {
        this.openMermaidModal(svg, `diagram-${index + 1}.svg`);
      });
    });
  }

  /**
   * Detects runnable Python and JavaScript code blocks inside the container
   * and attaches an inline Run button + output console.
   */
  enhanceCodeBlocks(container: HTMLElement | null): void {
    if (!container || typeof document === 'undefined') {
      return;
    }

    this.ensureStyles();

    const codeElements = container.querySelectorAll<HTMLElement>('pre > code');
    codeElements.forEach((codeEl) => {
      const preEl = codeEl.parentElement as HTMLPreElement | null;
      if (!preEl || preEl.getAttribute('data-sandbox-enhanced') === 'true') {
        return;
      }

      const language = this.detectLanguage(codeEl, preEl);
      if (!language) {
        return;
      }

      preEl.setAttribute('data-sandbox-enhanced', 'true');

      const wrapper = document.createElement('div');
      wrapper.className = 'cw-code-sandbox';

      const header = document.createElement('div');
      header.className = 'cw-sandbox-header';

      const badge = document.createElement('span');
      badge.className = 'cw-sandbox-lang';
      badge.textContent = language === 'python' ? 'Python (Pyodide)' : 'JavaScript (Sandbox)';

      const actions = document.createElement('div');
      actions.className = 'cw-sandbox-actions';

      const clearBtn = document.createElement('button');
      clearBtn.type = 'button';
      clearBtn.className = 'cw-sandbox-btn cw-sandbox-btn-secondary';
      clearBtn.textContent = 'Clear';
      clearBtn.style.display = 'none';

      const runBtn = document.createElement('button');
      runBtn.type = 'button';
      runBtn.className = 'cw-sandbox-btn cw-sandbox-btn-primary';
      runBtn.textContent = 'Run';

      actions.appendChild(clearBtn);
      actions.appendChild(runBtn);
      header.appendChild(badge);
      header.appendChild(actions);

      const outputPanel = document.createElement('div');
      outputPanel.className = 'cw-sandbox-output';
      outputPanel.style.display = 'none';

      const outputStatus = document.createElement('div');
      outputStatus.className = 'cw-sandbox-status';

      const outputBody = document.createElement('pre');
      outputBody.className = 'cw-sandbox-console';

      outputPanel.appendChild(outputStatus);
      outputPanel.appendChild(outputBody);

      const parent = preEl.parentNode;
      if (!parent) {
        return;
      }
      parent.insertBefore(wrapper, preEl);
      wrapper.appendChild(header);
      wrapper.appendChild(preEl);
      wrapper.appendChild(outputPanel);

      clearBtn.addEventListener('click', () => {
        outputPanel.style.display = 'none';
        outputBody.textContent = '';
        outputStatus.textContent = '';
        clearBtn.style.display = 'none';
      });

      runBtn.addEventListener('click', async () => {
        const sourceCode = codeEl.textContent || '';
        runBtn.disabled = true;
        runBtn.textContent = 'Running...';
        outputPanel.style.display = 'block';
        clearBtn.style.display = 'inline-flex';
        outputBody.textContent = '';
        outputBody.classList.remove('cw-sandbox-has-error');

        if (language === 'python' && !this.pyodidePromise) {
          outputStatus.textContent = 'Loading Python runtime (Pyodide)...';
        } else {
          outputStatus.textContent = 'Executing...';
        }

        try {
          const result = language === 'javascript'
            ? await this.runJavaScript(sourceCode)
            : await this.runPython(sourceCode);

          const lines: string[] = [];
          if (result.stdout) {
            lines.push(result.stdout);
          }
          if (result.stderr) {
            lines.push(result.stderr);
            outputBody.classList.add('cw-sandbox-has-error');
          }
          if (lines.length === 0) {
            lines.push('(No output)');
          }

          outputBody.textContent = lines.join('\n');
          if (result.timedOut) {
            outputStatus.textContent = `Timed out (${result.durationMs} ms)`;
          } else if (result.stderr) {
            outputStatus.textContent = `Completed with errors (${result.durationMs} ms)`;
          } else {
            outputStatus.textContent = `Completed (${result.durationMs} ms)`;
          }
        } catch (err: any) {
          outputBody.classList.add('cw-sandbox-has-error');
          outputBody.textContent = err?.message || String(err);
          outputStatus.textContent = 'Execution failed';
        } finally {
          runBtn.disabled = false;
          runBtn.textContent = 'Run';
        }
      });
    });
  }

  /**
   * Closes any open Mermaid modal overlay.
   */
  closeModal(): void {
    if (this.activeModalCleanup) {
      this.activeModalCleanup();
      this.activeModalCleanup = null;
    }
  }

  private detectLanguage(codeEl: HTMLElement, preEl: HTMLElement): SandboxLanguage | null {
    const classNames = `${codeEl.className || ''} ${preEl.className || ''}`.toLowerCase();
    if (/\b(?:language|lang)-(?:python|py)\b/.test(classNames)) {
      return 'python';
    }
    if (/\b(?:language|lang)-(?:javascript|js)\b/.test(classNames)) {
      return 'javascript';
    }
    return null;
  }

  private runJavaScript(code: string): Promise<SandboxRunResult> {
    const startedAt = performance.now();
    return new Promise<SandboxRunResult>((resolve) => {
      const runId = `js-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
      const stdoutLines: string[] = [];
      const stderrLines: string[] = [];
      let finished = false;

      const iframe = document.createElement('iframe');
      iframe.setAttribute('sandbox', 'allow-scripts');
      iframe.style.display = 'none';

      const cleanup = () => {
        window.removeEventListener('message', onMessage);
        clearTimeout(timeoutId);
        if (iframe.parentNode) {
          iframe.parentNode.removeChild(iframe);
        }
      };

      const finish = (timedOut = false) => {
        if (finished) {
          return;
        }
        finished = true;
        cleanup();
        if (timedOut) {
          stderrLines.push(`Execution timed out after ${JS_EXECUTION_TIMEOUT_MS / 1000}s.`);
        }
        resolve({
          stdout: stdoutLines.join('\n'),
          stderr: stderrLines.join('\n'),
          timedOut,
          durationMs: Math.round(performance.now() - startedAt)
        });
      };

      const onMessage = (event: MessageEvent) => {
        if (event.source !== iframe.contentWindow) {
          return;
        }
        const data = event.data;
        if (!data || data.type !== 'cw-js-sandbox' || data.runId !== runId) {
          return;
        }
        if (data.event === 'stdout') {
          stdoutLines.push(String(data.text ?? ''));
        } else if (data.event === 'stderr') {
          stderrLines.push(String(data.text ?? ''));
        } else if (data.event === 'done') {
          finish(false);
        }
      };

      const timeoutId = window.setTimeout(() => finish(true), JS_EXECUTION_TIMEOUT_MS);
      window.addEventListener('message', onMessage);

      const escapedCode = JSON.stringify(code);
      const escapedRunId = JSON.stringify(runId);

      iframe.srcdoc = `<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body>
<script>
(function() {
  var runId = ${escapedRunId};
  function formatArg(arg) {
    if (typeof arg === 'string') return arg;
    try {
      return JSON.stringify(arg, null, 2);
    } catch (e) {
      return String(arg);
    }
  }
  function send(event, text) {
    parent.postMessage({ type: 'cw-js-sandbox', runId: runId, event: event, text: text }, '*');
  }
  console.log = function() {
    send('stdout', Array.prototype.slice.call(arguments).map(formatArg).join(' '));
  };
  console.info = console.log;
  console.warn = function() {
    send('stderr', '[warn] ' + Array.prototype.slice.call(arguments).map(formatArg).join(' '));
  };
  console.error = function() {
    send('stderr', Array.prototype.slice.call(arguments).map(formatArg).join(' '));
  };
  window.onerror = function(msg, _src, line, col) {
    send('stderr', msg + (line ? ' (line ' + line + (col ? ':' + col : '') + ')' : ''));
  };
  window.addEventListener('unhandledrejection', function(e) {
    send('stderr', 'Unhandled Promise Rejection: ' + formatArg(e.reason));
  });
  try {
    var result = (0, eval)(${escapedCode});
    if (result && typeof result.then === 'function') {
      result.then(function(val) {
        if (val !== undefined) send('stdout', formatArg(val));
        send('done', '');
      }, function(err) {
        send('stderr', err && err.stack ? err.stack : String(err));
        send('done', '');
      });
    } else {
      send('done', '');
    }
  } catch (err) {
    send('stderr', err && err.stack ? err.stack : String(err));
    send('done', '');
  }
})();
</script>
</body>
</html>`;

      document.body.appendChild(iframe);
    });
  }

  private async runPython(code: string): Promise<SandboxRunResult> {
    const startedAt = performance.now();
    const pyodide = await this.loadPyodideRuntime();

    pyodide.globals.set('__cw_user_code__', code);
    const runnerScript = `
import io, sys, traceback
from contextlib import redirect_stdout, redirect_stderr

_cw_out = io.StringIO()
_cw_err = io.StringIO()
_cw_ns = {}

with redirect_stdout(_cw_out), redirect_stderr(_cw_err):
    try:
        exec(__cw_user_code__, _cw_ns)
    except Exception:
        traceback.print_exc()

(_cw_out.getvalue(), _cw_err.getvalue())
`;

    const resultProxy = await pyodide.runPythonAsync(runnerScript);
    const [stdout, stderr] = resultProxy.toJs ? resultProxy.toJs() : resultProxy;
    if (resultProxy && typeof resultProxy.destroy === 'function') {
      resultProxy.destroy();
    }

    return {
      stdout: String(stdout || '').trimEnd(),
      stderr: String(stderr || '').trimEnd(),
      durationMs: Math.round(performance.now() - startedAt)
    };
  }

  private loadPyodideRuntime(): Promise<any> {
    if (this.pyodidePromise) {
      return this.pyodidePromise;
    }

    this.pyodidePromise = new Promise<any>((resolve, reject) => {
      const initPyodide = () => {
        if (!window.loadPyodide) {
          this.pyodidePromise = null;
          reject(new Error('Pyodide script loaded, but loadPyodide is unavailable.'));
          return;
        }
        window.loadPyodide({ indexURL: PYODIDE_INDEX_URL }).then(resolve).catch((err) => {
          this.pyodidePromise = null;
          reject(err);
        });
      };

      if (window.loadPyodide) {
        initPyodide();
        return;
      }

      const existingScript = document.querySelector<HTMLScriptElement>(`script[src="${PYODIDE_SCRIPT_URL}"]`);
      if (existingScript) {
        existingScript.addEventListener('load', initPyodide, { once: true });
        existingScript.addEventListener('error', () => {
          this.pyodidePromise = null;
          reject(new Error('Failed to load Pyodide from CDN.'));
        }, { once: true });
        return;
      }

      const script = document.createElement('script');
      script.src = PYODIDE_SCRIPT_URL;
      script.async = true;
      script.onload = initPyodide;
      script.onerror = () => {
        this.pyodidePromise = null;
        reject(new Error('Failed to load Pyodide from CDN.'));
      };
      document.head.appendChild(script);
    });

    return this.pyodidePromise;
  }

  private openMermaidModal(sourceSvg: SVGSVGElement, filename: string): void {
    this.closeModal();

    let scale = 1;
    let panX = 0;
    let panY = 0;
    let isDragging = false;
    let dragStartX = 0;
    let dragStartY = 0;

    const backdrop = document.createElement('div');
    backdrop.className = 'cw-mermaid-modal-backdrop';
    backdrop.setAttribute('role', 'dialog');
    backdrop.setAttribute('aria-modal', 'true');
    backdrop.setAttribute('aria-label', 'Mermaid Diagram Viewer');

    const dialog = document.createElement('div');
    dialog.className = 'cw-mermaid-modal-dialog';

    const header = document.createElement('div');
    header.className = 'cw-mermaid-modal-header';

    const title = document.createElement('span');
    title.className = 'cw-mermaid-modal-title';
    title.textContent = 'Diagram Viewer';

    const controls = document.createElement('div');
    controls.className = 'cw-mermaid-modal-controls';

    const zoomOutBtn = document.createElement('button');
    zoomOutBtn.type = 'button';
    zoomOutBtn.className = 'cw-mermaid-modal-btn';
    zoomOutBtn.textContent = '−';
    zoomOutBtn.title = 'Zoom out';

    const zoomLabel = document.createElement('span');
    zoomLabel.className = 'cw-mermaid-modal-zoom-label';
    zoomLabel.textContent = '100%';

    const zoomInBtn = document.createElement('button');
    zoomInBtn.type = 'button';
    zoomInBtn.className = 'cw-mermaid-modal-btn';
    zoomInBtn.textContent = '+';
    zoomInBtn.title = 'Zoom in';

    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.className = 'cw-mermaid-modal-btn';
    resetBtn.textContent = 'Reset';

    const downloadBtn = document.createElement('button');
    downloadBtn.type = 'button';
    downloadBtn.className = 'cw-mermaid-modal-btn cw-mermaid-modal-btn-primary';
    downloadBtn.textContent = 'Download SVG';

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'cw-mermaid-modal-btn';
    closeBtn.textContent = '✕';
    closeBtn.title = 'Close (Esc)';

    controls.append(zoomOutBtn, zoomLabel, zoomInBtn, resetBtn, downloadBtn, closeBtn);
    header.append(title, controls);

    const stage = document.createElement('div');
    stage.className = 'cw-mermaid-modal-stage';

    const canvas = document.createElement('div');
    canvas.className = 'cw-mermaid-modal-canvas';

    const clonedSvg = sourceSvg.cloneNode(true) as SVGSVGElement;
    clonedSvg.removeAttribute('data-mermaid-enhanced');
    clonedSvg.style.cursor = 'inherit';
    clonedSvg.style.maxWidth = 'none';
    clonedSvg.style.height = 'auto';
    canvas.appendChild(clonedSvg);
    stage.appendChild(canvas);

    dialog.append(header, stage);
    backdrop.appendChild(dialog);

    const applyTransform = () => {
      canvas.style.transform = `translate(${panX}px, ${panY}px) scale(${scale})`;
      zoomLabel.textContent = `${Math.round(scale * 100)}%`;
    };

    const setScale = (nextScale: number) => {
      scale = Math.min(5, Math.max(0.25, Number(nextScale.toFixed(2))));
      applyTransform();
    };

    zoomInBtn.addEventListener('click', () => setScale(scale * 1.25));
    zoomOutBtn.addEventListener('click', () => setScale(scale / 1.25));
    resetBtn.addEventListener('click', () => {
      scale = 1;
      panX = 0;
      panY = 0;
      applyTransform();
    });
    downloadBtn.addEventListener('click', () => this.downloadSvg(sourceSvg, filename));

    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.15 : 0.87;
      setScale(scale * factor);
    };
    stage.addEventListener('wheel', onWheel, { passive: false });

    const onPointerDown = (event: PointerEvent) => {
      isDragging = true;
      dragStartX = event.clientX - panX;
      dragStartY = event.clientY - panY;
      stage.classList.add('cw-dragging');
      stage.setPointerCapture(event.pointerId);
    };

    const onPointerMove = (event: PointerEvent) => {
      if (!isDragging) {
        return;
      }
      panX = event.clientX - dragStartX;
      panY = event.clientY - dragStartY;
      applyTransform();
    };

    const onPointerUp = (event: PointerEvent) => {
      if (!isDragging) {
        return;
      }
      isDragging = false;
      stage.classList.remove('cw-dragging');
      if (stage.hasPointerCapture(event.pointerId)) {
        stage.releasePointerCapture(event.pointerId);
      }
    };

    stage.addEventListener('pointerdown', onPointerDown);
    stage.addEventListener('pointermove', onPointerMove);
    stage.addEventListener('pointerup', onPointerUp);
    stage.addEventListener('pointercancel', onPointerUp);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        this.closeModal();
      } else if (event.key === '+' || event.key === '=') {
        setScale(scale * 1.2);
      } else if (event.key === '-') {
        setScale(scale / 1.2);
      } else if (event.key === '0') {
        scale = 1;
        panX = 0;
        panY = 0;
        applyTransform();
      }
    };

    const cleanup = () => {
      document.removeEventListener('keydown', onKeyDown);
      if (backdrop.parentNode) {
        backdrop.parentNode.removeChild(backdrop);
      }
    };

    closeBtn.addEventListener('click', () => this.closeModal());
    backdrop.addEventListener('click', (event) => {
      if (event.target === backdrop) {
        this.closeModal();
      }
    });

    document.addEventListener('keydown', onKeyDown);
    document.body.appendChild(backdrop);
    this.activeModalCleanup = cleanup;
    applyTransform();
  }

  private downloadSvg(svg: SVGSVGElement, filename: string): void {
    const cloned = svg.cloneNode(true) as SVGSVGElement;
    cloned.removeAttribute('data-mermaid-enhanced');
    if (!cloned.getAttribute('xmlns')) {
      cloned.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    }
    const serializer = new XMLSerializer();
    const svgString = `<?xml version="1.0" encoding="UTF-8"?>\n${serializer.serializeToString(cloned)}`;
    const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);

    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  private ensureStyles(): void {
    if (this.stylesInjected || typeof document === 'undefined') {
      return;
    }
    this.stylesInjected = true;

    const style = document.createElement('style');
    style.id = 'cw-interactive-content-styles';
    style.textContent = `
      .cw-mermaid-host {
        position: relative;
      }
      .cw-mermaid-toolbar {
        position: absolute;
        top: 0.5rem;
        right: 0.5rem;
        display: flex;
        gap: 0.375rem;
        opacity: 0.85;
        transition: opacity 150ms ease;
        z-index: 5;
      }
      .cw-mermaid-host:hover .cw-mermaid-toolbar {
        opacity: 1;
      }
      .cw-mermaid-btn {
        background: rgba(15, 23, 42, 0.8);
        color: #f8fafc;
        border: 1px solid rgba(148, 163, 184, 0.35);
        border-radius: 0.5rem;
        padding: 0.25rem 0.6rem;
        font-size: 0.75rem;
        font-weight: 600;
        cursor: pointer;
        line-height: 1.2;
      }
      .cw-mermaid-btn:hover {
        background: rgba(30, 41, 59, 0.95);
      }
      .cw-mermaid-modal-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(2, 6, 23, 0.82);
        backdrop-filter: blur(4px);
        z-index: 9999;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 1rem;
      }
      .cw-mermaid-modal-dialog {
        width: min(94vw, 1200px);
        height: min(88vh, 840px);
        background: #0f172a;
        color: #f8fafc;
        border: 1px solid #334155;
        border-radius: 1rem;
        display: flex;
        flex-direction: column;
        overflow: hidden;
        box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
      }
      .cw-mermaid-modal-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.75rem;
        padding: 0.75rem 1rem;
        border-bottom: 1px solid #1e293b;
        background: #0b1120;
        flex-wrap: wrap;
      }
      .cw-mermaid-modal-title {
        font-size: 0.875rem;
        font-weight: 700;
      }
      .cw-mermaid-modal-controls {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        flex-wrap: wrap;
      }
      .cw-mermaid-modal-zoom-label {
        font-size: 0.75rem;
        font-variant-numeric: tabular-nums;
        min-width: 3rem;
        text-align: center;
        color: #cbd5e1;
      }
      .cw-mermaid-modal-btn {
        background: #1e293b;
        color: #f8fafc;
        border: 1px solid #334155;
        border-radius: 0.5rem;
        padding: 0.35rem 0.65rem;
        font-size: 0.75rem;
        font-weight: 600;
        cursor: pointer;
      }
      .cw-mermaid-modal-btn:hover {
        background: #334155;
      }
      .cw-mermaid-modal-btn-primary {
        background: #4f46e5;
        border-color: #6366f1;
      }
      .cw-mermaid-modal-btn-primary:hover {
        background: #4338ca;
      }
      .cw-mermaid-modal-stage {
        flex: 1;
        overflow: hidden;
        display: flex;
        align-items: center;
        justify-content: center;
        cursor: grab;
        background: #f8fafc;
        touch-action: none;
      }
      .dark .cw-mermaid-modal-stage {
        background: #0f172a;
      }
      .cw-mermaid-modal-stage.cw-dragging {
        cursor: grabbing;
      }
      .cw-mermaid-modal-canvas {
        transform-origin: center center;
        transition: transform 60ms linear;
        padding: 2rem;
      }
      .cw-code-sandbox {
        margin: 1rem 0;
        border: 1px solid rgba(148, 163, 184, 0.3);
        border-radius: 0.75rem;
        overflow: hidden;
        background: #0f172a;
      }
      .cw-code-sandbox > pre {
        margin: 0 !important;
        border-radius: 0 !important;
      }
      .cw-sandbox-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0.45rem 0.75rem;
        background: #1e293b;
        border-bottom: 1px solid #334155;
      }
      .cw-sandbox-lang {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: #94a3b8;
      }
      .cw-sandbox-actions {
        display: flex;
        align-items: center;
        gap: 0.4rem;
      }
      .cw-sandbox-btn {
        display: inline-flex;
        align-items: center;
        gap: 0.3rem;
        border-radius: 0.45rem;
        padding: 0.25rem 0.7rem;
        font-size: 0.75rem;
        font-weight: 600;
        cursor: pointer;
        border: 1px solid transparent;
      }
      .cw-sandbox-btn:disabled {
        opacity: 0.6;
        cursor: not-allowed;
      }
      .cw-sandbox-btn-primary {
        background: #10b981;
        color: #ffffff;
      }
      .cw-sandbox-btn-primary:hover:not(:disabled) {
        background: #059669;
      }
      .cw-sandbox-btn-secondary {
        background: transparent;
        color: #cbd5e1;
        border-color: #475569;
      }
      .cw-sandbox-btn-secondary:hover {
        background: #334155;
      }
      .cw-sandbox-output {
        border-top: 1px solid #334155;
        background: #020617;
        padding: 0.65rem 0.85rem;
      }
      .cw-sandbox-status {
        font-size: 0.7rem;
        font-weight: 600;
        color: #94a3b8;
        margin-bottom: 0.35rem;
      }
      .cw-sandbox-console {
        margin: 0 !important;
        padding: 0 !important;
        background: transparent !important;
        color: #e2e8f0;
        font-size: 0.8rem;
        line-height: 1.45;
        white-space: pre-wrap;
        word-break: break-word;
      }
      .cw-sandbox-console.cw-sandbox-has-error {
        color: #fca5a5;
      }
    `;
    document.head.appendChild(style);
  }
}
