import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';

let browser;
before(async () => {
  browser = await chromium.launch({ channel: 'chrome', headless: true });
});
after(async () => {
  await browser?.close();
});

async function workspace(t, api, width = 1280, mode = 'api') {
  const page = await browser.newPage({ viewport: { width, height: 800 } });
  t.after(() => page.close());
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  await page.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.host !== 'localhost') return route.abort();
    if (url.pathname.startsWith('/api/')) {
      if (api) return api(route, url.pathname);
      errors.push('Unexpected demo request');
      return route.abort();
    }
    const name = url.pathname.slice(1) || 'index.html';
    if (!/^[\w.-]+\.(html|css|js|mp4|vtt|mjs|pdf|md)$/.test(name)) return route.abort();
    // Serve byte ranges just like a seekable HTTP media server.
    if (name === 'training.mp4') {
      const bytes = await readFile(resolve('dist/web/browser', name));
      const range = route
        .request()
        .headers()
        ['range']?.match(/^bytes=(\d+)-(\d*)$/);
      const start = Number(range?.[1] || 0);
      const end = Number(range?.[2] || bytes.length - 1);
      const headers = { 'Accept-Ranges': 'bytes' };
      if (range) headers['Content-Range'] = 'bytes ' + start + '-' + end + '/' + bytes.length;
      return route.fulfill({
        status: range ? 206 : 200,
        headers,
        contentType: 'video/mp4',
        body: bytes.subarray(start, end + 1),
      });
    }
    await route.fulfill({ path: resolve('dist/web/browser', name) });
  });
  await page.goto('http://localhost/' + (api ? '?mode=' + mode : ''));
  return page;
}

test('demo handles scoped claims, clearing, no selection and mobile reflow', async (t) => {
  const p = await workspace(t, null, 375);
  await p.locator('.example').first().click();
  await p.getByText(/00:04–00:10/).waitFor();
  assert.equal(await p.locator('article').count(), 3);
  await p.getByLabel(/Policy manuals/).uncheck();
  await p.locator('.example').first().waitFor();
  assert.equal(await p.locator('article').count(), 0);
  await p.locator('.example').first().click();
  await p.getByText(/Partial answer/).waitFor();
  assert.equal(await p.locator('article').count(), 1);
  await p.getByLabel(/Training videos/).uncheck();
  await p.getByText(/Select 1–20/).waitFor();
  assert.ok(await p.getByRole('textbox').isDisabled());
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
});

test('library loading, outage, retry and empty state', async (t) => {
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  let failed = false;
  const p = await workspace(t, async (r) => {
    await gate;
    if (failed) return r.fulfill({ json: { sources: [] } });
    failed = true;
    return r.fulfill({ status: 503 });
  });
  await p.getByText(/Loading your library/).waitFor();
  release();
  await p.getByText('Try again').click();
  await p.getByText(/No folders available/).waitFor();
});

const sources = ['alpha', 'beta'].map((source_id) => ({ source_id, kind: 'folder' }));
const answer = {
  status: 'supported',
  simulated: true,
  missing: [],
  claims: [
    {
      source_id: 'alpha',
      document_id: 'guide',
      version: '1',
      chunk_id: 'one',
      text: 'Verified sample',
      spans: [{ location: { page: 3 } }],
    },
  ],
};
async function ask(p) {
  await p.getByRole('textbox').fill('Which guide?');
  await p.getByRole('textbox').press('Enter');
}

test('API scope, failed request, retry, citation, denied access', async (t) => {
  const requests = [];
  const p = await workspace(t, (r, path) => {
    if (path.endsWith('/sources')) return r.fulfill({ json: { sources } });
    requests.push(r.request().postDataJSON());
    if (requests.length === 1) return r.fulfill({ status: 503 });
    if (requests.length === 2) return r.fulfill({ json: answer });
    return r.fulfill({ status: 403 });
  });
  await p.getByLabel(/beta/).uncheck();
  await ask(p);
  await p.getByText('Retry').click();
  await p.getByText(/Page 3/).waitFor();
  assert.deepEqual(
    requests,
    [1, 2].map(() => ({ question: 'Which guide?', source_ids: ['alpha'] })),
  );
  await p.getByRole('button', { name: /Page 3/ }).click();
  await p.getByText(/Document unavailable/).waitFor();
  assert.equal(await p.locator('blockquote').innerText(), 'Verified sample');
  await p.keyboard.press('Escape');
  await p.locator('dialog').waitFor({ state: 'detached' });
  await ask(p);
  await p.getByText(/Library unavailable/).waitFor();
  assert.equal(await p.locator('article').count(), 0);
});

