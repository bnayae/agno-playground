import { record } from '../../scripts/browser.ts';
import { keptRunId } from '../../scripts/dashboard.ts';
import { openForm, rate } from '../../scripts/forms.ts';

const SPOKEN = { rating: 'Choose a rating', note: 'and write a note', save: 'Save the feedback' };

await record(
  // The evaluation of lesson 3, approved with `make review`.
  (page) => openForm(page, `/feedback/${keptRunId('m3')}`),
  (page, at) => rate(page, 'news', '3', 'Add the date to each news story.', (step) => at(SPOKEN[step])),
);
