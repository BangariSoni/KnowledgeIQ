// Synchronize real uploads and processing clicks across isolated browser contexts.
import {chromium} from 'playwright-core';
import {enter, locked} from './invite.mjs';
import assert from 'node:assert/strict';
import {statSync} from 'node:fs';

const origin = 'http://127.0.0.1:' + Number(process.argv[2]);
const clips = process.argv.slice(3);
const browser = await chromium.launch({channel:'chrome', headless:true});
try {
  const pages = await Promise.all(clips.map(async (clip, i) => {
    assert.equal(statSync(clip).size, 30 * 1024 ** 2);
    const page = await browser.newPage();
    await page.route('**/*', route => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort());
    await page.goto(origin);
    await enter(page, i ? 'B' : 'A');
    await page.getByText(/I authorize these transfers/).click();
    console.log('Simulated Gemini only');
    return page;
  }));
  const start = performance.now();
  const processButton = page => page.getByRole('button',{name:'Process files (1 ready)'});
  await Promise.all(pages.map(async (page,i) => {
    await page.locator('input[type=file]').setInputFiles(clips[i]);
    await processButton(page).waitFor();
  }));
  const ready = performance.now();
  console.log('upload_s', ((ready-start)/1000).toFixed(2));
  const results = await Promise.all(pages.map(async (page,i) => {
    await processButton(page).click();
    const field = page.getByLabel('Edit WebVTT cues before indexing');
    await field.or(page.getByText(/Could not process/)).first().waitFor({timeout:180000});
    assert.ok(await field.isVisible(), 'Draft failed');
    await page.waitForFunction(() => {
      const video = document.querySelector('video');
      return video?.src.startsWith('data:video/mp4;base64,') && video.duration > 170;
    }, null, {timeout:60000});
    const seconds = ((performance.now()-ready)/1000).toFixed(2);
    const text = await field.inputValue();
    assert.match(text,/seven|7 days/i);
    const cues = text.match(/-->/g)?.length;
    assert.ok(cues > 0);
    await page.getByText('clip'+i+'.mp4', {exact:false}).first().waitFor();
    console.log('visitor',i+1,'draft_s',seconds,'cues',cues);
    return seconds;
  }));
  await Promise.all(pages.map(async page => {
    await page.getByRole('button',{name:'Approve transcript'}).click();
    await page.getByText('1 of 1 sources').waitFor();
  }));
  console.log('PASS approvals',results.length,'total_s',((performance.now()-start)/1000).toFixed(2));
  await Promise.all(pages.map(page => page.getByRole('button',{name:'Clear session'}).click()));
  await Promise.all(pages.map(locked));
  await Promise.all(browser.contexts().map(context => context.close()));
} finally {
  await browser.close();
}
