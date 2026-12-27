import { Injectable } from '@angular/core';

export interface Source {
  source_id: string;
  kind: string;
  title?: string;
  file?: string;
}
export interface Location {
  headings?: string[];
  page?: number;
  line_start?: number;
  line_end?: number;
  start_ms?: number;
  end_ms?: number;
}
export interface Claim {
  text: string;
  source_id: string;
  document_id: string;
  version: string;
  chunk_id: string;
  spans: { location: Location }[];
}
export interface Citation {
  claim: Claim;
  location: Location;
  demo: boolean;
  original?: ArrayBuffer;
}
export const documents = {
  manual: { name: 'manual.md', version: 'd485f0306b19275656a361c77467530222e379919b6e60cf21ad1b94c4d73d2e' },
  guide: { name: 'review.pdf', version: 'a4beea8231ec36511726b4f8754bcda000ffc3512693797b48799f49b7312a8f' },
};

export interface Answer {
  conversation_id?: string | null;
  status: 'supported' | 'partial' | 'insufficient';
  claims: Claim[];
  message: string;
  missing: string[];
  simulated: boolean;
}

const folders: Source[] = [
  { source_id: 'training', title: 'Training videos', kind: 'folder', file: 'training.vtt' },
  { source_id: 'manual', title: 'Policy manuals', kind: 'folder', file: 'manual.md · review.pdf' },
];
export const examples = [
  'Who reviews eligibility and which exceptions apply?',
  'When does the reviewer check eligibility?',
  'Where do I log the reason for review?',
  'What should I open to check exceptions?',
  'Which queue and code apply to cancellation?',
];

function excerpt(source_id: string, text: string, location: Location): Claim {
  const folder = folders.find((f) => f.source_id === source_id)!;
  const doc = location.page ? documents.guide : documents.manual;
  return {
    source_id,
    document_id: source_id === 'manual' ? doc.name : folder.file!,
    text,
    version: source_id === 'manual' ? doc.version : 'demo',
    chunk_id: 'demo',
    spans: [{ location }],
  };
}

// Scripted Cedarline examples only. Unknown questions never generate guessed answers.
function sample(question: string, selected: string[], context?: string): Answer {
  const reviewer = excerpt('training', 'The renewal reviewer checks eligibility before the offer goes out.', {
    start_ms: 4000,
    end_ms: 10000,
  });
  const exceptions = [
    excerpt('manual', 'An unresolved identity mismatch requires manual review.', {
      line_start: 5,
      line_end: 9,
    }),
    excerpt('manual', 'A pending cancellation request requires manual review.', {
      line_start: 10,
      line_end: 12,
    }),
  ];
  const reason = excerpt('manual', 'Record the reason under NW_REVIEW_REASON.', {
    line_start: 10,
    line_end: 12,
  });
  const manualCue = excerpt('training', 'Open the current manual to check which exceptions apply.', {
    start_ms: 10000,
    end_ms: 15000,
  });
  const cancellation = excerpt('manual', 'Cancellation Policy NR-50', { page: 2 });
  const index = examples.findIndex((q) => q.toLowerCase() === question.toLowerCase());
  const expected =
    [[reviewer, ...exceptions], [reviewer], [reason], [manualCue], [cancellation]][index] ?? [];
  const next = /^(?:what (?:happens|comes|is|do i do) next|what's next|next(?: passage)?)[?.!]*$/i.test(
    question,
  );
  const previous = /^(?:what came before|what happened before|previous(?: passage)?)[?.!]*$/i.test(question);
  const timeline = [
    excerpt('training', 'Welcome to the Cedarline renewal walkthrough.', { start_ms: 0, end_ms: 4000 }),
    reviewer,
    manualCue,
  ];
  const position = timeline.findIndex((c) => 'cue-' + c.spans[0].location.start_ms === context);
  const adjacent = position < 0 ? undefined : timeline[position + (next ? 1 : -1)];
  const requested = next || previous ? (adjacent ? [adjacent] : []) : expected;
  const claims = requested.filter((c) => selected.includes(c.source_id));
  const missing = requested.filter((c) => !selected.includes(c.source_id));
  return {
    simulated: true,
    conversation_id: claims.some((c) => c.source_id === 'training')
      ? 'cue-' + claims.find((c) => c.source_id === 'training')!.spans[0].location.start_ms
      : undefined,
    claims,
    status: !claims.length ? 'insufficient' : missing.length ? 'partial' : 'supported',
    message: claims.length
      ? ''
      : next || previous
        ? 'No adjacent passage is available. Ask a specific question about the training.'
        : 'No matching example in your selection. Try a suggested question or change folders.',
    missing: [
      ...new Set(
        missing.map((c) => (c.source_id === 'training' ? 'Reviewer details' : 'Eligibility exceptions')),
      ),
    ],
  };
}

@Injectable({ providedIn: 'root' })
export class Library {
  private readonly mode = new URLSearchParams(location.search).get('mode');
  readonly loopback = ['127.0.0.1', 'localhost'].includes(location.hostname);
  readonly local = this.loopback && (this.mode === 'local' || this.mode === 'private');
  readonly demo = !this.loopback || (!this.local && this.mode !== 'api');
  profile: 'private' | 'pilot' | undefined;
  onUnauthorized?: () => void;
  private token = '';

  connect(value: string) {
    this.profile = undefined;
    this.token = this.local ? value.trim() : '';
  }

  private check(response: Response) {
    if (response.ok) return;
    if (response.status === 401 && this.local) this.onUnauthorized?.();
    throw new Error(String(response.status));
  }

  manage(path: string, signal: AbortSignal, post = false) {
    return this.read(path, signal, post ? {} : undefined);
  }

