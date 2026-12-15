/**
 * Browser-wide signal that policy events changed (e.g. one was reviewed), so every view
 * showing counts refreshes at once instead of waiting for its next poll.
 */
export const EVENTS_CHANGED = "unishield:events-changed";

export function notifyEventsChanged(): void {
  window.dispatchEvent(new Event(EVENTS_CHANGED));
}

export function onEventsChanged(listener: () => void): () => void {
  window.addEventListener(EVENTS_CHANGED, listener);
  return () => window.removeEventListener(EVENTS_CHANGED, listener);
}
