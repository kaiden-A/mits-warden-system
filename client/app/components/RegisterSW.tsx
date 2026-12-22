'use client';

import { useEffect, useState } from 'react';

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
};

const SW_CACHE_VERSION = 'log-tugas-v2';

const isStandalone = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(display-mode: standalone)').matches;

export default function RegisterSW() {
  const [deferred, setDeferred] = useState<BeforeInstallPromptEvent | null>(null);
  const [installed, setInstalled] = useState(isStandalone);
  const [dismissed, setDismissed] = useState(false);
  const isIOS =
    typeof navigator !== 'undefined' && /iPad|iPhone|iPod/.test(navigator.userAgent);

  useEffect(() => {
    if ('serviceWorker' in navigator) {
      // The old worker cached page navigations and _next chunks, which could
      // keep an outdated sidebar/role label on screen. Clear it once.
      if ('caches' in window) {
        const key = 'log-tugas-cache-version';
        if (localStorage.getItem(key) !== SW_CACHE_VERSION) {
          caches
            .keys()
            .then((keys) => Promise.all(keys.map((cacheKey) => caches.delete(cacheKey))))
            .finally(() => localStorage.setItem(key, SW_CACHE_VERSION));
        }
      }
      navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' })
        .catch(() => {});
    }

    const onPrompt = (e: Event) => {
      e.preventDefault();
      setDeferred(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => setInstalled(true);
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);

    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  const install = async () => {
    if (!deferred) return;
    await deferred.prompt();
    await deferred.userChoice;
    setDeferred(null);
  };

  if (installed || dismissed || (!deferred && !isIOS)) return null;

  return (
    <div className="fixed bottom-16 md:bottom-5 left-1/2 -translate-x-1/2 z-90 w-[calc(100%-2rem)] max-w-md">
      <div className="bg-ink text-paper rounded-xl shadow-lg p-4 flex items-start gap-3">
        <img src="/apps_logo.png" alt="" className="w-10 h-10 object-contain shrink-0 rounded-md border border-paper-line bg-paper" />
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-sm">Pasang Log Tugas</p>
          {isIOS ? (
            <p className="text-xs text-paper/70 mt-1">
              Tekan butang Kongsi <span className="font-mono">⌘ Share</span> kemudian pilih &quot;Add to Home Screen&quot;.
            </p>
          ) : (
            <p className="text-xs text-paper/70 mt-1">Install the app on your device</p>
          )}
          {!isIOS && (
            <button onClick={install}
              className="mt-2 bg-brass text-ink-text text-xs font-semibold px-3 py-1.5 rounded-md hover:bg-brass-deep hover:text-paper transition-colors">
              Install
            </button>
          )}
        </div>
        <button onClick={() => setDismissed(true)} aria-label="Tutup"
          className="text-paper/60 hover:text-paper shrink-0 transition-colors">
          ✕
        </button>
      </div>
    </div>
  );
}