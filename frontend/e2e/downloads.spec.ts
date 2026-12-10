/* The files a person takes out of the app: the exit plan as a spreadsheet and as a report. Clicked in a real browser, because
   the download is fetched with the sign-in headers and saved by the page, which only a browser shows to work. */
import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

let projectId = '';

test.beforeAll(async ({ request }) => {
  test.setTimeout(240_000);
  await expect.poll(async () => {
    const demo = await (await request.get('/api/v1/demo')).json();
    return demo.project_id && !demo.loading ? demo.project_id : '';
  }, { timeout: 230_000, intervals: [1_000] }).not.toBe('');
  projectId = (await (await request.get('/api/v1/projects')).json())[0].id;
});

test('the exit plan downloads as a spreadsheet and as a report', async ({ page }) => {
  await page.goto(`/p/${projectId}/readiness/exit-plan`);
  await expect(page.getByRole('button', { name: 'Export CSV' })).toBeVisible();

  const [csv] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export CSV' }).click()]);
  expect(csv.suggestedFilename()).toMatch(/^exit-plan-.*\.csv$/);
  expect(readFileSync((await csv.path())!, 'utf8').split('\n')[0]).toContain('area,feature,key,verdict');

  const [report] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export report' }).click()]);
  expect(report.suggestedFilename()).toMatch(/^exit-plan-.*\.md$/);
  expect(readFileSync((await report.path())!, 'utf8')).toMatch(/^# Exit plan: /);
  await expect(page.locator('.note.error')).toHaveCount(0);
});
