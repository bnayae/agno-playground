import { record } from '../../scripts/browser.ts';
import { keptRunId } from '../../scripts/dashboard.ts';
import { openForm, rate } from '../../scripts/forms.ts';

const SPOKEN = { rating: 'choose a low rating', note: 'Then write a note', save: 'Save the feedback' };

await record(
  // The evaluation of lesson 3, approved with `make review`.
  (page) => openForm(page, `/feedback/${keptRunId('m3')}`),
  (page, at) => rate(page, 'market', '2', 'Say which period the trend covers.', (step) => at(SPOKEN[step])),
);
