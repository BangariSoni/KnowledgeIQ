// Synchronize real uploads and processing clicks across isolated browser contexts.
import {chromium} from 'playwright-core';
import {enter, locked} from './invite.mjs';
import assert from 'node:assert/strict';
import {statSync} from 'node:fs';

const origin = 'http://127.0.0.1:' + Number(process.argv[2]);
const size = Number(process.argv[3]);
assert.ok([30,50,60,75,100].includes(size));
const clips = process.argv.slice(4);
const browser = await chromium.launch({channel:'chrome', headless:true});
try {
  const pages = await Promise.all(clips.map(async (clip, i) => {
    assert.equal(statSync(clip).size, size * 1024 ** 2);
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
      return video?.src.startsWith('blob:') && video.duration > 170;
    }, null, {timeout:60000});
    const seconds = ((performance.now()-ready)/1000).toFixed(2);
    // Exercise native playback and seeking in the browser.
    await page.evaluate(async () => {
      const video = document.querySelector('video');
      video.muted = true;
      video.currentTime = 10;
      await video.play();
    });
    await page.waitForFunction(() => document.querySelector('video')?.currentTime > 10.25, null, {timeout:60000});
    await page.evaluate(() => document.querySelector('video').pause());
    const text = await field.inputValue();
    assert.match(text,/seven|7 days/i);
    console.log('visitor',i+1,'draft_s',seconds);
    return {field, text, page, i};
  }));
  // Submit the last edit immediately without waiting for blur or an intermediate render.
  await Promise.all(results.map(async ({field, text, page, i}) => {
    const cues = text.match(/-->/g)?.length;
    assert.ok(cues > 0);
    await page.getByText('clip'+i+'.mp4', {exact:false}).first().waitFor();
    assert.equal(await page.locator('[data-testid="stException"]').count(),0);
    await field.fill(text.replace('seven days', 'seven days for visitor ' + (i+1)));
    await page.getByRole('button',{name:'Approve transcript'}).click();
    await page.getByText('1 of 1 sources').waitFor();
  }));
  console.log('PASS approvals',results.length,'total_s',((performance.now()-start)/1000).toFixed(2));
  await Promise.all(pages.map(async (page,i) => {
    const chat = page.locator('[data-testid="stChatInput"] textarea').first();
    await chat.fill('What is the review period?');
    await chat.press('Enter');
    await page.getByRole('button',{name:/00:00:10/}).waitFor();
    assert.equal(await page.getByText('clip'+(1-i)+'.mp4').count(),0);
  }));
  const opened = performance.now();
  await Promise.all(pages.map(async (page,i) => {
    await page.getByRole('button',{name:/00:00:10/}).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByText('clip'+i+'.mp4', {exact:false}).waitFor();
    await page.waitForFunction(marker => {
      const v = document.querySelector('[role="dialog"] video');
      return v?.src.startsWith('blob:') && v.duration > 170 && Math.abs(v.currentTime-10)<0.2 &&
        v.textTracks[0]?.cues?.[0]?.text.includes(marker);
    }, 'seven days for visitor '+(i+1), {timeout:60000});
    await dialog.locator('video').evaluate(v => { v.muted=true; return v.play(); });
    await page.waitForFunction(() => document.querySelector('video')?.currentTime > 10.3);
  }));
  console.log('PASS approved citations',pages.length,'playback_s',((performance.now()-opened)/1000).toFixed(2));
  await Promise.all(pages.map(async page => {
    const urls = await page.locator('video').evaluate(v => [v.src,v.querySelector('track').src]);
    await page.keyboard.press('Escape');
    await page.getByRole('dialog').waitFor({state:'detached'});
    for (const url of urls) {
      assert.ok(url.startsWith('blob:'));
      assert.equal(await page.evaluate(u => fetch(u).then(()=>true,()=>false),url), false);
    }
  }));
  await Promise.all(pages.map(page => page.getByRole('button',{name:'Clear session'}).click()));
  await Promise.all(pages.map(locked));
  console.log('PASS playback, seek and sign-out', size, 'MiB');
  await Promise.all(browser.contexts().map(context => context.close()));
} finally {
  await browser.close();
}
