import { record } from '../../scripts/browser.ts';
import { openNewest, openTraceList } from '../../scripts/dashboard.ts';

const NAME = 'Evaluation_Workflow.run';

await record(
  (page) => openTraceList(page, NAME),
  async (page) => {
    await openNewest(page, NAME);
  },
);
