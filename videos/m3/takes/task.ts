import { filterDetails, openSpan } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';
import { openNewest, openTraceList } from '../../scripts/dashboard.ts';
import { openText } from '../../scripts/prompt.ts';

const NAME = 'Evaluation_Workflow.run';

await record(
  async (page) => {
    await openTraceList(page, NAME);
    await openNewest(page, NAME);
  },
  async (page, at) => {
    await openSpan(page, 'delegate_task_to_member', 0);
    await filterDetails(page, 'value');
    await at('The input names');
    await openText(page, 'input.value');
    await at('The output is');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(500);
    await openText(page, 'output.value');
  },
);
