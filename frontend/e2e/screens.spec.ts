/* Every screen of MIP on the demo project, as a screenshot to compare against (see playwright.config.ts).

   The demo is built afresh for every run, so what changes from run to run (dates, commit hashes, durations) is replaced
   by fixed text before the picture is taken. Everything else on the screen is compared pixel for pixel. */
import { expect, test, type Page } from '@playwright/test';

const SCREENS: [name: string, path: string][] = [
  ['01-projects', '/'],
  ['02-new-project', '/projects/new'],
  ['03-activity', '/activity'],
  ['04-decisions', ''],
  ['05-overview', 'overview'],
  ['06-compare', 'compare'],
  ['07-architecture', 'architecture'],
  ['08-mapping', 'mapping'],
  ['09-features', 'features'],
  ['10-reference-coverage', 'coverage'],
  ['11-assessment', 'assessment'],
  ['12-readiness', 'readiness'],
  ['13-gaps', 'gaps'],
  ['14-migration-backlog', 'backlog'],
  ['15-verification', 'verification'],
  ['16-timeline', 'timeline'],
  ['17-analysis-history', 'history'],
  ['18-applications-and-repositories', 'setup'],
  ['19-exit-plan', 'exit-plan'],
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
