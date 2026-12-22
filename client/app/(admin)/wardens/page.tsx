'use client';

import { useEffect, useState } from 'react';
import { apiGet, apiPatch, apiPost } from '@/app/lib/api';
import { useToast } from '@/app/components/Toast';
import LoadingSpinner from '@/app/components/LoadingSpinner';
import PageHeader from '@/app/components/PageHeader';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/app/hooks/useAuth';
import WardenTable from './components/WardenTable';
import WardenCards from './components/WardenCards';
import AddWardenModal from './components/AddWardenModal';
import EditWardenModal from './components/EditWardenModal';
import RevokeConfirmModal from './components/RevokeConfirmModal';
import type { Warden, AddWardenPayload, UpdateWardenPayload } from './types';

export default function AdminWardensPage() {
  const { showToast } = useToast();
  const router = useRouter();
  const { user, canAssign } = useAuth();
  const [wardens, setWardens] = useState<Warden[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [editWarden, setEditWarden] = useState<Warden | null>(null);
  const [revokeWarden, setRevokeWarden] = useState<Warden | null>(null);
  const [adding, setAdding] = useState(false);
  const [updating, setUpdating] = useState(false);

  const fetchWardens = () => {
    apiGet('/api/wardens')
      .then((data: { wardens: Warden[] }) => setWardens(data.wardens))
      .catch((err) =>
        showToast(err instanceof Error ? err.message : 'Gagal memuatkan senarai warden.'),
      )
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchWardens();
  }, []);

  const handleAdd = async (payload: AddWardenPayload) => {
    setAdding(true);
    try {
      await apiPost('/api/wardens', payload);
      showToast(`${payload.name} berjaya dilantik sebagai warden.`);
      setShowAddModal(false);
      fetchWardens();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Gagal menambah warden.');
    } finally {
      setAdding(false);
    }
  };

  const handleUpdate = async (id: string, payload: UpdateWardenPayload) => {
    setUpdating(true);
    try {
      await apiPatch(`/api/wardens/${id}`, payload);
      showToast('Asrama warden telah dikemas kini.');
      setEditWarden(null);
      fetchWardens();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Gagal mengemas kini maklumat warden.');
    } finally {
      setUpdating(false);
    }
  };

  const handleRevoke = async (id: string) => {
    try {
      await apiPatch(`/api/wardens/${id}/status`, { status: 'revoked' });
      showToast('Jawatan warden telah ditarik daripada MITS IAM.');
      setRevokeWarden(null);
      fetchWardens();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Gagal menarik jawatan warden.');
    }
  };

  const handleReinstate = async (id: string) => {
    try {
      await apiPatch(`/api/wardens/${id}/status`, { status: 'active' });
      showToast('Warden diaktifkan semula.');
      fetchWardens();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Gagal mengaktifkan warden.');
    }
  };

  if (loading) {
    return (
      <div className="text-center py-12 text-dim-text flex items-center justify-center gap-2">
        <LoadingSpinner size={18} />
        Memuatkan…
      </div>
    );
  }

  const canManage = canAssign.length > 0;

  return (
    <div>
      <PageHeader
        eyebrow="Senarai"
        title="Warden"
        action={
          canManage ? (
            <button
              type="button"
              onClick={() => setShowAddModal(true)}
              className="px-3 py-1.5 text-sm font-semibold rounded bg-brass text-white hover:bg-brass-deep transition-colors"
            >
              + Tambah Warden
            </button>
          ) : undefined
        }
      />

      {!canManage && user?.is_admin === true && (
        <p className="mb-4 rounded-md border border-paper-line bg-paper-raised px-3 py-2 text-xs text-dim-text">
          {user.iam_ready === false ? (
            <>
              Pengurusan warden tidak tersedia buat sementara.{' '}
              <a
                className="font-semibold text-brass-deep underline"
                href="/api/auth/login?prompt=login&next=%2Fwardens"
              >
                Log masuk semula
              </a>{' '}
              untuk menyambung sesi MITS IAM.
            </>
          ) : (
            <>
              Akaun anda boleh menyemak senarai warden, tetapi MITS IAM belum
              mengiktiraf anda sebagai pengurus jawatan warden. Hubungi pentadbir
              IAM untuk menambah anda dalam senarai pengurus aplikasi ini.
            </>
          )}
        </p>
      )}

      <WardenTable
        wardens={wardens}
        currentUserId={user?.id}
        canManage={canManage}
        onViewReports={(id) => router.push(`/reports?warden=${id}`)}
        onEdit={setEditWarden}
        onRevoke={setRevokeWarden}
        onReinstate={(w) => handleReinstate(w.id)}
      />

      <WardenCards
        wardens={wardens}
        currentUserId={user?.id}
        canManage={canManage}
        onViewReports={(id) => router.push(`/reports?warden=${id}`)}
        onEdit={setEditWarden}
        onRevoke={setRevokeWarden}
        onReinstate={(w) => handleReinstate(w.id)}
      />

      <AddWardenModal
        key={String(showAddModal)}
        open={showAddModal}
        busy={adding}
        onClose={() => setShowAddModal(false)}
        onAdd={handleAdd}
      />

      <EditWardenModal
        key={editWarden?.id || 'closed'}
        warden={editWarden}
        busy={updating}
        onClose={() => setEditWarden(null)}
        onSave={handleUpdate}
      />

      <RevokeConfirmModal
        warden={revokeWarden}
        onClose={() => setRevokeWarden(null)}
        onConfirm={handleRevoke}
      />
    </div>
  );
}
