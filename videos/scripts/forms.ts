import type { Page } from 'playwright';
import { APP } from './dashboard.ts';

/** The pages of the demo are plain HTML with small text, so the browser zooms in, as a person would. */
export async function openForm(page: Page, path: string): Promise<void> {
  await page.goto(`${APP}${path}`);
  await page.addStyleTag({ content: 'body { zoom: 1.5; }' });
}

/** Rates one dimension of the open feedback form and saves it. `pause` waits for the voice between the steps. */
export async function rate(page: Page, dimension: string, rating: string, note: string, pause: (step: 'rating' | 'note' | 'save') => Promise<void>): Promise<void> {
  await pause('rating');
  await page.locator(`select[name="rating_${dimension}"]`).selectOption(rating);
  await pause('note');
  const field = page.locator(`textarea[name="note_${dimension}"]`);
  await field.click();
  await field.pressSequentially(note, { delay: 45 });
  await pause('save');
  await page.getByRole('button', { name: 'Save feedback' }).click();
  await page.addStyleTag({ content: 'body { zoom: 1.5; }' });
  await page.getByText('Thanks').waitFor();
}
