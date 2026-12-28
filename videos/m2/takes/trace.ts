import { filterDetails, openSpan } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';
import { openNewest, openTraceList } from '../../scripts/dashboard.ts';

const NAME = 'Classifier.run';

await record(
  (page) => openTraceList(page, NAME),
  async (page, at) => {
    await openNewest(page, NAME);
    await at('Open the model call');
    await openSpan(page, 'Ollama.invoke', 0);
    await filterDetails(page, 'llm.');
  },
);
