// Run only via tools.portfolio_check, with synthetic inputs and an isolated loopback server.
import assert from 'node:assert/strict';
import { statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { chromium } from 'playwright-core';
import {enter, locked} from './invite.mjs';

const origin = 'http://127.0.0.1:' + Number(process.argv[2]);
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const errors = [];
const sharedMedia = [];
const keyField = page => page.locator('input[type=password]');
const consent = page => page.locator('[data-testid="stCheckbox"] input').first();
async function checkEmpty(page) {
  await page.getByText('Try sample library').waitFor();
  await keyField(page).waitFor();
  assert.equal(await keyField(page).inputValue(), '');
  assert.equal(await consent(page).isChecked(), false);
  assert.equal(await page.locator('video, [data-testid="stChatMessage"], textarea').count(), 0);
  assert.equal(await page.locator('input[type=file]').evaluate(el => el.files.length), 0);
  assert.equal(await page.getByRole('button',{name:'Process files',exact:true}).isDisabled(), true);
}
async function capture(page, name) {
  if (!process.env.KIQ_VISUAL) return;
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  await page.screenshot({path: '.ij-runs/portfolio-' + name + '.png'});
}
async function visitor(letter) {
  const page = await browser.newPage();
  page.setDefaultTimeout(15000);
  await page.route('**/*', route => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort());
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', req => {
    if (new URL(req.url()).pathname.startsWith('/media/')) sharedMedia.push(req.resourceType());
  });
  await page.goto(origin);
  if (letter === 'A') await enter(page, 'X');
  await enter(page, letter);
  await checkEmpty(page);
  await page.getByText(/I authorize these transfers/).click();
  return page;
}
const click = (page, name) => page.getByRole('button', { name }).first().click();
const close = async page => {
  await page.keyboard.press('Escape');
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
};
let page;
try {
  page = await visitor('A');
  const second = await visitor('B');
  console.log('PASS locked workspace, invalid code and independent invite access');
  await keyField(second).fill('synthetic-visitor-only');
  await keyField(second).press('Enter');
  assert.equal(await keyField(page).inputValue(), '');
  await capture(page, 'start');
  await second.setViewportSize({width:390, height:844});
  await capture(second, 'phone');
  await second.setViewportSize({width:1280, height:720});
  await click(page, 'Try sample library');
  await click(page, 'Who checks eligibility');
  await page.getByText(/Record the reason under/).first().waitFor();
  await capture(page, 'answer');
  await click(page, '00:00:04');
  const video = page.getByRole('dialog').locator('video');
  await video.waitFor();
  assert.ok(await video.evaluate(v => v.src.startsWith('data:video/mp4;base64,')));
  await page.waitForFunction(() => document.querySelector('video')?.textTracks[0]?.cues?.length === 3);
  await page.waitForFunction(() => document.querySelector('video')?.currentTime >= 3.9);
  await video.evaluate(v => { v.muted = true; return v.play(); });
  await page.waitForFunction(() => document.querySelector('video')?.currentTime > 4.3);
  await close(page);
  await click(page, 'Lines');
  await page.getByRole('dialog').getByText(/12\s+.*NW_REVIEW_REASON/).waitFor();
  await close(page);
  await click(page, 'What is NR-50');
  await click(page, 'Page 1');
  await page.getByRole('dialog').getByText(/NR-50/).first().waitFor();
  await close(page);
  await click(page, 'How much');
  await page.getByText(/enough evidence in your selected sources/).waitFor();
  const fallback = page.getByRole('button', {name:'Answer using general knowledge'});
  assert.equal(await fallback.count(), 1);
  const question = page.locator('[data-testid="stChatInput"] textarea').first();
  await question.fill('What is RAG?');
  await question.press('Enter');
  await fallback.nth(1).waitFor();
  assert.equal(await page.getByText(/Simulated general answer/).count(), 0);
  await fallback.nth(1).click();
  await page.getByText(/Simulated general answer/).waitFor();
  await page.getByText(/General knowledge · Gemini/).waitFor();
  assert.equal(await fallback.count(), 1);
  await click(page, 'What is NR-50');
  await page.getByRole('button',{name:'Page 1'}).nth(1).waitFor();
  assert.equal(await page.getByText(/Simulated general answer/).count(), 1);
  console.log('PASS opt-in general answer and return to cited answers');
  await page.getByText('Inspect retrieval', {exact:false}).first().click();
  await page.getByText(/Scores measure/).first().waitFor();
  await page.locator('[data-testid="stCheckbox"]').nth(1).click();
  await page.getByText(/2 of 3/).waitFor();
  assert.equal(await page.locator('[data-testid="stChatMessage"]').count(), 0);
  assert.equal(await second.getByText('manual.md').count(), 0);
  console.log('PASS sample, playback, citations, refusal, scope and second visitor');
  const first = page;
  page = second;
  const start = performance.now();
  const clip = process.argv[3];
  assert.equal(statSync(clip).size, 30 * 1024 ** 2);
  await page.locator('input[type=file]').setInputFiles([clip, join(dirname(clip), 'guide.md')]);
  await page.getByRole('button', {name:'Process files (2 ready)'}).waitFor({timeout:30000});
  console.log('PASS 30 MiB MP4 and Markdown ready');
  await click(page, 'Process files (2 ready)');
  const draft = page.getByLabel('Edit WebVTT cues before indexing');
  await draft.waitFor({timeout:60000});
  assert.equal(await page.getByText(/KIQ_METRIC/).count(), 0);
  await page.waitForFunction(() => document.querySelector('video')?.duration > 29);
  assert.equal(await first.locator('video').count(), 0);
  const original = await draft.inputValue();
  assert.match(original, /seven|7/i);
  await draft.fill(original.replace(/days/i, 'days (reviewed)'));
  await click(page, 'Approve transcript');
  await page.getByText(/2 of 2/).waitFor();
  const chat = page.locator('[data-testid="stChatInput"] textarea').first();
  await chat.fill('What is the review period and where do I log the reason?');
  await chat.press('Enter');
  await page.getByText(/Record the reason under/).first().waitFor();
  await page.getByText(/\(reviewed\)/).first().waitFor();
  assert.equal(await first.getByText('guide.md').count(), 0);
  await click(page, 'Clear session');
  await enter(page, 'B');
  await checkEmpty(page);
  assert.equal(await consent(first).isChecked(), true);
  assert.equal(await first.getByText('manual.md').count(), 1);
  assert.deepEqual(sharedMedia, []);
  console.log('PASS masked key, consent, media, independent sessions and reset');
  assert.equal(await page.getByText('guide.md').count(), 0);
  const upload = page.locator('input[type=file]');
  await upload.setInputFiles(join(dirname(clip), 'guide.md'));
  await page.getByRole('button',{name:'Process files (1 ready)'}).waitFor();
  await click(page, 'Clear session');
  await enter(page, 'B');
  await page.getByRole('button',{name:'Process files',exact:true}).waitFor();
  await checkEmpty(page);
  await upload.setInputFiles([
    {name:'training.mp4', mimeType:'video/mp4', buffer:Buffer.from('bad synthetic clip')},
    {name:'training.vtt', mimeType:'text/vtt', buffer:Buffer.from('never-show-this-content')}
  ]);
  await click(page, 'Process files (2 ready)');
  await page.getByText(/VIDEO_FORMAT/).waitFor();
  assert.ok(!(await page.locator('body').innerText()).includes('never-show-this-content'));
  await click(page, 'Clear session');
  await enter(page, 'B');
  await checkEmpty(page);
  await upload.setInputFiles('samples/eligibility/library/shared/manual.md');
  await click(page, 'Process files (1 ready)');
  await page.getByText(/1 of 1 sources/).waitFor();
  await page.getByText('Add files',{exact:true}).click();
  await upload.setInputFiles(['web/public/training.mp4','samples/eligibility/library/shared/training.vtt']);
  await click(page, 'Process files (2 ready)');
  await draft.waitFor();
  assert.match(await draft.inputValue(), /renewal reviewer checks eligibility/);
  assert.equal(await consent(page).isChecked(), false);
  console.log('PASS safe video diagnostics and manual followed by captioned MP4 without consent');
  await draft.fill('unsaved synthetic draft');
  await click(page, 'Clear session');
  await enter(page, 'B');
  await checkEmpty(page);
  await click(page, 'Try sample library');
  await click(page, 'What is NR-50');
  await page.getByText(/Review and enable Gemini access/).waitFor();
  assert.equal(await page.locator('[data-testid="stChatMessage"]').count(), 0);
  await page.getByText(/I authorize these transfers/).click();
  // Eight simulated attempts were consumed before clear. The process ceiling is ten.
  await click(page, 'What is NR-50');
  await page.getByRole('button',{name:'Page 1'}).first().waitFor();
  await click(page, 'How much');
  await page.getByText(/enough evidence in your selected sources/).waitFor();
  await click(page, 'What is NR-50');
  await page.getByText(/Request allowance exhausted/).waitFor();
  assert.equal(await page.getByText(/KIQ_METRIC/).count(), 0);
  assert.deepEqual(sharedMedia, []);
  console.log('PASS pending upload and draft reset, consent gate and shared request ceiling');
  await first.reload();
  await locked(first);
  assert.equal(await first.getByText('manual.md').count(), 0);
  assert.deepEqual(errors, []);
  console.log('PASS upload, simulated Gemini transcription, edit, approval, mixed answer and clear', Math.round(performance.now()-start), 'ms');
} catch (error) {
  if (page) console.error((await page.locator('body').innerText()).slice(-900));
  throw error;
} finally {
  await Promise.all(browser.contexts().map(context => context.close()));
  await browser.close();
}
