// Run only from the disposable Python release harness against the real private API.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright-core';

const port = Number(process.argv[2]);
assert.ok(Number.isInteger(port) && port > 0 && port <= 65535);
const origin = 'http://127.0.0.1:' + port;
const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  await page.route('**/*', route =>
    new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await page.goto(origin + '/?mode=private');
  await page.getByLabel('Local operator token').fill(readFileSync(0, 'utf8'));
  await page.getByText('Connect', {exact: true}).click();
  await page.getByText(/Connected · Private library/).waitFor();
  const question = page.getByRole('textbox', {name: 'Question'});
  async function ask() {
    await question.fill('Who checks renewals and where do I record the reason?');
    const pending = page.waitForResponse(response => response.url() === origin + '/api/v1/answers');
    await question.press('Enter');
    const response = await pending;
    assert.equal(response.status(), 200);
    assert.equal(response.request().postDataJSON().conversation_id, undefined);
    return response.json();
  }
  const both = await ask();
  assert.equal(both.simulated, false);
  assert.equal(both.status, 'supported');
  assert.ok(both.conversation_id);
  await page.locator('article').filter({hasText:'Priya'}).getByText(/00:01/).waitFor();
  await page.locator('article').filter({hasText:'NW_REVIEW_REASON'}).getByText(/Line/i).waitFor();
  await page.locator('article').filter({hasText:'Priya'}).locator('.cite').click();
  await page.getByText(/Cited range · 00:01.139–00:03.739/).waitFor();
  await page.locator('dialog .current').filter({hasText:'Priya'}).waitFor();
  await page.getByRole('button', {name:'Close',exact:true}).click();
  await page.locator('article').filter({hasText:'NW_REVIEW_REASON'}).locator('.cite').click();
  await page.locator('dialog mark').filter({hasText:'NW_REVIEW_REASON'}).waitFor();
  await page.getByRole('button',{name:'Close document'}).click();
  await question.fill('Which desk and Cancellation Policy NR-50 and which exceptions apply and who checks renewals?');
  await question.press('Enter');
  await page.locator('article').filter({hasText:'coral desk'}).locator('.cite').click();
  await page.locator('dialog mark').filter({hasText:'coral desk'}).waitFor();
  await page.getByRole('button',{name:'Close document'}).click();
  await page.locator('article').filter({hasText:'NR-50'}).locator('.cite').click();
  await page.getByText('Page 1 of 1').waitFor();
  await page.locator('dialog .highlight').first().waitFor();
  await page.getByRole('button',{name:'Close document'}).click();
  await page.locator('article').filter({hasText:'pending cancellation request'}).locator('.cite').click();
  await page.locator('dialog strong').filter({hasText:'Eligibility exceptions'}).waitFor();
  await page.getByRole('button',{name:'Close document'}).click();
  await page.locator('article').filter({hasText:'Priya'}).last().locator('.cite').click();
  await page.locator('dialog .current').waitFor();
  await page.getByRole('button', {name:'Close',exact:true}).click();
  await page.getByRole('checkbox', {name:/eligibility/i}).uncheck();
  await page.getByText('What would you like to know?').waitFor();
  const narrowed = await ask();
  assert.equal(narrowed.status, 'partial');
  assert.deepEqual(narrowed.claims.map(c => c.source_id), ['uploads']);
  await page.getByText(/Partial answer/).waitFor();
  assert.equal(await page.getByText(/NW_REVIEW_REASON/).count(), 0);
  console.log('PASS Chrome private cross-source citations, scope reset and partial answer');
} finally {
  await browser.close();
}