test('conflicting facts keep both citations and show a warning until scope changes', async (t) => {
  const page = await workspace(t, (route, path) => {
    if (path.endsWith('/sources')) return route.fulfill({ json: { sources } });
    const claims = sources.map(({source_id}, i) => ({
      ...answer.claims[0], source_id, document_id: 'manual' + i,
      chunk_id: 'chunk' + i, text: 'Check ' + (15 + i * 5) + ' items.',
    }));
    return route.fulfill({json: {...answer, status: 'partial', claims,
      message: 'Sources disagree. Check both citations.'}});
  });
  await page.getByRole('textbox').fill('How many items?');
  await page.getByRole('textbox').press('Enter');
  await page.getByText(/Sources disagree/).waitFor();
  assert.equal(await page.locator('article .cite').count(), 2);
  assert.equal(await page.getByText(/Missing supporting details/).count(), 0);
  await page.getByLabel(/beta/).uncheck();
  await page.getByText('What would you like to know?').waitFor();
  assert.equal(await page.locator('article').count(), 0);
  assert.equal(await page.getByText(/Sources disagree/).count(), 0);
});

test('stale and out-of-scope answers never render', async (t) => {
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  let calls = 0;
  const p = await workspace(t, async (r, path) => {
    if (path.endsWith('/sources')) return r.fulfill({ json: { sources } });
    if (++calls === 1) await gate;
    await r.fulfill({ json: answer });
  });
  await ask(p);
  await p.getByText(/Checking selected/).waitFor();
  await p.getByLabel(/alpha/).uncheck();
  release();
  await ask(p);
  await p.getByText('Retry').waitFor();
  assert.equal(await p.locator('article').count(), 0);
});
test('unknown demo question abstains and new chat restores examples', async (t) => {
  const p = await workspace(t);
  await ask(p);
  await p.getByText(/No matching example/).waitFor();
  assert.equal(await p.locator('article').count(), 0);
  await p.getByRole('button', { name: 'New chat' }).click();
  await p.getByText('Try a Cedarline example').waitFor();
});

test('two timestamp citations, synchronized playback and transcript search', async (t) => {
  const p = await workspace(t);
  await p.locator('.example').first().click();
  await p.getByRole('button', { name: /00:04–00:10/ }).click();
  const video = p.locator('video');
  const active = p.locator('.cue[aria-current=true]');
  await active.filter({ hasText: 'renewal reviewer' }).waitFor();
  await p.waitForFunction(() => Math.abs(document.querySelector('video').currentTime - 4) < 0.1);
  const search = p.getByRole('searchbox');
  await search.fill('xyz');
  await p.getByText('No matching passages.').waitFor();
  await search.fill('MANUAL');
  await p.locator('.cue').click();
  await p.waitForFunction(() => Math.abs(document.querySelector('video').currentTime - 10) < 0.1);
  await search.fill('');
  await active.filter({ hasText: 'current manual' }).waitFor();
  await p.getByText('Return to citation', { exact: false }).click();
  await active.filter({ hasText: 'renewal reviewer' }).waitFor();
  await video.evaluate((v) => {
    v.muted = true;
    v.currentTime = 9.8;
    return v.play();
  });
  await active.filter({ hasText: 'current manual' }).waitFor();
  await p.keyboard.press('Escape');
  await p.locator('dialog').waitFor({ state: 'detached' });
  await p.getByRole('button', { name: 'New chat' }).click();
  await p.getByText('What should I open to check exceptions?').click();
  await p.getByRole('button', { name: /00:10–00:15/ }).click();
  await active.filter({ hasText: 'current manual' }).waitFor();
  await p.waitForFunction(() => Math.abs(document.querySelector('video').currentTime - 10) < 0.1);
  await p.getByRole('button', { name: 'Close player' }).click();
  await p.locator('dialog').waitFor({ state: 'detached' });
});

test('missing video leaves citation readable on mobile', async (t) => {
  const p = await workspace(t, null, 375);
  await p.route('**/training.mp4', (r) => r.fulfill({ status: 404 }));
  await p.locator('.example').first().click();
  await p.getByRole('button', { name: /00:04–00:10/ }).click();
  await p.getByText(/Video unavailable/).waitFor();
  await p.locator('blockquote').filter({ hasText: 'reviewer' }).waitFor();
  assert.ok(await p.locator('dialog').evaluate((d) => d.scrollWidth <= d.clientWidth));
});

