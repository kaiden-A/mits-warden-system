'use client';

import { useState } from 'react';
import Modal from '@/app/components/Modal';
import LoadingSpinner from '@/app/components/LoadingSpinner';
import { useToast } from '@/app/components/Toast';
import type { Warden, UpdateWardenPayload } from '../types';

export default function EditWardenModal({ warden, busy, onClose, onSave }: {
  warden: Warden | null;
  busy: boolean;
  onClose: () => void;
  onSave: (id: string, payload: UpdateWardenPayload) => void;
}) {
  const { showToast } = useToast();
  const email = warden?.email || '';
  const [name, setName] = useState(warden?.name || '');
  const [hostel, setHostel] = useState(warden?.hostel || 'Asrama Putera');
  const [password, setPassword] = useState('');

  const handleSave = () => {
    if (!name.trim()) {
      showToast('Sila isi nama warden.');
      return;
    }
    if (password && password.length < 8) {
      showToast('Kata laluan mesti sekurang-kurangnya 8 aksara.');
      return;
    }
    const payload: UpdateWardenPayload = {
      email,
      name: name.trim(),
      hostel,
    };
    if (password) payload.password = password;
    onSave(warden!.id, payload);
  };

  return (
    <Modal open={!!warden} onClose={onClose}>
      <div className="flex items-start justify-between gap-4 mb-4">
        <h3 className="font-heading font-semibold text-lg">Sunting Warden</h3>
        <button type="button" onClick={onClose}
          className="text-dim-text hover:text-ink-text text-xl leading-none p-0.5">&times;</button>
      </div>
      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">Nama</label>
        <input type="text" value={name} onChange={e => setName(e.target.value)}
          placeholder="Cth. Muhammad Ali Bin Ahmad"
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-white text-sm text-ink-text outline-none focus-visible:border-brass" />
      </div>
      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">Emel</label>
        <input type="email" value={email} disabled
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-paper text-sm text-dim-text outline-none disabled:cursor-not-allowed" />
        <p className="text-xs text-dim-text mt-1">Emel warden tidak boleh ditukar.</p>
      </div>
      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">Asrama</label>
        <select value={hostel} onChange={e => setHostel(e.target.value)}
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-white text-sm text-ink-text outline-none focus-visible:border-brass">
          <option value="Asrama Putera">Asrama Putera</option>
          <option value="Asrama Puteri">Asrama Puteri</option>
        </select>
      </div>
      <div className="mb-4">
        <label className="block text-[0.72rem] font-semibold uppercase tracking-wider text-dim-text mb-1">Kata Laluan Baru (Pilihan)</label>
        <input type="password" value={password} onChange={e => setPassword(e.target.value)}
          placeholder="Kosongkan jika tidak mahu menukar"
          className="w-full px-3 py-2.5 border border-paper-line rounded bg-white text-sm text-ink-text outline-none focus-visible:border-brass" />
      </div>
      <div className="flex justify-end gap-2 pt-4 border-t border-paper-line">
        <button type="button" onClick={onClose}
          className="px-3 py-1.5 text-sm font-semibold border border-paper-line rounded bg-transparent text-ink-text hover:bg-paper transition-colors">
          Batal
        </button>
        <button type="button" onClick={handleSave} disabled={busy}
          className="px-3 py-1.5 text-sm font-semibold rounded bg-brass text-white hover:bg-brass-deep disabled:opacity-60 transition-colors inline-flex items-center gap-2">
          {busy && <LoadingSpinner size={16} />}
          {busy ? 'Menyimpan…' : 'Simpan Perubahan'}
        </button>
      </div>
    </Modal>
  );
}
