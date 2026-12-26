import {
  AfterViewInit,
  Component,
  ElementRef,
  OnDestroy,
  computed,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { Claim, Location, clock, cite } from './library';

export interface Playback {
  claim: Claim;
  location: Location;
  demo: boolean;
}

@Component({
  selector: 'kiq-player',
  templateUrl: './player.html',
  styleUrl: './player.css',
})
export class Player implements AfterViewInit, OnDestroy {
  readonly target = input.required<Playback>();
  readonly dismissed = output<void>();
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private readonly video = viewChild<ElementRef<HTMLVideoElement>>('video');
  readonly clock = clock;
  readonly cite = cite;
  readonly time = signal(0);
  readonly filter = signal('');
  readonly cues = signal<VTTCue[]>([]);
  readonly failed = signal(false);
  readonly captionsFailed = signal(false);
  readonly matches = computed(() => {
    const term = this.filter().trim().toLowerCase();
    return this.cues().filter((c) => c.text.toLowerCase().includes(term));
  });

  // Only a known demo identity can open the bundled recording. Never derive a URL from a claim.
  readonly available = computed(() => {
    const { claim, location, demo } = this.target();
    return (
      demo &&
      claim.source_id === 'training' &&
      claim.document_id === 'training.vtt' &&
      claim.version === 'demo' &&
      location.start_ms != null &&
      location.end_ms != null &&
      location.start_ms >= 0 &&
      location.start_ms < location.end_ms
    );
  });

  ngAfterViewInit() {
    this.dialog().nativeElement.showModal();
    const track = this.video()?.nativeElement.textTracks[0];
    if (track) track.mode = 'hidden';
  }

  loaded(video: HTMLVideoElement) {
    const { start_ms, end_ms } = this.target().location;
    if (!Number.isFinite(video.duration) || end_ms! > Math.round(video.duration * 1000)) {
      this.failed.set(true);
      return;
    }
    this.seek(start_ms! / 1000);
  }

  readTrack(track: TextTrack) {
    const cues = Array.from(track.cues ?? []).filter((cue): cue is VTTCue => cue instanceof VTTCue);
    this.cues.set(cues);
    this.captionsFailed.set(!cues.length);
  }

  seek(seconds: number) {
    const video = this.video()?.nativeElement;
    if (!video || this.failed() || seconds >= video.duration) return;
    video.currentTime = seconds;
    this.time.set(seconds);
  }

  ngOnDestroy() {
    this.video()?.nativeElement.pause();
    this.dialog().nativeElement.close();
  }
}
