import { AfterViewInit, Component, ElementRef, OnDestroy, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { Answer, Library, clock, precise } from './library';

interface Transcript {
  text: string;
  pilot: boolean;
  indexed: boolean;
  revision: number;
  clips: number;
  conflicts: number;
  track?: string;
  removed?: number;
  state: string;
  job_id: string;
}

@Component({
  selector: 'kiq-video-review',
  templateUrl: './video-review.html',
  styleUrl: './video-review.css',
})
export class VideoReview implements AfterViewInit, OnDestroy {
  readonly target = input.required<{id: string; start: number; end?:number; transcript?:string}>();
  readonly dismissed = output<boolean>();
  readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  readonly player = viewChild.required<ElementRef<HTMLVideoElement>>('player');
  readonly library = inject(Library);
  readonly info = signal<Transcript | null>(null);
  readonly text = signal('');
  readonly message = signal('Loading private video…');
  readonly busy = signal(false);
  readonly answer = signal<Answer | null>(null);
  readonly filter = signal('');
  readonly clock = clock;
  readonly precise = precise;
  readonly position = signal(0);

  sync() {
    const now = this.player().nativeElement.currentTime;
    const before = this.position();
    this.position.set(now);
    if (this.cues().some(c => c.start <= now && now < c.end && (before < c.start || before >= c.end)))
      requestAnimationFrame(() => this.dialog()?.nativeElement.querySelector('.current')?.scrollIntoView({block:'nearest'}));
  }
  readonly abort = new AbortController();
  readonly cues = computed(() => this.text().trim().split(/\r?\n\s*\r?\n/).flatMap(block => {
    const match = block.match(/^([\d:.]+) --> ([\d:.]+)[^\n]*\n([\s\S]+)/m);
    if (!match || !match[3].toLowerCase().includes(this.filter().toLowerCase())) return [];
    const seconds = (value:string) => value.split(':').reduce((n,v) => 60*n + Number(v),0);
    return [{start:seconds(match[1]), end:seconds(match[2]), text:match[3]}];
  }));
  private url = '';
  private published = false;

  async ngAfterViewInit() {
    this.dialog().nativeElement.showModal();
    try {
      await this.refresh();
      const blob = await this.library.media(this.target().id, this.abort.signal);
      if (this.abort.signal.aborted) return;
      this.url = URL.createObjectURL(blob);
      this.player().nativeElement.src = this.url;
      this.message.set('');
    } catch {
      this.message.set('Unable to load the recording. Check your access.');
    }
  }

  private async refresh() {
    const data: Transcript = await this.library.video(this.target().id, '', this.abort.signal);
    const expected = this.target().transcript;
    if (expected !== undefined && (data.state !== 'completed' || expected !== data.text))
      throw new Error('Recording changed');
    this.info.set(data);
    this.text.set(data.text);
  }

  seek(seconds: number) {
    this.player().nativeElement.currentTime = seconds;
  }

  async act(action: 'audio' | 'approve' | 'index' | 'ask') {
    if (this.busy()) return;
    const data = this.info();
    if (!data) return;
    const scope = {
      audio: 'Send this fictional audio to Gemini for transcription (one request)?',
      index: 'Send the reviewed fictional sentence for embedding (one request)?',
      ask: 'Send the sample question and retrieved evidence to Gemini (up to two requests)?',
      approve: 'Publish the reviewed captions locally? This fixes the transcript for this upload.',
    };
    const notice = action === 'approve' ? '' : '\nConfirm Free Tier, billing disabled and sufficient quota. No retries.';
    if (!confirm(scope[action] + notice)) return;
    this.busy.set(true);
    this.message.set('Processing…');
    try {
      const signal = this.abort.signal;
      const id = this.target().id;
      if (action === 'approve') {
        await this.library.video(id, '/approve', signal, {text: this.text(), revision: data.revision});
        await this.library.wait(data.job_id, signal);
        this.published = true;
        await this.refresh();
        this.message.set('Reviewed transcript indexed locally.');
      } else {
        const result = await this.library.video(id, '/pilot/' + action, signal, {action, free_unbilled:true});
        if (action === 'ask') this.answer.set(result);
        if (action !== 'ask') await this.refresh();
        this.message.set(action === 'audio' ? 'Check names, numbers and boundaries before approval.' :
          action === 'index' ? 'Hosted embedding indexed. The sample question is ready.' : 'Selection complete.');
      }
    } catch {
      this.message.set(action === 'approve' ? 'Check WebVTT timing, overlap and publication status.' :
        'Stopped. Check consent, spelling, quota or whether this step was already attempted. Do not retry.');
    } finally {
      this.busy.set(false);
    }
  }

  close() { this.dismissed.emit(this.published); }

  ngOnDestroy() {
    this.abort.abort();
    if (this.url) URL.revokeObjectURL(this.url);
  }
}
