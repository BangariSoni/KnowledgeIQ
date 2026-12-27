import {
  AfterViewInit,
  Component,
  ElementRef,
  OnDestroy,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { Citation, cite, documents } from './library';
import { Box, PdfPage } from './pdf-page';

interface Line {
  number: number;
  before: string;
  match: string;
  after: string;
}

function findLines(text: string, target: Citation): Line[] {
  const { line_start: start, line_end: end } = target.location;
  const lines = text.split(/\r?\n/);
  const quote = target.claim.text;
  if (
    !start ||
    !end ||
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 1 ||
    end < start ||
    end > lines.length ||
    !quote.trim()
  )
    throw new Error('Invalid range');
  // Match normalized whitespace within the cited lines while displaying the original spelling.
  const range = lines.slice(start - 1, end).join('\n');
  const pattern = quote.trim().split(/\s+/).map(word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+');
  const search = new RegExp(pattern, 'g');
  const found = search.exec(range);
  if (!found || search.exec(range)) throw new Error('Excerpt not unique');
  const stop = found.index + found[0].length;
  let offset = 0;
  return lines.map((line, i) => {
    const number = i + 1;
    if (number < start || number > end) return { number, before:line, match:'', after:'' };
    const left = Math.max(0, found.index - offset);
    const right = Math.min(line.length, stop - offset);
    offset += line.length + 1;
    if (right <= left) return { number, before:line, match:'', after:'' };
    return { number, before:line.slice(0, left), match:line.slice(left, right), after:line.slice(right) };
  });
}

@Component({ selector: 'kiq-document', templateUrl: './document.html', styleUrl: './document.css' })
export class DocumentViewer implements AfterViewInit, OnDestroy {
  readonly target = input.required<Citation>();
  readonly dismissed = output<void>();
  readonly cite = cite;
  readonly status = signal<'loading' | 'ready' | 'unavailable'>('loading');
  readonly lines = signal<Line[]>([]);
  readonly boxes = signal<Box[]>([]);
  readonly page = signal(0);
  readonly total = signal(0);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private readonly canvas = viewChild.required<ElementRef<HTMLCanvasElement>>('paper');
  private readonly request = new AbortController();
  private readonly pdf = new PdfPage();

  ngAfterViewInit() {
    this.dialog().nativeElement.showModal();
    queueMicrotask(() => {
      if (!this.request.signal.aborted) void this.load();
    });
  }

  private async load() {
    const { demo, claim, location } = this.target();
    // Fixed public fixtures only. Never build a fetch URL from an API response.
    const file = location.page != null ? documents.guide : documents.manual;
    if (
      !this.target().original && (!demo ||
      claim.source_id !== 'manual' ||
      claim.document_id !== file.name ||
      claim.version !== file.version)
    ) {
      this.status.set('unavailable');
      return;
    }
    try {
      let bytes = this.target().original;
      if (!bytes) {
        const response = await fetch(file.name, { signal: this.request.signal, redirect: 'error' });
        if (!response.ok) throw new Error('Missing document');
        bytes = await response.arrayBuffer();
      }
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      if (Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('') !== claim.version)
        throw new Error('Stale document');
      if (location.page != null) {
        this.total.set(await this.pdf.open(bytes));
        await this.navigate(location.page);
      } else {
        this.lines.set(findLines(new TextDecoder().decode(bytes), this.target()));
        this.status.set('ready');
        requestAnimationFrame(
          () =>
            !this.request.signal.aborted &&
            this.dialog().nativeElement.querySelector('mark')?.scrollIntoView({ block: 'center' }),
        );
      }
    } catch {
      this.status.set('unavailable');
    }
  }

  async navigate(number: number) {
    this.status.set('loading');
    try {
      const cited = number === this.target().location.page;
      const boxes = await this.pdf.render(
        this.canvas().nativeElement,
        number,
        cited ? this.target().claim.text : undefined,
      );
      this.page.set(number);
      this.boxes.set(boxes);
      this.status.set('ready');
    } catch {
      this.status.set('unavailable');
    }
  }

  ngOnDestroy() {
    this.request.abort();
    this.pdf.close();
    this.dialog().nativeElement.close();
  }
}
