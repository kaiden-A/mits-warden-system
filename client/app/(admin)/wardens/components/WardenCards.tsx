'use client';

import { RoleBadge, StatusBadge } from './Badges';
import WardenActionsMenu from './WardenActionsMenu';
import type { Warden } from '../types';

const LEADERSHIP_ROLES = ['ketua_warden', 'admin_sekolah'];

export default function WardenCards({
  wardens,
  currentUserId,
  canManage,
  onViewReports,
  onEdit,
  onRevoke,
  onReinstate,
}: {
  wardens: Warden[];
  currentUserId?: string;
  canManage: boolean;
  onViewReports: (id: string) => void;
  onEdit: (w: Warden) => void;
  onRevoke: (w: Warden) => void;
  onReinstate: (w: Warden) => void;
}) {
  return (
    <div className="sm:hidden space-y-3">
      {wardens.map((w) => (
        <div key={w.id} className="bg-paper-raised border border-paper-line rounded-lg p-4">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="min-w-0">
              <p className="font-heading font-semibold text-sm truncate">{w.name}</p>
              <p className="font-mono text-[0.65rem] text-dim-text mt-0.5 truncate">{w.email}</p>
            </div>
            <div className="flex items-center gap-1.5 flex-shrink-0">
              {w.roles
                .filter((role) => LEADERSHIP_ROLES.includes(role))
                .map((role) => (
                  <RoleBadge key={role} role={role} size="sm" />
                ))}
              <StatusBadge status={w.status} />
              <WardenActionsMenu
                warden={w}
                currentUserId={currentUserId}
                canManage={canManage}
                onViewReports={onViewReports}
                onEdit={onEdit}
                onRevoke={onRevoke}
                onReinstate={onReinstate}
              />
            </div>
          </div>
          <div className="flex items-center gap-3 text-xs text-dim-text">
            <span>{w.hostel}</span>
            <span className="w-1 h-1 rounded-full bg-paper-line" />
            <span>{w.report_count} laporan</span>
          </div>
        </div>
      ))}
    </div>
  );
}