test('opens the cited PDF page, highlights the matching row and returns from another page', async (t) => {
  const p = await workspace(t);
  await p.getByText('Which queue and code apply to cancellation?').click();
  await p.getByRole('button', { name: /review.pdf/ }).click();
  await p.getByText('Page 2 of 3').waitFor();
  assert.equal(await p.locator('.highlight').count(), 3);
  assert.ok(await p.locator('canvas').evaluate((c) => c.width > 0 && c.height > 0));
  await p.getByText('Previous').click();
  await p.getByText('Page 1 of 3').waitFor();
  assert.equal(await p.locator('.highlight').count(), 0);
  await p.getByText('Return to cited page').click();
  await p.getByText('Page 2 of 3').waitFor();
  await p.keyboard.press('Escape');
  await p.locator('dialog').waitFor({ state: 'detached' });
});

test('manual highlights just the cited quote on line 12 on mobile', async (t) => {
  const p = await workspace(t, null, 375);
  await p.getByText('Where do I log the reason for review?').click();
  await p.getByRole('button', { name: /Lines 10–12/ }).click();
  await p.locator('mark').waitFor();
  assert.equal(await p.locator('.selected small').innerText(), '12');
  assert.equal(await p.locator('mark').innerText(), 'Record the reason under NW_REVIEW_REASON.');
  assert.ok(await p.locator('dialog').evaluate((d) => d.scrollWidth <= d.clientWidth));
  await p.getByRole('button', { name: 'Close document' }).click();
  await p.locator('dialog').waitFor({ state: 'detached' });
});

test('changed manual and missing PDF fall back to the original excerpt', async (t) => {
  const p = await workspace(t);
  await p.route('**/manual.md', (r) => r.fulfill({ body: 'Changed document' }));
  await p.route('**/review.pdf', (r) => r.fulfill({ status: 404 }));
  await p.locator('.example').first().click();
  await p.getByRole('button', { name: /Lines 5–9/ }).click();
  await p.getByText(/Document unavailable/).waitFor();
  await p.locator('blockquote').filter({ hasText: 'identity mismatch' }).waitFor();
  assert.equal(await p.locator('mark').count(), 0);
  await p.keyboard.press('Escape');
  await p.getByRole('button', { name: 'New chat' }).click();
  await p.getByText('Which queue and code apply to cancellation?').click();
  await p.getByRole('button', { name: /review.pdf/ }).click();
  await p.getByText(/Document unavailable/).waitFor();
  await p.locator('blockquote').filter({ hasText: 'NR-50' }).waitFor();
});

test('follow-ups navigate cited cues with bounded history and reset on new chat or folder change', async (t) => {
  const p = await workspace(t);
  const next = 'What happens next?';
  const back = 'What came before?';
  const follow = async (question, range) => {
    await p.getByRole('button', { name: question, exact: true }).click();
    await p.locator('button.cite').last().filter({ hasText: range }).waitFor();
  };
  await p.locator('.example').nth(1).click();
  await follow(next, '00:10–00:15');
  await follow(back, '00:04–00:10');
  await follow(next, '00:10–00:15');
  await follow(back, '00:04–00:10');
  await follow(next, '00:10–00:15');
  await follow(back, '00:04–00:10');
  assert.equal(await p.locator('.question').count(), 6);
  await p.getByRole('button', { name: 'New chat' }).click();
  const verifyReset = async () => {
    await p.getByRole('textbox').fill(next);
    await p.getByRole('textbox').press('Enter');
    await p.getByText(/No adjacent passage/).waitFor();
    assert.equal(await p.locator('article').count(), 0);
  };
  await verifyReset();
  await p.getByRole('button', { name: 'New chat' }).click();
  await p.locator('.example').first().click();
  await p.getByRole('button', { name: next, exact: true }).waitFor();
  await p.getByLabel(/Policy manuals/).uncheck();
  await verifyReset();
});

test('API sends only the opaque reference and clears idle conversation state', async (t) => {
  const token = '1'.repeat(32);
  const requests = [];
  const p = await workspace(t, (r, path) => {
    if (path.endsWith('/sources')) return r.fulfill({ json: { sources } });
    requests.push(r.request().postDataJSON());
    return r.fulfill({ json: { ...answer, conversation_id: token } });
  });
  await p.clock.install();
  await ask(p);
  await p.getByRole('button', { name: 'What happens next?', exact: true }).click();
  await p.getByRole('button', { name: 'What happens next?', exact: true }).waitFor();
  await p.locator('.question').nth(1).waitFor();
  await p.locator('article').nth(1).waitFor();
  assert.deepEqual(requests[1], {
    question: 'What happens next?',
    source_ids: ['alpha', 'beta'],
    conversation_id: token,
  });
  await p.clock.fastForward(901000);
  await p.getByText('What would you like to know?').waitFor();
  assert.equal(await p.locator('article').count(), 0);
});

