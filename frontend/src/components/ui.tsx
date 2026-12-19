import { AnimatePresence, animate, motion, useMotionValue, useTransform } from "framer-motion";
import { AlertTriangle, Inbox, Loader2, X } from "lucide-react";
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function Card({ children, className, hover = false, onMouseMove, ...rest }: { children: ReactNode; className?: string; hover?: boolean } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      {...rest}
      onMouseMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
        e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
        onMouseMove?.(e);
      }}
      className={cx(
        "glass spotlight rounded-2xl p-5 transition-all duration-300",
        hover && "hover:-translate-y-1 hover:border-pink-400/40 hover:shadow-[0_22px_50px_-16px_rgba(238,108,27,0.45)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "subtle"; loading?: boolean; size?: "sm" | "md" };
export function Button({ variant = "primary", loading, size = "md", className, children, disabled, onClick, ...rest }: BtnProps) {
  const [ripples, setRipples] = useState<{ id: number; x: number; y: number; s: number }[]>([]);
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        const s = Math.max(r.width, r.height);
        const id = Date.now() + Math.random();
        setRipples((p) => [...p, { id, x: e.clientX - r.left - s / 2, y: e.clientY - r.top - s / 2, s }]);
        setTimeout(() => setRipples((p) => p.filter((x) => x.id !== id)), 650);
        onClick?.(e);
      }}
      className={cx(
        "relative inline-flex items-center justify-center gap-2 overflow-hidden rounded-xl font-semibold transition-all duration-200 active:scale-[0.96] disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-3 py-1.5 text-xs" : "px-4 py-2.5 text-sm",
        variant === "primary" && "btn-gradient",
        variant === "ghost" && "border border-white/15 bg-white/5 text-white/90 hover:-translate-y-0.5 hover:border-pink-400/50 hover:bg-pink-500/10",
        variant === "subtle" && "text-white/70 hover:bg-white/10 hover:text-white",
        variant === "danger" && "on-solid bg-rose-500/90 shadow-[0_8px_24px_-6px_rgba(225,29,72,.5)] hover:bg-rose-500",
        className,
      )}
    >
      {ripples.map((r) => (
        <span key={r.id} className="ripple" style={{ left: r.x, top: r.y, width: r.s, height: r.s }} aria-hidden />
      ))}
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Badge({ children, tone = "neutral", className, title }: { children: ReactNode; tone?: "neutral" | "match" | "gap" | "violet" | "amber" | "pink"; className?: string; title?: string }) {
  const tones = {
    neutral: "bg-white/10 text-white/80 border-white/15",
    match: "bg-emerald-500/15 text-emerald-300 border-emerald-400/30",
    gap: "bg-rose-500/15 text-rose-300 border-rose-400/30",
    violet: "bg-violet-500/15 text-violet-200 border-violet-400/30",
    amber: "bg-amber-500/15 text-amber-200 border-amber-400/30",
    pink: "bg-pink-500/15 text-pink-200 border-pink-400/30",
  };
  return (
    <span title={title} className={cx("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium", tones[tone], className)}>
      {children}
    </span>
  );
}

export function ConfidenceBadge({ value }: { value: number }) {
  const tone = value >= 0.85 ? "match" : value >= 0.7 ? "amber" : "gap";
  return (
    <Badge tone={tone} title="Extraction confidence">
      {Math.round(value * 100)}%
    </Badge>
  );
}

export function CountUp({ value, decimals = 0, className }: { value: number; decimals?: number; className?: string }) {
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => v.toFixed(decimals));
  useEffect(() => {
    const c = animate(mv, value, { duration: 1.1, ease: "easeOut" });
    return c.stop;
  }, [value, mv]);
  return <motion.span className={className}>{text}</motion.span>;
}

export function ScoreRing({ score, size = 52, stroke = 5 }: { score: number; size?: number; stroke?: number }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, score)) / 100;
  const id = useRef(`g${Math.random().toString(36).slice(2)}`).current;
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }} role="img" aria-label={`Score ${score.toFixed(1)} out of 100`}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#7a4330" />
            <stop offset="60%" stopColor="#f7931e" />
            <stop offset="100%" stopColor="#f2b630" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="rgba(59,34,25,0.1)" strokeWidth={stroke} fill="none" />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={`url(#${id})`}
          strokeWidth={stroke}
          strokeLinecap="round"
          fill="none"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - pct) }}
          transition={{ duration: 1, ease: "easeOut" }}
        />
      </svg>
      <span className="absolute text-xs font-bold">{score.toFixed(0)}</span>
    </div>
  );
}

