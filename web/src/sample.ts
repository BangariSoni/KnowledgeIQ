import { Component } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

// The sample has no application services, network client or runtime profile switch.
@Component({
  selector: 'kiq-sample',
  standalone: true,
  template: `
    <main>
      <header>KnowledgeIQ &nbsp; / &nbsp; Fictional training library</header>
      <h1>Cedarline renewals</h1>
      <p>Explore fixed examples from the sample library. Live answers are unavailable.</p>
      <section>
        <h2>Who checks eligibility?</h2>
        <p>The renewal reviewer checks eligibility before the offer goes out.</p>
        <button (click)="seek(recording)">Go to 00:04 in the walkthrough</button>
        <video #recording controls preload="metadata" src="training.mp4">
          <track default kind="captions" srclang="en" label="English" src="training.vtt">
        </video>
        <a href="training.vtt" download>Download captions</a>
      </section>
      <section>
        <h2>Where do I log the reason?</h2>
        <p>Record the reason under <code>NW_REVIEW_REASON</code>.</p>
        <a href="manual.md" download>Download the manual · line 12</a>
      </section>
      <section>
        <h2>How much is the renewal fee?</h2>
        <p>The sample does not establish a fee.</p>
      </section>
      <footer>Additional material · <a href="review.pdf#page=2">Review table, page 2</a></footer>
    </main>
  `,
  styles: [`
    main{max-width:44rem;margin:auto;padding:clamp(1rem,4vw,3rem)}
    header{color:#17655c;font-weight:650}h1,h2{line-height:1.2;letter-spacing:-.025em}
    h1{font-size:clamp(2rem,6vw,3rem);margin-bottom:.4rem}h2{font-size:1.25rem;margin:0}
    section{background:white;padding:1.4rem;border:1px solid #d7e1eb;border-radius:1rem;margin:1rem 0}
    button{background:#135c54;color:white;border:0;border-radius:.5rem;padding:.65rem 1rem;font:inherit;cursor:pointer}
    video{display:block;width:100%;margin:1rem 0;border-radius:.5rem}a{color:#08588c}
    code{overflow-wrap:anywhere}
  `],
})
class Sample {
  seek(recording: HTMLVideoElement) {
    recording.currentTime = 4;
    recording.focus();
  }
}

bootstrapApplication(Sample);
