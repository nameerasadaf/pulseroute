import assert from 'node:assert/strict';
import { classifyRequestStatus } from '../src/lib/requestStatus.js';

const cases = [
  // Pending / awaiting / unconfirmed MUST NEVER classify as accepted
  ['Pending Hospital Confirmation', 'pending'],
  ['Hospital confirmation pending', 'pending'],
  ['Awaiting confirmation', 'pending'],
  ['Awaiting hospital acceptance', 'pending'],
  ['Unconfirmed', 'pending'],
  ['Not confirmed', 'pending'],
  ['Not accepted yet', 'pending'],
  ['Request sent — not yet confirmed', 'pending'],

  // Rejected / declined / unable
  ['Rejected', 'rejected'],
  ['Rejected by hospital', 'rejected'],
  ['Declined', 'rejected'],
  ['Unable to accept', 'rejected'],
  ['Cancelled', 'rejected'],

  // Actual acceptance ONLY
  ['Accepted', 'accepted'],
  ['Accepted by hospital', 'accepted'],
  ['Confirmed', 'accepted'],
  ['Confirmed by hospital', 'accepted'],
  ['Hospital confirmed', 'accepted'],

  // Submitted / empty / unknown MUST stay safe and non-confirmed
  ['Submitted', 'submitted'],
  ['Request submitted', 'submitted'],
  ['', 'submitted'],
  [null, 'submitted'],
  [undefined, 'submitted'],
  ['Confirmation step queued', 'unknown'],
  ['Some future status code', 'unknown'],
];

for (const [input, expected] of cases) {
  const actual = classifyRequestStatus(input);
  assert.equal(
    actual,
    expected,
    `Expected classifyRequestStatus(${JSON.stringify(input)}) === "${expected}", got "${actual}"`
  );
}

console.log(`PASS: ${cases.length}/${cases.length} requestStatus regression cases passed.`);
