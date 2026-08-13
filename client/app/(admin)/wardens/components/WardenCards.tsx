'use client';

import { AdminBadge, StatusBadge } from './Badges';
import WardenActionsMenu from './WardenActionsMenu';
import type { Warden } from '../types';

export default function WardenCards({ wardens, currentUserId, onViewReports, onEdit, onToggleAdmin, onRevoke, onReinstate }: {
  wardens: Warden[];
  currentUserId?: string;
  onViewReports: (id: string) => void;
  onEdit: (w: Warden) => void;
  onToggleAdmin: (w: Warden) => void;
  onRevoke: (w: Warden) => void;
  onReinstate: (w: Warden) => void;
}) {
  return (
    <div className="sm:hidden space-y-3">
      {wardens.map(w => (
        <div key={w.id} className="bg-paper-raised border border-paper-line rounded-lg p-4">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="min-w-0">
              <p className="font-heading font-semibold text-sm truncate">{w.name}</p>
              <p className="font-mono text-[0.65rem] text-dim-text mt-0.5 truncate">{w.email}</p>
            </div>
            <div className="flex items-center gap-1.5 flex-shrink-0">
              {w.is_admin && <AdminBadge size="sm" />}
              <StatusBadge status={w.status} />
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
          </div>
          <div className="flex items-center gap-3 text-xs text-dim-text">
            <span>{w.hostel}</span>
            <span className="w-1 h-1 rounded-full bg-paper-line"></span>
            <span>{w.report_count} laporan</span>
          </div>
        </div>
      ))}
    </div>
  );
}
