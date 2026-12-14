// Browser back and the on-screen back arrow should do the same thing: close what is open, then step back one screen.
// Screens keep their own navigation state, so instead of tracking every step we press the same control the user would.

const visible = (el: Element): boolean => {
  const r = (el as HTMLElement).getBoundingClientRect();
  const s = getComputedStyle(el as HTMLElement);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
};

const label = (el: Element) => (el.textContent || '').replace(/\s+/g, ' ').trim();

const closeTopOverlay = (): boolean => {
  const overlays = [...document.querySelectorAll<HTMLElement>('div.fixed.inset-0, [role="dialog"]')]
    .filter((el) => !el.closest('[data-no-back]') && !el.matches('[data-no-back]') && visible(el) && el.querySelector('button, input, select, textarea, a'))
    .filter((el) => !el.classList.contains('md:hidden'));
  const top = overlays.sort((a, b) => (+getComputedStyle(b).zIndex || 0) - (+getComputedStyle(a).zIndex || 0))[0];
  if (!top) return false;
  const buttons = [...top.querySelectorAll<HTMLButtonElement>('button')].filter(visible);
  const closer =
    buttons.find((b) => /close|dismiss|cancel/i.test(`${b.getAttribute('aria-label') || ''} ${b.title || ''}`)) ||
    buttons.find((b) => /^(close|cancel|done|back|×|x)$/i.test(label(b))) ||
    buttons.find((b) => label(b) === '' && b.querySelector('svg') && b.type !== 'submit');
  (closer || top).click();
  return true;
};

const stepBackOnScreen = (): boolean => {
  const root = document.querySelector('main') || document.body;
  const buttons = [...root.querySelectorAll<HTMLElement>('button, a[role="button"]')].filter(visible);
  const back =
    buttons.find((b) => b.hasAttribute('data-back')) ||
    buttons.find((b) => /^back$/i.test(`${b.title || ''}`.trim()) || /^back$/i.test(b.getAttribute('aria-label') || '')) ||
    buttons.find((b) => /^(←|‹|<)?\s*back\b/i.test(label(b)));
  if (!back) return false;
  back.click();
  return true;
};

export const goBackInApp = (): boolean => closeTopOverlay() || stepBackOnScreen();
