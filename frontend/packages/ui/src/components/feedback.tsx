import type { ErrorInfo, ReactNode } from "react";
import { Component, createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useOnline } from "../hooks";
import { Button } from "./basic";
import { TextArea } from "./forms";

/** Dialog used for payment prompts, "start a new bag?" and confirmations. */
export function BottomSheet({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    ref.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="k-modal" onClick={onClose}>
      <div
        className="k-sheet"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={ref}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="k-section">{title}</h2>
        {children}
      </div>
    </div>
  );
}

/** Destructive actions require a reason and a confirmation (Style Guide §6.4). */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel,
  requireReason,
  reasonLabel = "Reason",
  danger,
  loading,
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  message?: ReactNode;
  confirmLabel: string;
  requireReason?: boolean;
  reasonLabel?: string;
  danger?: boolean;
  loading?: boolean;
  onConfirm: (reason: string) => void;
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  useEffect(() => {
    if (open) setReason("");
  }, [open]);
  return (
    <BottomSheet open={open} onClose={onClose} title={title}>
      {message ? <div className="k-muted">{message}</div> : null}
      {requireReason ? (
        <TextArea label={reasonLabel} value={reason} onChange={(e) => setReason(e.target.value)} />
      ) : null}
      <div className="k-row">
        <Button variant="outline" full onClick={onClose}>
          Go back
        </Button>
        <Button
          variant={danger ? "danger" : "primary"}
          full
          loading={loading}
          disabled={requireReason && reason.trim().length < 3}
          onClick={() => onConfirm(reason.trim())}
        >
          {confirmLabel}
        </Button>
      </div>
    </BottomSheet>
  );
}

export interface ToastOptions {
  /** One follow-up action, such as "View bag". */
  action?: { label: string; onClick: () => void };
}
interface ToastItem extends ToastOptions {
  id: number;
  text: string;
}
type ShowToast = (text: string, options?: ToastOptions) => void;
const ToastContext = createContext<ShowToast>(() => undefined);

/** One-line toast, role="status": 4 s, or 6 s when it carries an action. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const show = useCallback<ShowToast>(
    (text, options) => {
      const id = Date.now() + Math.random();
      setItems((xs) => [...xs.slice(-2), { id, text, action: options?.action }]);
      window.setTimeout(() => dismiss(id), options?.action ? 6000 : 4000);
    },
    [dismiss],
  );
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="k-toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`k-toast ${t.action ? "k-has-action" : ""}`}>
            <span>{t.text}</span>
            {t.action ? (
              <button
                type="button"
                className="k-toast-action"
                onClick={() => {
                  dismiss(t.id);
                  t.action?.onClick();
                }}
              >
                {t.action.label}
              </button>
            ) : null}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

/** Heading, one sentence, one action. */
export function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="k-empty">
      <h2 className="k-section">{title}</h2>
      <p>{text}</p>
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message?: string; onRetry?: () => void }) {
  return (
    <EmptyState
      title="Something went wrong"
      text={message ?? "We couldn’t load this. Check your connection and try again."}
      action={
        onRetry ? (
          <Button variant="outline" onClick={onRetry}>
            Try again
          </Button>
        ) : undefined
      }
    />
  );
}

export function OfflineBanner() {
  const online = useOnline();
  if (online) return null;
  return (
    <div className="k-offline" role="status">
      You’re offline. We’ll update when you’re back.
    </div>
  );
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("UI error", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="k-screen">
          <ErrorState
            message="This screen hit a problem. Reload to try again."
            onRetry={() => window.location.reload()}
          />
        </div>
      );
    }
    return this.props.children;
  }
}