test('private pilot requires review before indexing and seeks to the answer', async (t) => {
  const file = await readFile(new URL('../../samples/feasibility/cedarline.mp4', import.meta.url));
  const steps = [];
  const record = { state: 'review', job_id: 'job', text: 'WEBVTT\n\n', revision: 0, clips: 1, pilot: true };
  const quote = 'At Cedarline, Priya checks 15 renewals.';
  const page = await workspace(t, async (route, path) => {
    const reply = (json) => route.fulfill({ json });
    if (path.endsWith('/sources')) return reply({ sources: [], profile: 'pilot', keyword_search: true, hosted_chat: false });
    if (path.endsWith('/documents')) return reply({ job_id: 'job', document_id: 'clip' });
    if (path.endsWith('/job') || path.endsWith('/clip')) return reply(record);
    if (path.endsWith('/media')) return route.fulfill({ contentType: 'video/mp4', body: file });
    const action = path.split('/').pop();
    steps.push(action);
    const data = route.request().postDataJSON();
    if (action !== 'approve') assert.deepEqual(data, { action, free_unbilled: true });
    if (action === 'audio') {
      record.revision = 1;
      record.text += '00:00:00.947 --> 00:00:03.967\n' + quote.replace('Cedarline', 'C-line');
    } else if (action === 'approve') {
      assert.ok(data.text.endsWith(quote));
      record.state = 'completed';
      record.text = data.text;
    } else if (action === 'index') record.indexed = true;
    else if (action === 'ask') return reply({
      status: 'supported', claims: [{ text: quote, spans: [{ location: { start_ms: 947, end_ms: 3967 } }] }],
    });
    return reply({});
  }, 1280, 'local');
  page.on('dialog', (dialog) => dialog.accept());
  await page.getByLabel('Local operator token').fill('test-operator');
  await page.getByText('Connect', {exact:true}).click();
  await page.locator('input[type=file]').setInputFiles({ name: 'cedarline.mp4', mimeType: 'video/mp4', buffer: file });
  await page.getByText('Transcribe sample with Gemini').click();
  await page.getByText(/Check names/).waitFor();
  const editor = page.locator('textarea');
  await editor.fill((await editor.inputValue()).replace('C-line', 'Cedarline'));
  await page.getByText('Approve and index locally').click();
  const ask = page.getByText(/Ask Gemini/);
  await ask.waitFor();
  assert.ok(await ask.isDisabled());
  await page.getByText('Index with Gemini').click();
  await ask.click();
  const answer = page.locator('dialog article button');
  await answer.waitFor();
  assert.equal((await answer.innerText()).trim(), '00:00 · ' + quote);
  const player = page.locator('dialog video');
  await player.evaluate(video => { video.currentTime = 6; });
  await page.waitForFunction(() => {
    const video = document.querySelector('dialog video');
    return !video.seeking && Math.abs(video.currentTime - 6) < 0.01;
  });
  await answer.click();
  await page.waitForFunction(() => {
    const video = document.querySelector('dialog video');
    return !video.seeking && Math.abs(video.currentTime - 0.947) < 0.01;
  });
  await player.evaluate(video => { video.muted = true; return video.play(); });
  await page.waitForFunction(() => document.querySelector('dialog video').currentTime >= 3.967);
  await player.evaluate(video => video.pause());
  assert.deepEqual(steps, ['audio', 'approve', 'index', 'ask']);
});

