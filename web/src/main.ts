import { Component, inject, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { Answer, Citation, cite, examples, Library, Source } from './library';

import { DocumentViewer } from './document';
import { Player } from './player';

interface Turn {
  question: string;
  answer?: Answer;
  failed?: boolean;
}

@Component({
  selector: 'kiq-root',
  standalone: true,
  imports: [Player, DocumentViewer],
  templateUrl: './workspace.html',
})
class Workspace {
  readonly citation = signal<Citation | null>(null);
  readonly library = inject(Library);
  readonly examples = examples;
  readonly cite = cite;
  readonly sources = signal<Source[]>([]);
  readonly selected = signal<string[]>([]);
  readonly turns = signal<Turn[]>([]);
  readonly state = signal<'loading' | 'ready' | 'error'>('loading');
  readonly busy = signal(false);
  readonly draft = signal('');
  private readonly maxTurns = 6;
  private expiry?: ReturnType<typeof setTimeout>;
  private pending?: AbortController;

  constructor() {
    void this.load();
  }

  reset() {
    this.citation.set(null);
    clearTimeout(this.expiry);
    this.pending?.abort();
    this.turns.set([]);
    this.busy.set(false);
    this.draft.set('');
  }

  async load() {
    this.reset();
    this.state.set('loading');
    this.sources.set([]);
    this.selected.set([]);
    const { signal } = (this.pending = new AbortController());
    try {
      const items = await this.library.list(signal);
      if (signal.aborted) return;
      this.sources.set(items);
      this.selected.set(items.length <= 20 ? items.map((s) => s.source_id) : []);
      this.state.set('ready');
    } catch {
      if (!signal.aborted) this.state.set('error');
    }
  }

  toggle(id: string) {
    this.reset();
    this.selected.update((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  }

  async ask(value: string, retry = false) {
    const question = value.trim();
    if (
      !question ||
      question.length > 2000 ||
      !this.selected().length ||
      this.selected().length > 20 ||
      this.busy()
    )
      return;
    const prior = retry ? this.turns().slice(0, -1) : this.turns();
    const previous = prior.slice(1 - this.maxTurns);
    const context = previous.at(-1)?.answer?.conversation_id ?? undefined;
    clearTimeout(this.expiry);
    this.expiry = setTimeout(() => this.reset(), 15 * 60 * 1000);
    const { signal } = (this.pending = new AbortController());
    this.draft.set('');
    this.busy.set(true);
    this.turns.set([...previous, { question }]);
    this.scroll();
    try {
      const answer = await this.library.ask(question, this.selected(), signal, context);
      if (!signal.aborted) this.turns.set([...previous, { question, answer }]);
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Error && ['401', '403'].includes(error.message)) {
        this.reset();
        this.sources.set([]);
        this.selected.set([]);
        this.state.set('error');
        return;
      }
      this.turns.set([...previous, { question, failed: true }]);
    } finally {
      if (!signal.aborted) {
        this.busy.set(false);
        this.scroll();
      }
    }
  }

  private scroll() {
    requestAnimationFrame(() => document.querySelector('#bottom')?.scrollIntoView({ block: 'nearest' }));
  }
}
bootstrapApplication(Workspace);
