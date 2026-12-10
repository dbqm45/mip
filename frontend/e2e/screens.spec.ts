/* Every screen of MIP on the demo project, as a screenshot to compare against (see playwright.config.ts).

   The demo is built afresh for every run, so what changes from run to run (dates, commit hashes, durations) is replaced
   by fixed text before the picture is taken. Everything else on the screen is compared pixel for pixel. */
import { expect, test, type Page } from '@playwright/test';

const SCREENS: [name: string, path: string][] = [
  ['01-projects', '/'],
  ['02-new-project', '/projects/new'],
  ['03-activity', '/activity'],
  ['04-overview', ''],
  ['05-decisions', 'decisions'],
  ['06-features-side-by-side', 'features'],
  ['07-features-list', 'features/list'],
  ['08-features-by-layer', 'features/layers'],
  ['09-architecture', 'architecture'],
  ['10-reference-list', 'coverage'],
  ['11-gaps', 'gaps'],
  ['12-migration-backlog', 'backlog'],
  ['13-verification', 'verification'],
  ['14-readiness', 'readiness'],
  ['15-exit-plan', 'readiness/exit-plan'],
  ['16-how-it-was-analysed', 'readiness/analysis'],
  ['17-history', 'history'],
  ['18-analysis-runs', 'history/runs'],
  ['19-apps-and-repositories', 'setup'],
];

let projectId = '';

test.beforeAll(async ({ request }) => {
  // The API builds the demo in the background after it starts (scans, two analyses, two test runs).
  test.setTimeout(240_000);
  await expect.poll(async () => {
    const demo = await (await request.get('/api/v1/demo')).json();
    return demo.project_id && !demo.loading ? demo.project_id : '';
  }, { timeout: 230_000, intervals: [1_000] }).not.toBe('');
  const projects = await (await request.get('/api/v1/projects')).json();
  expect(projects[0]?.last_analysis_status).toBe('COMPLETED');
  projectId = projects[0].id;
});

/** Replaces what differs between two builds of the demo with text of the same shape. */
async function steady(page: Page) {
  await page.evaluate(() => {
    const rules: [RegExp, (m: string) => string][] = [
      [/\b\d{1,2}\/\d{1,2}\/\d{2,4}(, \d{1,2}:\d{2}(:\d{2})? ?[AP]M)?/g, (m) => (m.includes(',') ? '1/1/26, 12:00 PM' : '1/1/26')],
      [/\b\d{1,2}:\d{2}(:\d{2})? ?[AP]M\b/g, () => '12:00 PM'],
      [/\b[0-9a-f]{7,40}\b/g, (m) => (/\d/.test(m) && /[a-f]/.test(m) ? '0'.repeat(m.length) : m)],  // a commit
      [/\b\d+(\.\d+)? ?(ms|s)\b/g, () => '1 s'],
      [/\b\d+ (seconds?|minutes?|hours?|days?) ago\b/g, () => '1 minute ago'],
    ];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      let text = node.nodeValue ?? '';
      for (const [re, to] of rules) text = text.replace(re, to);
      if (text !== node.nodeValue) node.nodeValue = text;
    }
  });
}

for (const [name, path] of SCREENS) {
  test(name, async ({ page }) => {
    const url = path.startsWith('/') ? path : `/p/${projectId}${path ? `/${path}` : ''}`;
    await page.goto(url);
    await page.waitForLoadState('networkidle');
    await expect(page.locator('.loading')).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await steady(page);
    await expect(page).toHaveScreenshot(`${name}.png`, { fullPage: true });
  });
}
