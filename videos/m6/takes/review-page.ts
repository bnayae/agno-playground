import { record } from '../../scripts/browser.ts';
import { keptRunId } from '../../scripts/dashboard.ts';
import { openForm } from '../../scripts/forms.ts';

await record(
  (page) => openForm(page, `/review/${keptRunId('m6')}`),
  async (page, at) => {
    await at('Click approve');
    await page.getByRole('button', { name: 'Approve' }).click();
    await page.addStyleTag({ content: 'body { zoom: 1.5; }' });
    await page.getByText('Saved.').waitFor();
  },
);
