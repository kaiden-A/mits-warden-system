'use client';

import { AdminBadge, StatusBadge } from './Badges';
import WardenActionsMenu from './WardenActionsMenu';
import type { Warden } from '../types';

export default function WardenTable({ wardens, currentUserId, onViewReports, onEdit, onToggleAdmin, onRevoke, onReinstate }: {
  wardens: Warden[];
  currentUserId?: string;
  onViewReports: (id: string) => void;
  onEdit: (w: Warden) => void;
  onToggleAdmin: (w: Warden) => void;
  onRevoke: (w: Warden) => void;
  onReinstate: (w: Warden) => void;
}) {
  return (
    <div className="hidden sm:block bg-paper-raised border border-paper-line rounded-lg p-4 overflow-x-auto">
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className="text-left text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line">Nama</th>
            <th className="text-left text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line">Emel</th>
            <th className="text-left text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line">Asrama</th>
            <th className="text-left text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line">Status</th>
            <th className="text-left text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line">Laporan</th>
            <th className="text-right text-[0.68rem] uppercase tracking-wider text-dim-text font-mono font-semibold py-2 px-2 border-b border-paper-line"></th>
          </tr>
        </thead>
        <tbody>
          {wardens.map(w => (
            <tr key={w.id}>
              <td className="py-3 px-2 border-b border-paper-line">
                <div className="flex items-center gap-2 flex-wrap">
                  <strong className="text-sm">{w.name}</strong>
                  {w.is_admin && <AdminBadge />}
                </div>
              </td>
              <td className="py-3 px-2 border-b border-paper-line font-mono text-xs text-dim-text">{w.email}</td>
              <td className="py-3 px-2 border-b border-paper-line text-sm">{w.hostel}</td>
              <td className="py-3 px-2 border-b border-paper-line">
                <StatusBadge status={w.status} />
              </td>
              <td className="py-3 px-2 border-b border-paper-line text-sm">{w.report_count}</td>
              <td className="py-3 px-2 border-b border-paper-line">
                <div className="flex justify-end">
                  <WardenActionsMenu
                    warden={w}
                    currentUserId={currentUserId}
                    onViewReports={onViewReports}
                    onEdit={onEdit}
                    onToggleAdmin={onToggleAdmin}
                    onRevoke={onRevoke}
                    onReinstate={onReinstate}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
