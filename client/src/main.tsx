import { StrictMode, Suspense, lazy } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/inter/latin-400.css';
import '@fontsource/inter/latin-500.css';
import '@fontsource/inter/latin-600.css';
import '@fontsource/inter/latin-700.css';
import '@fontsource/poppins/latin-500.css';
import '@fontsource/poppins/latin-600.css';
import '@fontsource/poppins/latin-700.css';
import './index.css';
import App from './App';
import { AuthProvider } from './context/AuthContext';
import { BrandProvider } from './context/BrandContext';
import { CallProvider } from './context/CallContext';
import { initUiEffects } from './utils/uiEffects';
import { initSelectMenu } from './utils/selectMenu';
import { initScrollReveal } from './utils/scrollReveal';

// Registers our custom service worker (client/src/sw.ts) and keeps it updated.
// Registration itself is silent/automatic — this only makes the background
// service available; the actual Notification permission prompt only ever
// happens when the user clicks "Enable Notifications" in Settings.
if ('serviceWorker' in navigator) {
  import('virtual:pwa-register')
    .then(({ registerSW }) => {
      registerSW({ immediate: true });

      // Safety net for a recurring deploy-visibility problem: registerType
      // 'autoUpdate' installs and activates a new service worker in the
      // background (sw.ts already calls skipWaiting()+clientsClaim()), but
      // an already-open tab keeps running the OLD JS it already loaded into
      // memory until something reloads it — so right after a real deploy,
      // the page can still look completely unchanged even though the new
      // worker is already in control. Force exactly one reload the moment
      // that handover happens, so a visible deploy is never silently masked
      // by a stale tab.
      let reloadedForNewWorker = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (reloadedForNewWorker) return;
        reloadedForNewWorker = true;
        window.location.reload();
      });
    })
    .catch(() => {
      // Not fatal — the app works fine as a plain website without the service worker.
    });
}

// boxes below the fold rise into view as you scroll to them; nothing on screen is delayed
initScrollReveal();
initUiEffects();
initSelectMenu();

// The question paper module's print page has a real address because the module opens it in a new tab and its PDF
// worker loads it by URL. It needs no dashboard around it, so it is shown on its own.
const PrintPage = lazy(() => import('./pages/QuestionPaperGenerator').then((m) => ({ default: m.QuestionPaperPrintPage })));

createRoot(document.getElementById('root')!).render(
  window.location.pathname.startsWith('/question-papers/print/') ? (
    <StrictMode>
      <Suspense fallback={null}><PrintPage /></Suspense>
    </StrictMode>
  ) : (
    <StrictMode>
      <BrandProvider><AuthProvider>
        <CallProvider>
          <App />
        </CallProvider>
      </AuthProvider></BrandProvider>
    </StrictMode>
  ),
);
