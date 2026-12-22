'use client';

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Warden } from '../types';

function MenuItem({
  label,
  danger,
  onClick,
}: {
  label: string;
  danger?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`block w-full text-left px-4 py-2 text-sm hover:bg-paper transition-colors ${danger ? 'text-red' : 'text-ink-text'}`}
    >
      {label}
    </button>
  );
}

export default function WardenActionsMenu({
  warden,
  currentUserId,
  canManage,
  onViewReports,
  onEdit,
  onRevoke,
  onReinstate,
}: {
  warden: Warden;
  currentUserId?: string;
  canManage: boolean;
  onViewReports: (id: string) => void;
  onEdit: (w: Warden) => void;
  onRevoke: (w: Warden) => void;
  onReinstate: (w: Warden) => void;
}) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; right: number } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);

  const toggle = () => {
    if (open) {
      setOpen(false);
      return;
    }
    const rect = btnRef.current!.getBoundingClientRect();
    setPos({
      top: rect.bottom + 4,
      right: Math.max(8, window.innerWidth - rect.right),
    });
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
    const handleOutside = (e: MouseEvent) => {
      const target = e.target;
      if (target instanceof Element && !target.closest('[data-warden-menu]')) {
        setOpen(false);
      }
    };
    const handleScroll = () => setOpen(false);
    const handleResize = () => setOpen(false);
    document.addEventListener('mousedown', handleOutside);
    window.addEventListener('scroll', handleScroll, true);
    window.addEventListener('resize', handleResize);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      window.removeEventListener('scroll', handleScroll, true);
      window.removeEventListener('resize', handleResize);
    };
  }, [open]);

  const run = (fn: () => void) => {
    setOpen(false);
    fn();
  };

  const isSelf = warden.id === currentUserId;

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        onClick={toggle}
        aria-label="Tindakan warden"
        aria-expanded={open}
        className="flex items-center justify-center w-8 h-8 rounded border border-paper-line bg-transparent text-ink-text hover:bg-paper transition-colors"
      >
        <span className="material-symbols-outlined text-lg leading-none">more_vert</span>
      </button>
      {open && pos && createPortal(
        <div
          data-warden-menu
          className="fixed z-50 min-w-[170px] bg-paper-raised border border-paper-line rounded-lg shadow-lg py-1"
          style={{ top: pos.top, right: pos.right }}
        >
          <MenuItem label="Lihat Laporan" onClick={() => run(() => onViewReports(warden.id))} />
          <MenuItem label="Sunting Asrama" onClick={() => run(() => onEdit(warden))} />
          {canManage && (
            <>
              <div className="my-1 border-t border-paper-line" />
              {warden.status === 'active' ? (
                !isSelf && (
                  <MenuItem
                    label="Tarik Jawatan Warden"
                    danger
                    onClick={() => run(() => onRevoke(warden))}
                  />
                )
              ) : (
                <MenuItem
                  label="Aktifkan Semula"
                  onClick={() => run(() => onReinstate(warden))}
                />
              )}
            </>
          )}
        </div>,
        document.body,
      )}
    </>
  );
}
