import React, { useEffect, useRef, useState } from 'react';

// same API address the rest of Demo uses (a separate backend in production, /api in development)
const API = import.meta.env.VITE_API_URL
  ? (import.meta.env.VITE_API_URL.endsWith('/api') ? import.meta.env.VITE_API_URL : `${import.meta.env.VITE_API_URL.replace(/\/$/, '')}/api`)
  : '/api';

/** Paper Studio (questions, tests, 8-set papers) running inside Demo. Same origin, so it uses the Demo login. */
export function PaperStudioFrame({ onBack, mode = 'questions', offset = 96 }: { onBack?: () => void; mode?: 'questions' | 'tests'; offset?: number }) {
  const ref = useRef<HTMLIFrameElement>(null);
  const [h, setH] = useState(0);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const h = (e: MessageEvent) => {
      if (e.origin !== window.location.origin) return;
      if (e.data?.type === 'ps-dashboard') onBack?.();
      if (e.data?.type === 'ps-height' && e.source === ref.current?.contentWindow) setH(Math.max(300, Number(e.data.h) || 0));
    };
    window.addEventListener('message', h);
    return () => window.removeEventListener('message', h);
  }, [onBack]);
  return (
    <div className="relative">
      {!ready && (
        <div className="absolute inset-0 space-y-4 animate-pulse pointer-events-none" aria-hidden>
          <div className="h-12 w-96 max-w-full rounded-2xl bg-slate-200/70" />
          <div className="h-72 rounded-2xl bg-slate-200/60" />
        </div>
      )}
    <iframe
      ref={ref}
      scrolling="no"
      title="Paper Studio"
      src={`/paper-studio/index.html?api=${encodeURIComponent(API)}&mode=${mode}`}
      className="w-full block"
      onLoad={() => setReady(true)}
      style={{ height: h || `calc(100vh - ${offset}px)`, minHeight: h ? 300 : 600, border: 0, background: 'transparent', opacity: ready ? 1 : 0, transition: 'opacity .2s ease' }}
    />
    </div>
  );
}
