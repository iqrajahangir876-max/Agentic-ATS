import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Briefcase, CornerDownLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { NAV } from "./Layout";
import { cx } from "./ui";

type Item = { id: string; label: string; hint: string; icon: any; run: () => void };

export function CommandPalette({ open, setOpen }: { open: boolean; setOpen: (v: boolean) => void }) {
  const nav = useNavigate();
  const { logout } = useAuth();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const { data: jobs } = useQuery({ queryKey: ["jobs"], queryFn: () => api<any[]>("/jobs"), enabled: open });

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(!open);
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, setOpen]);

  useEffect(() => {
    if (open) {
      setQ("");
      setSel(0);
      setTimeout(() => inputRef.current?.focus(), 30);
    }
  }, [open]);

  const items: Item[] = useMemo(() => {
    const go = (to: string) => () => {
      nav(to);
      setOpen(false);
    };
    const base: Item[] = NAV.map((n) => ({ id: n.to, label: n.label, hint: "Go to page", icon: n.icon, run: go(n.to) }));
    (jobs ?? []).forEach((j) =>
      base.push({ id: `rank-${j.id}`, label: `Rank candidates for “${j.title}”`, hint: "Run ranking", icon: Briefcase, run: go(`/ranking?job=${j.id}`) }),
    );
    base.push({ id: "logout", label: "Log out", hint: "Account", icon: CornerDownLeft, run: () => { logout(); setOpen(false); } });
    const ql = q.toLowerCase();
    return base.filter((i) => i.label.toLowerCase().includes(ql));
  }, [jobs, q, nav, setOpen, logout]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(items.length - 1, s + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(0, s - 1)); }
    if (e.key === "Enter") items[sel]?.run();
    if (e.key === "Escape") setOpen(false);
  };

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-start justify-center p-4 pt-[12vh]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            initial={{ y: -12, scale: 0.97 }}
            animate={{ y: 0, scale: 1 }}
            exit={{ y: -8, scale: 0.98 }}
            className="glass-strong relative w-full max-w-xl overflow-hidden rounded-2xl shadow-2xl"
          >
            <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3">
              <Search className="h-4 w-4 text-white/50" />
              <input
                ref={inputRef}
                value={q}
                onChange={(e) => { setQ(e.target.value); setSel(0); }}
                onKeyDown={onKey}
                placeholder="Type a page or action…"
                aria-label="Search commands"
                className="flex-1 bg-transparent text-sm outline-none placeholder:text-white/40"
              />
            </div>
            <ul className="max-h-80 overflow-y-auto p-2" role="listbox">
              {items.length === 0 && <li className="px-3 py-6 text-center text-sm text-white/50">No matches</li>}
              {items.map((it, i) => (
                <li
                  key={it.id}
                  role="option"
                  aria-selected={i === sel}
                  onMouseEnter={() => setSel(i)}
                  onClick={it.run}
                  className={cx("flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm", i === sel ? "bg-gradient-to-r from-violet-500/30 to-pink-500/20" : "text-white/75")}
                >
                  <it.icon className="h-4 w-4" />
                  <span className="flex-1 truncate">{it.label}</span>
                  <span className="text-[11px] text-white/40">{it.hint}</span>
                </li>
              ))}
            </ul>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
