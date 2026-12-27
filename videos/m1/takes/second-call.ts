import { filterDetails, openNewestRun, openSpan, openTraces } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';

await record(
  async (page) => {
    await openTraces(page);
    await openNewestRun(page);
  },
  async (page) => {
    await openSpan(page, 'Ollama.ainvoke', 1);
    await filterDetails(page, 'message');
  },
);
