import { record } from '../../scripts/browser.ts';
import { openDashboard } from '../../scripts/dashboard.ts';

await record(openDashboard, async (page, at) => {
  await at('The Traces page');
  await page.getByRole('link', { name: 'Traces' }).click();
});
