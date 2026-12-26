import type { PDFDocumentLoadingTask, PDFDocumentProxy } from 'pdfjs-dist';

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

// Match complete consecutive text runs, even when a table row spans multiple cells.
function matchingRuns(runs: { str: string }[], quote: string): number[] {
  const clean = (text: string) => text.replace(/\s+/g, ' ').trim();
  const matches: number[][] = [];
  for (let i = 0; i < runs.length; i++) {
    let joined = '';
    const indices: number[] = [];
    for (let j = i; j < runs.length; j++) {
      joined = clean(joined + ' ' + runs[j].str);
      indices.push(j);
      if (joined === clean(quote)) {
        matches.push(indices);
        break;
      }
      if (!clean(quote).startsWith(joined)) break;
    }
  }
  return matches.length === 1 ? matches[0] : [];
}

export class PdfPage {
  private loading?: PDFDocumentLoadingTask;
  private pdf?: PDFDocumentProxy;
  private closed = false;

  async open(bytes: ArrayBuffer) {
    const pdfjs = await import('pdfjs-dist');
    if (this.closed) throw new Error('Closed');
    pdfjs.GlobalWorkerOptions.workerSrc = new URL('pdf.worker.min.mjs', document.baseURI).href;
    this.loading = pdfjs.getDocument({ data: new Uint8Array(bytes), useSystemFonts: true });
    this.pdf = await this.loading.promise;
    return this.pdf.numPages;
  }

  async render(canvas: HTMLCanvasElement, pageNumber: number, quote?: string): Promise<Box[]> {
    if (!this.pdf || !Number.isInteger(pageNumber) || pageNumber < 1 || pageNumber > this.pdf.numPages)
      throw new Error('Page unavailable');
    const page = await this.pdf.getPage(pageNumber);
    if (this.closed) throw new Error('Closed');
    const viewport = page.getViewport({ scale: 2 });
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    await page.render({ canvas, viewport }).promise;
    if (!quote) return [];
    const content = await page.getTextContent();
    const runs = content.items.filter((item) => 'str' in item).filter((item) => item.str.trim());
    // The bundled guide uses horizontal text. Convert PDF points to responsive percentages.
    return matchingRuns(runs, quote).map((index) => {
      const item = runs[index];
      const [, , , , x, y] = item.transform;
      const [left, bottom] = viewport.convertToViewportPoint(x, y - item.height * 0.22);
      const [right, top] = viewport.convertToViewportPoint(x + item.width, y + item.height);
      return {
        left: (left * 100) / viewport.width,
        top: (top * 100) / viewport.height,
        width: ((right - left) * 100) / viewport.width,
        height: ((bottom - top) * 100) / viewport.height,
      };
    });
  }

  close() {
    this.closed = true;
    void this.loading?.destroy();
  }
}
