// Use only the two synthetic codes installed by the isolated Python server.
import assert from 'node:assert/strict';

export async function locked(page) {
  await page.getByText('Invitation required').waitFor();
  await page.getByRole('button', {name:'Open library'}).waitFor();
  assert.equal(await page.locator('input[type=file],video,textarea,[data-testid="stChatMessage"]').count(), 0);
  assert.equal(await page.getByLabel('Gemini API key').count(), 0);
  assert.equal(await page.getByText('Try sample library').count(), 0);
  assert.equal(await page.getByLabel('Invite code', {exact:true}).inputValue(), '');
}

export async function enter(page, letter) {
  await locked(page);
  await page.getByLabel('Invite code', {exact:true}).fill(letter.repeat(43));
  await page.getByRole('button', {name:'Open library'}).click();
  if (letter === 'X') {
    await page.getByText('Invite code not accepted.').waitFor();
    await locked(page);
    return;
  }
  await page.getByText('Try sample library').waitFor();
  await page.getByLabel('Invite code', {exact:true}).waitFor({state:'detached'});
  assert.ok(!page.url().includes(letter.repeat(43)));
}
