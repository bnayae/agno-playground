import type { Locator, Page } from 'playwright';

/** Long enough for the page to finish its layout, so that the next click lands on the right place. */
const SETTLE = 600;

/** The first model call below the first of these agents that has a span in the open trace. */
export async function openFirstCall(page: Page, agents: readonly string[]): Promise<void> {
  for (const agent of agents) {
    const span = page.getByText(agent, { exact: true }).first();
    if ((await span.count()) > 0) {
      await span.locator('xpath=following::*[normalize-space(text())="Ollama.invoke"][1]').click();
      // The first filter box belongs to the list of spans, the second to the details of one span.
      await page.getByPlaceholder('Filter...').nth(1).waitFor();
      await page.waitForTimeout(SETTLE);
      return;
    }
  }
  throw new Error(`the trace has no span of ${agents.join(', ')}`);
}

/** Opens the whole value of one row of the details, as the icon at the end of the row does. */
export async function openText(page: Page, name: string): Promise<Locator> {
  const row = page.locator('tr', { has: page.getByTitle(name, { exact: true }) });
  await row.hover();
  await row.locator('.valueColumn').getByLabel('Open in text visualizer').click();
  const text = page.getByRole('region', { name: 'Text content' });
  await text.waitFor();
  return text;
}
