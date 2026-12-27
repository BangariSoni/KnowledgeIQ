import { AfterViewInit, Component, ElementRef, OnDestroy, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { Library } from './library';

export interface LibraryFile {
  id: string;
  source: string;
  path: string;
  job: string;
  state: string;
  video: boolean;
  duplicate: boolean;
  clips: number;
  done: number;
  error?: string;
}

@Component({
  selector: 'kiq-files',
  templateUrl: './files.html',
  styleUrl: './files.css',
})
export class Files implements AfterViewInit, OnDestroy {
  readonly initial = input.required<LibraryFile[]>();
  readonly applied = output<LibraryFile[]>();
  readonly review = output<string>();
  readonly closePanel = output<void>();
  readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  readonly library = inject(Library);
  readonly rows = signal<LibraryFile[]>([]);
  readonly chosen = signal(new Set<string>());
  readonly mounted = signal(false);
  readonly busy = signal(false);
  readonly notice = signal('');
  readonly report = signal<{path:string; status:string}[]>([]);
  readonly folder = signal('');
  readonly folders = computed(() => {
    const names = new Set<string>();
    for (const file of this.rows()) {
      const parts = this.name(file).split('/');
      for (let i = 1; i < parts.length; i++) names.add(parts.slice(0,i).join('/') + '/');
    }
    return [...names].sort();
  });
  readonly visible = computed(() => this.rows().filter(f => this.name(f).startsWith(this.folder())));
  readonly selection = computed(() => this.rows().filter(f => this.chosen().has(f.id) && f.state === 'completed'));
  private readonly abort = new AbortController();
  private poll?: ReturnType<typeof setTimeout>;

  ngAfterViewInit() {
    this.dialog().nativeElement.showModal();
    this.chosen.set(new Set(this.initial().map(f => f.id)));
    void this.refresh();
  }

  name(file: LibraryFile) {
    return file.source + '/' + file.path.replace(/^shared\//, '');
  }

  select(files: LibraryFile[], include: boolean) {
    const next = new Set(this.chosen());
    for (const file of files) {
      if (file.state !== 'completed') continue;
      if (include) next.add(file.id);
      else next.delete(file.id);
    }
    this.chosen.set(next);
  }

  async refresh(action?: 'scan' | 'retry', job?: string) {
    if (this.busy()) return;
    clearTimeout(this.poll);
    this.busy.set(true);
    this.notice.set(action === 'scan' ? 'Checking files for changes…' : '');
    const signal = this.abort.signal;
    try {
      if (action === 'scan') this.report.set((await this.library.manage('library/scan',signal,true)).report);
      if (action === 'retry') await this.library.manage('jobs/' + encodeURIComponent(job!) + '/retry',signal,true);
      const {mounted, items} = await this.library.manage('library',signal);
      if (signal.aborted) return;
      this.rows.set(items);
      this.chosen.set(new Set(this.selection().map(item => item.id)));
      this.mounted.set(mounted);
      if (!this.folders().includes(this.folder())) this.folder.set('');
      this.notice.set('');
      if (items.some((f: LibraryFile) => ['queued','running'].includes(f.state))) {
        this.poll = setTimeout(() => void this.refresh(), 2000);
      }
    } catch (error) {
      this.notice.set(error instanceof Error && error.message === '413'
        ? 'Too many files. Use a smaller approved folder.'
        : 'Could not refresh. Check the mount and worker, then refresh.');
    } finally {
      this.busy.set(false);
    }
  }

  ngOnDestroy() {
    clearTimeout(this.poll);
    this.abort.abort();
  }
}
