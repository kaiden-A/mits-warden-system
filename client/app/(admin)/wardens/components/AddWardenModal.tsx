'use client';

import { useEffect, useState } from 'react';
import Modal from '@/app/components/Modal';
import LoadingSpinner from '@/app/components/LoadingSpinner';
import { apiGet } from '@/app/lib/api';
import type { AddWardenPayload, DelegatedUser } from '../types';

const ROLE_LABELS: Record<string, string> = {
  warden: 'Warden',
  ketua_warden: 'Ketua Warden',
  admin_sekolah: 'Admin Sekolah',
  guru_biasa: 'Guru',
  guru_disiplin: 'Guru Disiplin',
};

function roleLabel(role: string) {
  return ROLE_LABELS[role] ?? role;
}

export default function AddWardenModal({
  open,
  busy,
  onClose,
  onAdd,
}: {
  open: boolean;
  busy: boolean;
  onClose: () => void;
  onAdd: (payload: AddWardenPayload) => void;
}) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<DelegatedUser[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [selected, setSelected] = useState<DelegatedUser | null>(null);
  const [hostel, setHostel] = useState('Asrama Putera');

  useEffect(() => {
    if (!open) return;
    const clean = query.trim();
    if (clean.length < 2) {
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      setSearching(true);
      setSearchError('');
      apiGet(
        '/api/iam/users',
        { q: clean, limit: '25' },
        { redirectOn401: false },
      )
        .then((data: { users?: DelegatedUser[] }) => {
          if (!cancelled) setResults(data.users ?? []);
        })
        .catch((err) => {
          if (!cancelled) {
            setResults([]);
            setSearchError(
              err instanceof Error
                ? err.message
                : 'Gagal mencari kakitangan MITS.',
            );
          }
        })
        .finally(() => {
          if (!cancelled) setSearching(false);
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, open]);

  const handleAdd = () => {
    if (!selected) return;
    onAdd({
      user_id: selected.id,
      name: selected.displayName,
      email: selected.email,
      state: selected.state,
      hostel,
    });
  };

  return (
    <Modal open={open} onClose={onClose}>
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <h3 className="font-heading font-semibold text-lg">Tambah Warden</h3>
          <p className="text-xs text-dim-text mt-1">
            Pilih kakitangan yang sudah mempunyai akaun MITS.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="text-dim-text hover:text-ink-text text-xl leading-none p-0.5"
        >
          &times;
        </button>
      </div>

      {selected ? (
        <div>
          <div className="rounded-md border border-paper-line bg-paper px-4 py-3 mb-4">
            <p className="text-sm font-semibold text-ink-text">{selected.displayName}</p>
            <p className="text-xs font-mono text-dim-text mt-0.5">{selected.email}</p>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {selected.roles.map((role) => (
                <span
                  key={role}
                  className="text-[0.6rem] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded border border-paper-line bg-paper-raised text-dim-text"
                >
                  {roleLabel(role)}
                </span>
              ))}
            </div>
          </div>

          <div className="mb-4">
            <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">
              Asrama
            </label>
            <select
              value={hostel}
              onChange={(e) => setHostel(e.target.value)}
              className="w-full px-3 py-2.5 border border-paper-line rounded bg-white text-sm text-ink-text outline-none focus-visible:border-brass"
            >
              <option value="Asrama Putera">Asrama Putera</option>
              <option value="Asrama Puteri">Asrama Puteri</option>
            </select>
          </div>

          <div className="flex justify-end gap-2 pt-4 border-t border-paper-line">
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="px-3 py-1.5 text-sm font-semibold border border-paper-line rounded bg-transparent text-ink-text hover:bg-paper transition-colors"
            >
              Kembali
            </button>
            <button
              type="button"
              onClick={handleAdd}
              disabled={busy}
              className="px-3 py-1.5 text-sm font-semibold rounded bg-brass text-white hover:bg-brass-deep disabled:opacity-60 transition-colors inline-flex items-center gap-2"
            >
              {busy && <LoadingSpinner size={16} />}
              {busy ? 'Menambah…' : 'Tambah Warden'}
            </button>
          </div>
        </div>
      ) : (
        <div>
          <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">
            Cari kakitangan MITS
          </label>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Nama atau e-mel"
            autoFocus
            className="w-full px-3 py-2.5 border border-paper-line rounded bg-white text-sm text-ink-text outline-none focus-visible:border-brass"
          />

          <div className="mt-3 max-h-72 overflow-y-auto rounded-md border border-paper-line">
            {query.trim().length < 2 ? (
              <p className="px-4 py-4 text-xs text-dim-text">
                Taip sekurang-kurangnya 2 aksara.
              </p>
            ) : searching ? (
              <div className="flex items-center justify-center gap-2 py-8 text-sm text-dim-text">
                <LoadingSpinner size={16} />
                Mencari…
              </div>
            ) : searchError ? (
              <p className="px-4 py-4 text-xs text-red">{searchError}</p>
            ) : results.length === 0 ? (
              <p className="px-4 py-4 text-xs text-dim-text">
                Tiada kakitangan ditemui. Pastikan akaun MITS sudah wujud.
              </p>
            ) : (
              <ul className="divide-y divide-paper-line">
                {results.map((user) => {
                  const alreadyWarden = user.roles.includes('warden');
                  const active = user.state.toUpperCase().includes('ACTIVE');
                  const disabled = alreadyWarden || !active;
                  return (
                    <li key={user.id}>
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => setSelected(user)}
                        className="w-full text-left px-4 py-3 hover:bg-paper disabled:opacity-55 disabled:hover:bg-transparent transition-colors"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <span className="min-w-0">
                            <span className="block text-sm font-semibold text-ink-text truncate">
                              {user.displayName}
                            </span>
                            <span className="block text-xs font-mono text-dim-text truncate">
                              {user.email}
                            </span>
                          </span>
                          <span className="flex flex-wrap justify-end gap-1 shrink-0">
                            {alreadyWarden && (
                              <span className="text-[0.58rem] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded border border-green bg-green-wash text-green">
                                Sudah warden
                              </span>
                            )}
                            {!active && (
                              <span className="text-[0.58rem] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded border border-red bg-red-wash text-red">
                                Tidak aktif
                              </span>
                            )}
                            {!alreadyWarden && active &&
                              user.roles
                                .filter((role) => role in ROLE_LABELS)
                                .slice(0, 2)
                                .map((role) => (
                                  <span
                                    key={role}
                                    className="text-[0.58rem] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded border border-paper-line bg-paper-raised text-dim-text"
                                  >
                                    {roleLabel(role)}
                                  </span>
                                ))}
                          </span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="flex justify-end pt-4 mt-4 border-t border-paper-line">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 text-sm font-semibold border border-paper-line rounded bg-transparent text-ink-text hover:bg-paper transition-colors"
            >
              Batal
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}
