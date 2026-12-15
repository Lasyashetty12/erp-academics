import { useCallback, useRef } from 'react';

/**
 * Guards async loaders against out-of-order responses. Call the returned start() when a load begins;
 * the isCurrent() it gives back turns false as soon as a newer load starts (for example when the
 * branch changes from the placeholder to the real one), so a slow, stale answer cannot overwrite fresh data.
 */
export function useLatestRequest(): () => () => boolean {
  const seq = useRef(0);
  return useCallback(() => {
    const id = ++seq.current;
    return () => id === seq.current;
  }, []);
}
