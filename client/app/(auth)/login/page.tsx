import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Log Masuk — Log Tugas',
};

const ERROR_MESSAGES: Record<string, string> = {
  access_denied: 'Log masuk dibatalkan.',
  invalid_state: 'Log masuk gagal. Cuba lagi.',
  token_exchange_failed: 'Log masuk tidak dapat dilengkapkan. Cuba lagi.',
  invalid_token: 'Pengesahan log masuk gagal. Cuba lagi.',
  forbidden: 'Akaun anda tiada akses ke Log Tugas. Hubungi pentadbir.',
  forbidden_org: 'Akaun ini bukan akaun MITS.',
  idp_unavailable: 'Log masuk tidak tersedia buat sementara. Cuba lagi.',
  inactive: 'Akaun ini tidak aktif.',
};

function safeNext(value: string | undefined): string {
  if (!value || !value.startsWith('/') || value.startsWith('//')) return '';
  if (value.startsWith('/login')) return '';
  return value;
}

const POINTS = [
  'Laporan tugasan harian',
  'Jadual giliran asrama',
  'Semakan pentadbir',
];

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; error?: string; reauth?: string }>;
}) {
  const params = await searchParams;
  const next = safeNext(typeof params.next === 'string' ? params.next : undefined);
  const errorCode = typeof params.error === 'string' ? params.error : null;
  const error = errorCode
    ? (ERROR_MESSAGES[errorCode] ?? 'Log masuk gagal. Sila cuba lagi.')
    : null;
  const reauth = params.reauth === '1';
  const query = new URLSearchParams();
  if (next) query.set('next', next);
  if (reauth) query.set('prompt', 'login');
  const queryString = query.toString();
  const loginHref = `/api/auth/login${queryString ? `?${queryString}` : ''}`;

  return (
    <div className="min-h-dvh grid lg:grid-cols-[1.05fr_0.95fr]">
      {/* Marketing panel */}
      <section className="hidden lg:flex flex-col justify-between bg-ink text-paper p-10 xl:p-16 relative overflow-hidden">
        <div className="mitsai-pattern absolute inset-0 opacity-[0.07] pointer-events-none" aria-hidden="true" />
        <div className="relative">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-full border-2 border-brass flex items-center justify-center font-heading font-black text-brass">
              LT
            </div>
            <div>
              <p className="font-heading text-lg font-bold leading-tight">Log Tugas</p>
              <p className="text-[0.62rem] uppercase tracking-[0.18em] text-[#A3BCAE] font-mono">
                Sistem Warden MITSAI
              </p>
            </div>
          </div>

          <div className="mt-24 max-w-lg">
            <p className="text-[0.7rem] uppercase tracking-[0.22em] text-brass font-mono font-semibold">
              Laporan &amp; Semakan
            </p>
            <h1 className="mt-4 font-heading text-4xl xl:text-5xl font-bold leading-[1.06] tracking-tight">
              Laporan tugasan yang tersusun, semakan yang jelas.
            </h1>
            <p className="mt-6 text-sm leading-7 text-paper/70 max-w-md">
              Satu tempat untuk warden merekod tugasan harian dan pentadbir
              menyemak laporan, jadual dan statistik asrama.
            </p>
            <ul className="mt-8 space-y-3">
              {POINTS.map((point) => (
                <li key={point} className="flex items-center gap-3 text-sm text-paper/80">
                  <span className="w-5 h-5 rounded-full bg-brass/15 text-brass flex items-center justify-center text-[0.7rem] font-bold">
                    ✓
                  </span>
                  {point}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="relative grid grid-cols-3 gap-4 border-t border-ink-line pt-6 text-[0.7rem] text-paper/55">
          <span>
            <strong className="block font-heading text-xl text-brass mb-1">2</strong>
            Asrama
          </span>
          <span>
            <strong className="block font-heading text-xl text-brass mb-1">Harian</strong>
            Laporan
          </span>
          <span>
            <strong className="block font-heading text-xl text-brass mb-1">MITS</strong>
            Akaun
          </span>
        </div>
      </section>

      {/* Sign-in panel */}
      <main className="flex min-h-dvh items-center justify-center bg-paper p-6 sm:p-10">
        <div className="w-full max-w-md">
          <div className="mb-10 flex items-center gap-3 lg:hidden">
            <div className="w-10 h-10 rounded-full border-2 border-brass-deep bg-ink flex items-center justify-center font-heading font-black text-brass">
              LT
            </div>
            <div>
              <p className="font-heading text-base font-bold text-ink-text">Log Tugas</p>
              <p className="text-[0.6rem] uppercase tracking-[0.16em] text-dim-text font-mono">
                Sistem Warden MITSAI
              </p>
            </div>
          </div>

          <p className="text-[0.68rem] uppercase tracking-[0.2em] text-brass-deep font-mono font-semibold">
            Akaun Warden
          </p>
          <h2 className="mt-3 font-heading text-3xl font-bold tracking-tight text-ink-text">
            Log Masuk ke Log Tugas
          </h2>
          <p className="mt-3 text-sm leading-7 text-dim-text">
            Gunakan akaun MITS anda untuk merekod laporan atau menyemak tugasan
            warden.
          </p>

          {error ? (
            <p
              role="alert"
              className="mt-5 rounded-md border border-red bg-red-wash px-3 py-2.5 text-xs font-semibold text-red"
            >
              {error}
            </p>
          ) : null}

          <a
            href={loginHref}
            className="mt-8 inline-flex w-full items-center justify-center gap-2 rounded-md bg-ink px-4 py-3 text-sm font-semibold tracking-wide text-paper transition-colors hover:bg-ink-soft"
          >
            <span className="material-symbols-outlined text-lg leading-none" aria-hidden="true">
              login
            </span>
            Teruskan dengan MITS Account
          </a>

          <div className="mt-6 rounded-md border border-paper-line bg-paper-raised px-4 py-3">
            <p className="text-xs leading-6 text-dim-text">
              Kata laluan dan bantuan akaun dikendalikan oleh{' '}
              <strong className="font-semibold text-ink-text">MITS Account</strong>.
              Jika akaun anda belum aktif, hubungi pentadbir sekolah.
            </p>
          </div>

          <p className="mt-8 text-center text-[0.6rem] text-dim-text font-mono">
            Powered by Motion-U · Developed &amp; maintained by Kaiden-A
          </p>
        </div>
      </main>
    </div>
  );
}
