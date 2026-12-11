import { expect, test, type Page } from '@playwright/test';
import { loginUi, navigate, openReview, registerByApi, sample, uploadUi } from './fixtures/helpers';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

// Keep the existing lockfile unchanged until M4/M5 review the new dependency.
// Install pinned axe separately per docs/testing/qa-02-ghi-batch.md.
const require = createRequire(import.meta.url);
const enabled = process.env.QA02_AXE === '1';
async function scan(page: Page, name: string) {
  const { default: AxeBuilder } = await import(pathToFileURL(require.resolve('@axe-core/playwright')).href);
  const results = await new AxeBuilder({ page }).analyze();
  await test.info().attach(name+'-axe.json', {body: JSON.stringify(results, null, 2), contentType:'application/json'});
  expect(results.violations.filter((v: {impact: string}) => ['serious','critical'].includes(v.impact)), name).toEqual([]);
}

test.describe('QA-02 accessibility baseline (light)', () => {
  test.skip(!enabled, 'Explicit opt-in: QA02_AXE=1 and dedicated QA stack required');
  for (const route of ['/login','/register']) {
    test(`axe ${route}`, async ({page}) => {
      await page.goto(route);
      await expect(page.getByLabel('Email address')).toBeVisible();
      await scan(page,route.slice(1));
    });
  }
  for (const route of ['/dashboard','/documents','/upload','/export','/admin/users']) {
    test(`axe authenticated ${route}`, async ({page}) => {
      const account = await registerByApi('axe');
      await loginUi(page,account);
      await navigate(page,route);
      await expect(page.locator('main').first()).toBeVisible();
      await expect(page.getByText('Checking workspace connection...')).toHaveCount(0);
      await scan(page,route.slice(1).replace('/','-'));
    });
  }
  test('axe document review', async ({page}) => {
    const account = await registerByApi('axe-review');
    await loginUi(page,account);
    const id = await uploadUi(page,sample('invoice_with_items_01.pdf'));
    await openReview(page,id);
    await scan(page,'review');
  });
});
