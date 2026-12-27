import { openNewestRun, openTraces } from '../../scripts/aspire.ts';
import { record } from '../../scripts/browser.ts';

await record(openTraces, async (page, at) => {
  await at('choose the newest');
  await openNewestRun(page);
});
