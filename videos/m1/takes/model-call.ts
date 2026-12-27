import { filterDetails, openNewestRun, openSpan, openTraces, selectDetailFilter, typeDetailFilter } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';

await record(
  async (page) => {
    await openTraces(page);
    await openNewestRun(page);
  },
  async (page, at) => {
    await openSpan(page, 'Ollama.ainvoke', 0);
    await filterDetails(page, 'llm.');
    // The run of the take "ask". Another question here means that "ask" must be recorded again first.
    await page.getByText('over the last year?').first().waitFor({ timeout: 3000 });
    // In two steps, so that the list is ready when the voice names it.
    await at('The second is');
    await selectDetailFilter(page);
    await at('unchanged');
    await typeDetailFilter(page, 'tool');
  },
);
