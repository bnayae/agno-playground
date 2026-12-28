import { filterDetails } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';
import { openNewest, openTraceList } from '../../scripts/dashboard.ts';
import { openFirstCall, openText } from '../../scripts/prompt.ts';

const NAME = 'Evaluation_Workflow.run';

await record(
  (page) => openTraceList(page, NAME),
  async (page, at) => {
    await openNewest(page, NAME);
    await at('the first model call');
    await openFirstCall(page, ['News_Analyst.run', 'Market_Analyst.run', 'Sentiment_Analyst.run']);
    await filterDetails(page, 'input_messages');
    await at('Open the whole text');
    const text = await openText(page, 'llm.input_messages.1.message.content');
    // The narration promises this text. Without it, the evaluation must be recorded again first.
    await text.getByText('<references>').first().scrollIntoViewIfNeeded({ timeout: 3000 });
  },
);
