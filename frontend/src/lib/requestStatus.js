/**
 * Pure emergency request status classifier.
 *
 * SAFETY RULE:
 * - ALWAYS evaluate pending / awaiting / unconfirmed / negated states BEFORE acceptance.
 * - ALWAYS evaluate rejected / declined / unable states BEFORE acceptance.
 * - NEVER infer acceptance merely because a string contains "confirm"
 *   (e.g. "Pending Hospital Confirmation" MUST classify as `pending`, NOT `accepted`).
 * - Unknown strings MUST return a safe, non-confirmed state (`unknown`).
 */
export function classifyRequestStatus(status) {
  const raw = String(status ?? '').trim().toLowerCase();

  if (!raw || raw === 'submitted' || raw === 'request submitted') {
    return 'submitted';
  }

  // 1. Pending / awaiting / unconfirmed / negated acceptance ALWAYS wins
  if (
    raw.includes('pending') ||
    raw.includes('awaiting') ||
    raw.includes('unconfirmed') ||
    raw.includes('not yet') ||
    raw.includes('not accepted') ||
    raw.includes('not confirmed')
  ) {
    return 'pending';
  }

  // 2. Rejected / declined / unable to accept
  if (
    raw.includes('reject') ||
    raw.includes('declin') ||
    raw.includes('unable') ||
    raw.includes('cancel') ||
    raw.includes('denied')
  ) {
    return 'rejected';
  }

  // 3. Explicit acceptance ONLY (never bare substring "confirm")
  if (
    raw === 'accepted' ||
    raw === 'confirmed' ||
    /\baccepted\b/.test(raw) ||
    raw.includes('confirmed by hospital') ||
    raw.includes('hospital confirmed')
  ) {
    return 'accepted';
  }

  // 4. Safe fallback for any unknown/unexpected status
  return 'unknown';
}