  async ingest(file: File | undefined, signal: AbortSignal, queueOnly = false) {
    const video = file && /\.(mp4|mov|webm)$/i.test(file.name);
    if (file && (file.size > (video ? 16 : 4) * 1024 * 1024 || !/\.(txt|md|pdf|vtt|srt|mp4|mov|webm)$/i.test(file.name))) {
      throw new Error('Unsupported file');
    }
    const source_id = file ? 'uploads' : 'eligibility';
    await this.read('sources', signal, {source_id});
    const {job_id, document_id} = file
      ? await this.read('documents?source_id=uploads', signal, file)
      : await this.read('sources/eligibility/sync', signal, undefined, crypto.randomUUID());
    const chunks = queueOnly ? 0 : await this.wait(job_id, signal);
    return {chunks, video: video ? document_id as string : undefined};
  }

  video(id: string, path: string, signal: AbortSignal, body?: object) {
    return this.read('videos/' + encodeURIComponent(id) + path, signal, body);
  }

  async media(id: string, signal: AbortSignal) {
    const response = await fetch('/api/v1/videos/' + encodeURIComponent(id) + '/media', {
      headers: {Authorization: 'Bearer ' + this.token}, signal, cache: 'no-store', redirect: 'error'
    });
    if (!signal.aborted) this.check(response);
    return response.blob();
  }

  async wait(job_id: string, signal: AbortSignal) {
    for (let attempt = 0; attempt < 360; attempt++) {
      const job = await this.read('jobs/' + job_id, signal);
      if (['completed','review'].includes(job.state)) return job.chunks;
      if (!['running','queued'].includes(job.state)) throw new Error('Stopped');
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
    throw new Error('Timeout');
  }

  async original(claim: Claim, signal: AbortSignal) {
    const response = await fetch('/api/v1/original', {
      method:'POST', signal, redirect:'error', cache:'no-store',
      headers:{Authorization:'Bearer ' + this.token, 'Content-Type':'application/json'},
      body:JSON.stringify(claim),
    });
    this.check(response);
    const bytes = await response.arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    if (Array.from(digest, b => b.toString(16).padStart(2, '0')).join('') !== claim.version)
      throw new Error('Source changed');
    return {bytes, recording:response.headers.get('X-Recording') === 'approved'};
  }

  private async read(path: string, signal: AbortSignal, body?: object, key?: string) {
    const response = await fetch('/api/v1/' + path, {
      method: body || key ? 'POST' : 'GET',
      redirect: 'error',
      signal,
      cache: 'no-store',
      headers: {
        ...(this.local && this.token ? {Authorization: 'Bearer ' + this.token} : {}),
        ...(key ? {'Idempotency-Key': key} : {}),
        ...(body instanceof File ? {'Content-Type':'application/octet-stream','X-Filename':body.name}
          : body ? {'Content-Type':'application/json'} : {}),
      },
      body: body instanceof File ? body : body ? JSON.stringify(body) : undefined,
    });
    if (!signal.aborted) this.check(response);
    return response.json();
  }

  async list(signal: AbortSignal): Promise<Source[]> {
    if (this.demo) return folders;
    const { sources, profile, keyword_search, hosted_chat } = await this.read('sources', signal);
    if (this.local && (!['private', 'pilot'].includes(profile) || keyword_search !== true || hosted_chat !== false)) {
      throw new Error('profile');
    }
    if (
      !Array.isArray(sources) ||
      sources.some((s) => typeof s?.source_id !== 'string' || !s.source_id) ||
      new Set(sources.map((s) => s.source_id)).size !== sources.length
    )
      throw new Error('Invalid library');
    if (this.local && !signal.aborted) this.profile = profile;
    return sources;
  }

  async ask(
    question: string,
    source_ids: string[],
    signal: AbortSignal,
    conversation_id?: string,
    document_ids?: string[],
  ): Promise<Answer> {
    if (this.demo) {
      await new Promise((resolve) => setTimeout(resolve, 350));
      return sample(question, source_ids, conversation_id);
    }
    const result: Answer = await this.read('answers', signal, { question, source_ids, conversation_id, document_ids });
    if (
      (this.local && result.simulated !== false) ||
      (result.conversation_id != null && !/^[0-9a-f]{32}$/.test(result.conversation_id)) ||
      !['supported', 'partial', 'insufficient'].includes(result.status) ||
      !Array.isArray(result.claims) ||
      !Array.isArray(result.missing) ||
      typeof result.simulated !== 'boolean' ||
      (result.status === 'insufficient') !== (result.claims.length === 0) ||
      result.claims.some(
        (c) =>
          !source_ids.includes(c.source_id) ||
          (document_ids !== undefined && !document_ids.includes(c.document_id)) ||
          !c.version ||
          !c.chunk_id ||
          !c.text ||
          !c.document_id ||
          !Array.isArray(c.spans) ||
          !c.spans.length ||
          c.spans.some((s) => !s.location),
      )
    )
      throw new Error('Invalid response');
    return result;
  }
}

export function clock(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return [Math.floor(seconds / 60), seconds % 60].map((n) => String(n).padStart(2, '0')).join(':');
}
export function precise(ms: number) {
  return clock(ms) + '.' + String(Math.round(ms) % 1000).padStart(3, '0');
}
export function cite(p: Location, exact = false): string {
  if (exact && p.start_ms != null && p.end_ms != null) return precise(p.start_ms) + '–' + precise(p.end_ms);
  if (p.start_ms != null && p.end_ms != null) return clock(p.start_ms) + '–' + clock(p.end_ms);
  if (p.page != null) return 'Page ' + p.page;
  if (p.line_start != null)
    return p.line_start === p.line_end ? 'Line ' + p.line_start : 'Lines ' + p.line_start + '–' + p.line_end;
  return 'Location unavailable';
}