export function MiniBar({ value, color, label }: { value: number; color: string; label?: string }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10" title={label ? `${label}: ${value.toFixed(0)}` : undefined}>
      <motion.div className="h-full rounded-full" style={{ background: color }} initial={{ width: 0 }} animate={{ width: `${Math.max(2, value)}%` }} transition={{ duration: 0.8, ease: "easeOut" }} />
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("skeleton rounded-xl", className)} aria-hidden />;
}

export function SkeletonRows({ n = 5 }: { n?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: n }).map((_, i) => (
        <Skeleton key={i} className="h-14 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({ title, text, action, icon }: { title: string; text?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/15 px-6 py-14 text-center">
      <div className="mb-3 rounded-2xl bg-gradient-to-br from-violet-500/30 to-pink-500/30 p-3 text-pink-200">{icon ?? <Inbox className="h-6 w-6" />}</div>
      <h3 className="text-base font-semibold">{title}</h3>
      {text && <p className="mt-1 max-w-md text-sm text-white/60">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className="flex flex-col items-center rounded-2xl border border-rose-400/30 bg-rose-500/10 px-6 py-10 text-center">
      <AlertTriangle className="mb-2 h-6 w-6 text-rose-300" />
      <p className="font-semibold text-rose-200">Something went wrong</p>
      <p className="mt-1 max-w-md text-sm text-rose-100/70">{msg}</p>
      {retry && (
        <Button variant="ghost" className="mt-4" onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEscape(open, onClose);
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} aria-hidden />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={title}
            className={cx("glass-strong relative max-h-[88vh] w-full overflow-y-auto rounded-2xl p-6 shadow-2xl", wide ? "max-w-4xl" : "max-w-lg")}
            initial={{ scale: 0.94, y: 16 }}
            animate={{ scale: 1, y: 0 }}
            exit={{ scale: 0.96, y: 10 }}
            transition={{ type: "spring", stiffness: 320, damping: 28 }}
          >
            <div className="mb-4 flex items-start justify-between gap-4">
              <h2 className="text-lg font-bold">{title}</h2>
              <button onClick={onClose} aria-label="Close dialog" className="rounded-lg p-1 text-white/60 hover:bg-white/10 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <FocusTrap>{children}</FocusTrap>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  useEscape(open, onClose);
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" onClick={onClose} aria-hidden />
          <motion.aside
            role="dialog"
            aria-modal="true"
            className="glass-strong absolute right-0 top-0 flex h-full w-full max-w-3xl flex-col border-l border-white/15 shadow-2xl"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 260, damping: 30 }}
          >
            <div className="flex items-center justify-between border-b border-white/10 px-6 py-4">
              <div className="min-w-0">{title}</div>
              <button onClick={onClose} aria-label="Close panel" className="rounded-lg p-1 text-white/60 hover:bg-white/10 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-6 py-5">
              <FocusTrap>{children}</FocusTrap>
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

function useEscape(open: boolean, onClose: () => void) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
}

function FocusTrap({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const prev = document.activeElement as HTMLElement | null;
    const first = el.querySelector<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])");
    first?.focus();
    return () => prev?.focus?.();
  }, []);
  return <div ref={ref}>{children}</div>;
}

export function Input({ label, className, ...rest }: React.InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  const id = useRef(`i${Math.random().toString(36).slice(2)}`).current;
  return (
    <label htmlFor={id} className="block">
      {label && <span className="mb-1.5 block text-xs font-medium text-white/70">{label}</span>}
      <input
        id={id}
        {...rest}
        className={cx(
          "w-full rounded-xl border border-white/15 bg-white/5 px-3.5 py-2.5 text-sm text-white placeholder:text-white/35 outline-none transition focus:border-pink-400/60 focus:bg-white/10",
          className,
        )}
      />
    </label>
  );
}

export function Textarea({ label, className, ...rest }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string }) {
  const id = useRef(`t${Math.random().toString(36).slice(2)}`).current;
  return (
    <label htmlFor={id} className="block">
      {label && <span className="mb-1.5 block text-xs font-medium text-white/70">{label}</span>}
      <textarea
        id={id}
        {...rest}
        className={cx(
          "w-full rounded-xl border border-white/15 bg-white/5 px-3.5 py-2.5 text-sm text-white placeholder:text-white/35 outline-none transition focus:border-pink-400/60 focus:bg-white/10",
          className,
        )}
      />
    </label>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight md:text-3xl">
          <span className="text-gradient">{title}</span>
        </h1>
        {subtitle && <p className="mt-1 text-sm text-white/60">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export const stagger = {
  container: { hidden: {}, show: { transition: { staggerChildren: 0.05 } } },
  item: { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } },
};

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function fmtDate(s?: string | null) {
  if (!s) return "—";
  const d = new Date(s.endsWith("Z") || s.includes("+") ? s : s + "Z");
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
