import { Component, inject, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { Answer, Citation, cite, examples, Library, Source } from './library';

import { DocumentViewer } from './document';
import { Files, LibraryFile } from './files';
import { VideoReview } from './video-review';
import { Player } from './player';

interface Turn {
  question: string;
  answer?: Answer;
  failed?: boolean;
}

@Component({
  selector: 'kiq-root',
  standalone: true,
  imports: [Player, DocumentViewer, VideoReview, Files],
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
  readonly state = signal<'disconnected' | 'loading' | 'ready' | 'error'>('loading');
  readonly connectionError = signal('');
  readonly busy = signal(false);
  readonly draft = signal('');
  private readonly maxTurns = 6;
  private expiry?: ReturnType<typeof setTimeout>;
  private pending?: AbortController;

  readonly recording = signal<{id:string; start:number; transcript?:string; end?:number} | null>(null);
  readonly indexing = signal(false);
  readonly progress = signal('');
  readonly excerpt = signal('');
  private reading?: AbortController;

  readonly managing = signal(false);
  readonly files = signal<LibraryFile[]>([]);

  async limitTo(files: LibraryFile[]) {
    this.managing.set(false);
    this.files.set(files);
    await this.load();
  }

  async upload(input: HTMLInputElement) {
    const batch = Array.from(input.files ?? []);
    input.value = '';
    if (!batch.length || this.indexing() || this.busy()) return;
    if (batch.length === 1) return this.ingest(batch[0]);
    this.reset();
    this.indexing.set(true);
    const {signal} = (this.pending = new AbortController());
    let accepted = 0;
    const skipped: string[] = [];
    try {
      for (const file of batch) {
        if (signal.aborted) return;
        this.progress.set('Submitting ' + (accepted + skipped.length + 1) + ' of ' + batch.length);
        try {
          await this.library.ingest(file, signal, true);
          accepted++;
        } catch { skipped.push(file.name); }
      }
      if (signal.aborted) return;
      this.progress.set(accepted + ' accepted. ' + (skipped.length ? 'Skipped ' + skipped.join(', ') : 'Check file progress below.'));
      await this.load();
      if (this.state() === 'ready') this.managing.set(true);
    } finally { this.indexing.set(false); }
  }

  async ingest(file?: File) {
    if (this.indexing() || this.busy()) return;
    this.reset();
    this.indexing.set(true);
    this.progress.set('Indexing…');
    const {signal} = (this.pending = new AbortController());
    try {
      const {chunks: count, video} = await this.library.ingest(file, signal);
      if (video) {
        this.progress.set('Reopen the video from Manage files.');
        this.recording.set({id:video, start:0});
        return;
      }
      this.progress.set(count + (count === 1 ? ' passage' : ' passages') + ' indexed. Select the folders to search.');
      await this.load();
    } catch {
      if (signal.aborted) return;
      this.progress.set('Check the token, filename and worker status before trying again.');
    } finally {
      this.indexing.set(false);
    }
  }

  closeSource() {
    this.reading?.abort();
    this.citation.set(null);
    this.excerpt.set('');
  }

  async open(target: Citation) {
    this.reading?.abort();
    const {signal} = (this.reading = new AbortController());
    if (!this.library.local) return this.citation.set(target);
    this.excerpt.set('Checking source…');
    this.citation.set(target);
    try {
      const {bytes, recording} = await this.library.original(target.claim, signal);
      if (signal.aborted) return;
      const {start_ms, end_ms} = target.location;
      if (start_ms == null) {
        this.citation.set({...target, original:bytes});
      } else if (recording) {
        this.citation.set(null);
        this.recording.set({id:target.claim.document_id, start:start_ms, end:end_ms,
          transcript:new TextDecoder().decode(bytes)});
      } else {
        this.excerpt.set(new TextDecoder().decode(bytes));
      }
    } catch {
      if (!signal.aborted) this.excerpt.set('This source changed or is unavailable.');
    }
  }

  constructor() {
    if (this.library.local) {
      this.state.set('disconnected');
      this.library.onUnauthorized = () => this.disconnect('Token rejected. Paste the operator token for this running stack and reconnect.');
    } else void this.load();
  }

  connect(input: HTMLInputElement) {
    if (this.state() === 'loading') return;
    const value = input.value.trim();
    input.value = '';
    if (!value) return this.disconnect('Enter the operator token first.');
    this.library.connect(value);
    void this.load();
  }

  disconnect(message = '') {
    this.reset();
    this.library.connect('');
    this.managing.set(false);
    this.files.set([]);
    this.sources.set([]);
    this.selected.set([]);
    this.progress.set('');
    this.indexing.set(false);
    this.connectionError.set(message);
    this.state.set(message ? 'error' : 'disconnected');
  }

  reset() {
    this.reading?.abort();
    this.recording.set(null);
    this.excerpt.set('');
    this.citation.set(null);
    clearTimeout(this.expiry);
    this.pending?.abort();
    this.turns.set([]);
    this.busy.set(false);
    this.draft.set('');
  }

  async load() {
    this.reset();
    this.connectionError.set('');
    this.state.set('loading');
    this.sources.set([]);
    this.selected.set([]);
    const { signal } = (this.pending = new AbortController());
    try {
      const items = await this.library.list(signal);
      if (signal.aborted) return;
      this.sources.set(items);
      const active = new Set(this.files().map(file => file.source));
      const chosen = items.filter(s => !active.size || active.has(s.source_id));
      this.selected.set(chosen.length <= 20 ? chosen.map(s => s.source_id) : []);
      this.state.set('ready');
    } catch (error) {
      if (signal.aborted) return;
      if (!this.library.local) this.state.set('error');
      else this.disconnect(error instanceof Error && error.message === 'profile'
        ? 'This server does not provide the private workspace. Check the address and deployed version.'
        : 'Cannot load your library. Check the local API and MongoDB, then reconnect.');
    }
  }

  toggle(id: string) {
    this.reset();
    this.selected.update((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  }

  async ask(value: string, retry = false) {
    const question = value.trim();
    if (
      this.indexing() ||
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
      const answer = await this.library.ask(question, this.selected(), signal, context,
        this.files().length ? this.files().map(file => file.id) : undefined);
      if (!signal.aborted) this.turns.set([...previous, { question, answer }]);
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Error && ['401', '403'].includes(error.message)) {
        if (this.library.local) return this.disconnect('Access changed. Reconnect to refresh your library.');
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