test('private connection handles rejection, empty libraries and disconnect without persisting secrets', async (t) => {
  const requests = [];
  const page = await workspace(t, async (route, path) => {
    requests.push(path);
    const token = route.request().headers().authorization;
    if (token !== 'Bearer allowed') return route.fulfill({status: 401, json: {}});
    return route.fulfill({json: {sources: [], profile:'private', keyword_search:true, hosted_chat:false}});
  }, 1280, 'private');
  const token = page.getByLabel('Local operator token');
  await token.waitFor();
  assert.deepEqual(requests, []);
  await token.press('Enter');
  await page.getByText('Enter the operator token first.').waitFor();
  assert.deepEqual(requests, []);
  await token.fill('wrong');
  await token.press('Enter');
  await page.getByText(/Token rejected/).waitFor();
  assert.equal(await token.inputValue(), '');
  assert.equal(await page.getByRole('button', {name:'Upload files',exact:true}).count(), 0);
  await token.fill('allowed');
  await token.press('Enter');
  await page.getByText('Connected · Private library').waitFor();
  await page.getByText(/Your library is empty/).waitFor();
  await page.getByRole('button', {name:'Upload files',exact:true}).waitFor();
  await page.getByText('Disconnect', {exact:true}).click();
  await token.waitFor();
  assert.equal(await token.inputValue(), '');
  assert.equal(await page.getByRole('button', {name:'Upload files',exact:true}).count(), 0);
  assert.deepEqual(requests, ['/api/v1/sources','/api/v1/sources']);
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
});

test('private workspace fails closed on a development API or an outage', async (t) => {
  let calls = 0;
  const page = await workspace(t, route => ++calls === 1
    ? route.fulfill({json: {profile:'development', keyword_search:false, hosted_chat:false, sources}})
    : route.fulfill({status:503, json:{}}), 1280, 'local');
  for (const message of [/does not provide the private workspace/, /Check the local API/]) {
    await page.getByLabel('Local operator token').fill('test-token');
    await page.getByText('Connect', {exact:true}).click();
    await page.getByText(message).waitFor();
    assert.equal(await page.getByText('Index sample library').count(), 0);
  }
});

test('private viewer rejects changed bytes and unavailable originals without displaying replacements', async (t) => {
  let attempts = 0;
  const page = await workspace(t, async (route, path) => {
    if (path.endsWith('/sources')) return route.fulfill({json:{sources,profile:'private',keyword_search:true,hosted_chat:false}});
    if (path.endsWith('/answers')) return route.fulfill({json:{...answer,simulated:false}});
    assert.ok(path.endsWith('/original'));
    assert.equal(route.request().headers().authorization, 'Bearer local-test');
    assert.equal(route.request().postDataJSON().document_id, 'guide');
    return route.fulfill({status: ++attempts === 1 ? 200 : 403, body:'Stale replacement'});
  }, 1280, 'private');
  await page.getByLabel('Local operator token').fill('local-test');
  await page.getByText('Connect',{exact:true}).click();
  const question = page.getByRole('textbox',{name:'Question'});
  await question.fill('Which guide?');
  await question.press('Enter');
  for (let i = 0; i < 2; i++) {
    await page.locator('article .cite').click();
    await page.getByText('This source changed or is unavailable.').waitFor();
    assert.equal(await page.getByText('Stale replacement').count(), 0);
    await page.getByRole('button',{name:'Close',exact:true}).click();
  }
});

test('private file picker scopes the answer to a nested folder and blocks foreign citations', async (t) => {
  const items = ['Training/a.txt', 'Training/sub/b.txt', 'Other/c.txt'].map((path, i) =>
    ({id: 'doc' + i, path, source: 'mounted', state:'completed', video:false, job:'job' + i}));
  const requests = [];
  const page = await workspace(t, async (route, path) => {
    const reply = json => route.fulfill({json});
    if (path.endsWith('/sources')) return reply({
      sources:[{source_id:'mounted',kind:'folder'}], profile:'private', keyword_search:true, hosted_chat:false,
    });
    if (path.endsWith('/library')) return reply({mounted:true, items});
    if (path.endsWith('/answers')) {
      requests.push(route.request().postDataJSON());
      return reply({status:'supported', simulated:false, missing:[], claims:[{
        document_id:'doc2', source_id:'mounted', version:'v1', chunk_id:'c', text:'Outside scope',
        spans:[{location:{line_start:1,line_end:1}}],
      }]});
    }
    return route.abort();
  }, 1280, 'private');
  await page.getByLabel('Local operator token').fill('test-operator');
  await page.getByText('Connect',{exact:true}).click();
  await page.getByText('Manage files',{exact:true}).click();
  await page.locator('select').selectOption('mounted/Training/');
  await page.getByText('Select visible').click();
  await page.getByText('Search selected files').click();
  const question = page.getByRole('textbox',{name:'Question'});
  await question.fill('Which queue?');
  await question.press('Enter');
  await page.getByText(/Answer unavailable/).waitFor();
  assert.deepEqual(requests[0].document_ids,['doc0','doc1']);
  assert.equal(await page.getByText('Outside scope').count(),0);
  await page.getByText('Use whole sources').click();
  await page.getByText('What would you like to know?').waitFor();
});
