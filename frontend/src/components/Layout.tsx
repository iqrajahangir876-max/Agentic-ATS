import { AnimatePresence, motion, useScroll, useSpring } from "framer-motion";
import {
  Activity, BarChart3, Boxes, Briefcase, Command, FlaskConical, KanbanSquare, LayoutDashboard, LogOut, Menu,
  Settings as SettingsIcon, ShieldCheck, Trophy, Upload, X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { CommandPalette } from "./CommandPalette";
import { cx } from "./ui";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/jobs", label: "Jobs", icon: Briefcase },
  { to: "/upload", label: "Upload resumes", icon: Upload },
  { to: "/ranking", label: "Ranking", icon: Trophy },
  { to: "/pipeline", label: "Pipeline", icon: KanbanSquare },
  { to: "/traces", label: "Agent traces", icon: Activity },
  { to: "/models", label: "Model registry", icon: Boxes },
  { to: "/evaluation", label: "Evaluation", icon: FlaskConical },
  { to: "/audit", label: "Audit & privacy", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Background() {
  return (
    <>
      <div className="blob blob-violet" />
      <div className="blob blob-pink" />
      <div className="blob blob-coral" />
      <div className="blob blob-amber" />
      <Sunburst className="sunburst sunburst-gold" color="#f2b630" />
      <Sunburst className="sunburst sunburst-orange" color="#f7931e" />
      <Sunburst className="sunburst sunburst-brown" color="#7a4330" />
    </>
  );
}

function Sunburst({ className, color }: { className: string; color: string }) {
  const pts = Array.from({ length: 32 }, (_, i) => {
    const a = (i / 32) * Math.PI * 2;
    const r = i % 2 === 0 ? 50 : 22;
    return `${50 + r * Math.cos(a)},${50 + r * Math.sin(a)}`;
  }).join(" ");
  return (
    <svg viewBox="0 0 100 100" className={className} aria-hidden>
      <polygon points={pts} fill={color} />
    </svg>
  );
}

function ScrollProgress() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 140, damping: 24 });
  return <motion.div style={{ scaleX }} className="fixed inset-x-0 top-0 z-50 h-1 origin-left bg-gradient-to-r from-[#7a4330] via-[#f7931e] to-[#f2b630]" aria-hidden />;
}

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {NAV.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          onClick={() => setMobileOpen(false)}
          className={({ isActive }) =>
            cx(
              "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
              isActive ? "text-[#3b2219]" : "text-white/70 hover:bg-white/10 hover:text-white",
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && (
                <motion.span
                  layoutId={mobileOpen ? "nav-pill-m" : "nav-pill"}
                  className="absolute inset-0 rounded-xl bg-gradient-to-r from-[#f7931e] to-[#f2b630] shadow-[0_8px_22px_-8px_rgba(247,147,30,.8)]"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                />
              )}
              <Icon className="relative h-4 w-4 shrink-0 transition-transform duration-300 group-hover:rotate-[-8deg] group-hover:scale-110" aria-hidden />
              <span className="relative transition-transform duration-300 group-hover:translate-x-0.5">{label}</span>
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="relative min-h-screen">
      <ScrollProgress />
      <Background />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-pink-500 focus:px-3 on-solid focus:py-2">
        Skip to content
      </a>
      <aside className="brown-panel on-brown fixed inset-y-3 left-3 z-30 hidden w-60 flex-col rounded-3xl p-4 lg:flex">
        <Brand />
        <div className="mt-6 flex-1 overflow-y-auto">{nav}</div>
        <UserBox name={user?.full_name || user?.email || ""} role={user?.role || ""} onLogout={logout} />
      </aside>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div className="fixed inset-0 z-40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
            <motion.aside initial={{ x: -280 }} animate={{ x: 0 }} exit={{ x: -280 }} className="brown-panel on-brown absolute inset-y-0 left-0 flex w-64 flex-col p-4">
              <div className="flex items-center justify-between">
                <Brand />
                <button aria-label="Close menu" onClick={() => setMobileOpen(false)} className="rounded-lg p-1 hover:bg-white/10">
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="mt-6 flex-1 overflow-y-auto">{nav}</div>
              <UserBox name={user?.full_name || user?.email || ""} role={user?.role || ""} onLogout={logout} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="relative z-10 lg:pl-[16.5rem]">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 px-4 py-3 md:px-8">
          <button aria-label="Open menu" onClick={() => setMobileOpen(true)} className="glass rounded-xl p-2 lg:hidden">
            <Menu className="h-5 w-5" />
          </button>
          <button
            onClick={() => setPaletteOpen(true)}
            className="glass flex flex-1 items-center gap-2 rounded-xl px-3.5 py-2 text-left text-sm text-white/50 transition hover:text-white/80 md:max-w-md"
            aria-label="Open command palette (Ctrl+K)"
          >
            <Command className="h-4 w-4" /> Search pages and actions…
            <kbd className="ml-auto rounded-md border border-white/15 bg-white/5 px-1.5 py-0.5 text-[10px]">Ctrl K</kbd>
          </button>
        </header>
        <main id="main" className="px-4 pb-16 pt-2 md:px-8">
          <AnimatePresence mode="wait">
            <motion.div
              key={loc.pathname}
              initial={{ opacity: 0, y: 14, filter: "blur(4px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, y: -8, filter: "blur(4px)" }}
              transition={{ duration: 0.28, ease: "easeOut" }}
            >
              {children}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <CommandPalette open={paletteOpen} setOpen={setPaletteOpen} />
    </div>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="btn-gradient grid h-9 w-9 place-items-center rounded-xl">
        <BarChart3 className="h-5 w-5" />
      </div>
      <div>
        <p className="font-display text-[15px] leading-tight tracking-wide">AGENTIC ATS</p>
        <p className="text-[11px] text-white/50">evidence-first hiring</p>
      </div>
    </div>
  );
}

function UserBox({ name, role, onLogout }: { name: string; role: string; onLogout: () => void }) {
  return (
    <div className="mt-4 flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 p-3">
      <div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-[#f7931e] to-[#f2b630] text-sm font-bold text-[#3b2219]">
        {name.slice(0, 1).toUpperCase()}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold">{name}</p>
        <p className="text-[11px] capitalize text-white/50">{role}</p>
      </div>
      <button onClick={onLogout} aria-label="Log out" className="rounded-lg p-1.5 text-white/60 hover:bg-white/10 hover:text-white">
        <LogOut className="h-4 w-4" />
      </button>
    </div>
  );
}
