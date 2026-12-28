import { filterDetails, openSpan } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';
import { openNewest, openTraceList } from '../../scripts/dashboard.ts';
import { openText } from '../../scripts/prompt.ts';

const NAME = 'Agent.run';

await record(
  (page) => openTraceList(page, NAME),
  async (page, at) => {
    await openNewest(page, NAME);
    await at('with one call to a model');
    await openSpan(page, 'Ollama.invoke', 0);
    await filterDetails(page, 'message.content');
    await at('It is asked for');
    await openText(page, 'llm.output_messages.0.message.content');
  },
);
