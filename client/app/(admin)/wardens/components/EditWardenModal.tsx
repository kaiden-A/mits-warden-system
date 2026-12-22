'use client';

import { useState } from 'react';
import Modal from '@/app/components/Modal';
import LoadingSpinner from '@/app/components/LoadingSpinner';
import { useToast } from '@/app/components/Toast';
import type { Warden, UpdateWardenPayload } from '../types';

export default function EditWardenModal({
  warden,
  busy,
  onClose,
  onSave,
}: {
  warden: Warden | null;
  busy: boolean;
  onClose: () => void;
  onSave: (id: string, payload: UpdateWardenPayload) => void;
}) {
  const { showToast } = useToast();
  const [hostel, setHostel] = useState(warden?.hostel || 'Asrama Putera');

  const handleSave = () => {
    if (!warden) return;
    if (!hostel) {
      showToast('Sila pilih asrama warden.');
      return;
    }
    onSave(warden.id, { hostel });
  };

  return (
    <Modal open={!!warden} onClose={onClose}>
      <div className="flex items-start justify-between gap-4 mb-4">
        <h3 className="font-heading font-semibold text-lg">Sunting Warden</h3>
        <button
          type="button"
          onClick={onClose}
          className="text-dim-text hover:text-ink-text text-xl leading-none p-0.5"
        >
          &times;
        </button>
      </div>

      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">
          Nama
        </label>
        <input
          type="text"
          value={warden?.name || ''}
          disabled
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-paper text-sm text-dim-text outline-none disabled:cursor-not-allowed"
        />
        <p className="text-xs text-dim-text mt-1">
          Nama dan e-mel dikendalikan oleh MITS Account.
        </p>
      </div>

      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">
          Emel
        </label>
        <input
          type="email"
          value={warden?.email || ''}
          disabled
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-paper text-sm text-dim-text outline-none disabled:cursor-not-allowed"
        />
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
          onClick={onClose}
          className="px-3 py-1.5 text-sm font-semibold border border-paper-line rounded bg-transparent text-ink-text hover:bg-paper transition-colors"
        >
          Batal
        </button>
        <button
          type="button"
          onClick={handleSave}
          disabled={busy}
          className="px-3 py-1.5 text-sm font-semibold rounded bg-brass text-white hover:bg-brass-deep disabled:opacity-60 transition-colors inline-flex items-center gap-2"
        >
          {busy && <LoadingSpinner size={16} />}
          {busy ? 'Menyimpan…' : 'Simpan Perubahan'}
        </button>
      </div>
    </Modal>
  );
}
