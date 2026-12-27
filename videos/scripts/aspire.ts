import type { Page } from 'playwright';

/** `scripts/video-takes.sh` forwards the dashboard to this port. */
const ASPIRE = 'http://localhost:18898';
/** Long enough for the page to finish its layout, so that the next click lands on the right place. */
const SETTLE = 600;

/** The Traces page, without the banner about the open endpoint: lesson 1 explains it in the text. */
export async function openTraces(page: Page): Promise<void> {
  await page.goto(`${ASPIRE}/traces`);
  await page.getByText('Market_Analyst.arun').first().waitFor();
  await page.getByLabel('Dismiss notification').click();
}

export async function openNewestRun(page: Page): Promise<void> {
  await page.getByText('Market_Analyst.arun').last().click();
  await page.getByText('Trace detail').waitFor();
}

/** Opens the details of the nth span with this name. A click on a span that is open closes it. */
export async function openSpan(page: Page, name: string, index: number): Promise<void> {
  await page.getByText(name, { exact: true }).nth(index).click();
  // The first filter box belongs to the list of spans, the second to the details of one span.
  await page.getByPlaceholder('Filter...').nth(1).waitFor();
  await page.waitForTimeout(SETTLE);
}

/** Selects the text of the detail filter. This takes about two seconds in a recording, and changes no rows. */
export async function selectDetailFilter(page: Page): Promise<void> {
  await page.getByPlaceholder('Filter...').nth(1).click();
  await page.keyboard.press('ControlOrMeta+A');
}

/** Replaces the selected filter: only rows whose name or value holds `text` stay. */
export async function typeDetailFilter(page: Page, text: string): Promise<void> {
  await page.getByPlaceholder('Filter...').nth(1).pressSequentially(text, { delay: 60 });
}

/** Shows only the rows of the open span whose name or value holds `text`. */
export async function filterDetails(page: Page, text: string): Promise<void> {
  await selectDetailFilter(page);
  await typeDetailFilter(page, text);
}
