import { useSchedulePatch } from '../contexts/SchedulePatchContext';

export default function LiveEventToast() {
  const { currentToast } = useSchedulePatch();

  if (!currentToast) return null;

  return (
    <div className="fixed top-[68px] right-4 z-[130] w-[min(560px,calc(100vw-2rem))] animate-live-toast-in">
      <div className="rounded-2xl border border-border-light bg-glass shadow-toast backdrop-blur-md overflow-hidden">
        <div className="px-4 py-3 border-b border-border-light toast-header">
          <div className="text-[11px] font-bold uppercase tracking-[0.12em] text-brand-teal-text">
            New live event{currentToast.senderLabel ? ` · ${currentToast.senderLabel}` : ''}
          </div>
          <div className="mt-1 text-[15px] font-semibold text-text-main leading-[1.35]">
            {currentToast.title}
          </div>
        </div>
        <div className="px-4 py-3 text-[13px] text-text-2 leading-[1.5] bg-surface">
          {currentToast.summary}
        </div>
      </div>
    </div>
  );
}
