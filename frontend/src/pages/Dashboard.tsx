import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Briefcase, ClipboardCheck, Trophy, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, Card, CountUp, EmptyState, ErrorState, PageHeader, Skeleton, fmtDate, stagger } from "../components/ui";
import { api } from "../lib/api";

const tooltipStyle = { background: "rgba(30,16,48,.95)", border: "1px solid rgba(255,255,255,.15)", borderRadius: 12, color: "#fff" };
const FUNNEL_COLORS = ["#8b5cf6", "#a855f7", "#ec4899", "#fb7185", "#f59e0b"];

export default function Dashboard() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/dashboard"), refetchInterval: 15000 });

  if (error) return <ErrorState error={error} retry={refetch} />;
  const k = data?.kpis;
  const kpis = [
    { label: "Open jobs", value: k?.jobs, icon: Briefcase, to: "/jobs", tone: "from-violet-500/40 to-violet-500/5" },
    { label: "Candidates", value: k?.candidates, icon: Users, to: "/upload", tone: "from-pink-500/40 to-pink-500/5" },
    { label: "Rankings run", value: k?.rankings_run, icon: Trophy, to: "/ranking", tone: "from-rose-400/40 to-rose-400/5" },
    { label: "Pending approvals", value: k?.pending_approvals, icon: ClipboardCheck, to: "/ranking", tone: "from-amber-500/40 to-amber-500/5" },
  ];
  const hasScores = data?.score_distribution?.some((b: any) => b.count > 0);

  return (
    <div>
      <PageHeader title="Dashboard" subtitle="Your hiring pipeline at a glance" actions={<Link to="/ranking"><Button>Run a ranking</Button></Link>} />
      <motion.div variants={stagger.container} initial="hidden" animate="show" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {kpis.map((kp) => (
          <motion.div key={kp.label} variants={stagger.item}>
            <Link to={kp.to} aria-label={`${kp.label}: ${kp.value ?? "loading"}`}>
              <Card hover className="relative overflow-hidden">
                <div className={`absolute -right-6 -top-6 h-24 w-24 rounded-full bg-gradient-to-br ${kp.tone} blur-xl`} />
                <kp.icon className="h-5 w-5 text-white/70" />
                <div className="mt-3 text-3xl font-extrabold">{isLoading ? <Skeleton className="h-8 w-16" /> : <CountUp value={kp.value ?? 0} />}</div>
                <p className="text-sm text-white/60">{kp.label}</p>
              </Card>
            </Link>
          </motion.div>
        ))}
      </motion.div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-4 font-semibold">Score distribution (latest rankings)</h2>
          {isLoading ? <Skeleton className="h-60" /> : hasScores ? (
            <div className="h-60">
              <ResponsiveContainer>
                <BarChart data={data.score_distribution}>
                  <defs>
                    <linearGradient id="barG" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#ec4899" />
                      <stop offset="100%" stopColor="#8b5cf6" />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                  <XAxis dataKey="bucket" stroke="rgba(255,255,255,.5)" fontSize={11} />
                  <YAxis stroke="rgba(255,255,255,.5)" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.05)" }} />
                  <Bar dataKey="count" fill="url(#barG)" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="No rankings yet" text="Run a ranking to see how candidates score." action={<Link to="/ranking"><Button size="sm">Rank candidates</Button></Link>} />}
        </Card>
        <Card>
          <h2 className="mb-4 font-semibold">Pipeline by stage</h2>
          {isLoading ? <Skeleton className="h-60" /> : data.funnel?.some((f: any) => f.count) ? (
            <ul className="space-y-3" aria-label="Candidates per pipeline stage">
              {data.funnel.map((f: any, i: number) => {
                const max = Math.max(...data.funnel.map((x: any) => x.count), 1);
                return (
                  <li key={f.stage}>
                    <div className="mb-1 flex justify-between text-xs"><span className="capitalize text-white/70">{f.stage}</span><span className="font-mono">{f.count}</span></div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-white/10">
                      <motion.div className="h-full rounded-full" style={{ background: f.stage === "rejected" ? "#f43f5e" : FUNNEL_COLORS[i] }} initial={{ width: 0 }} animate={{ width: `${(f.count / max) * 100}%` }} transition={{ duration: 0.8, delay: i * 0.08 }} />
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : <EmptyState title="Pipeline is empty" text="Ranked candidates appear here." />}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card>
          <h2 className="mb-4 font-semibold">Model latency, ms (log scale, p50 / p95)</h2>
          {isLoading ? <Skeleton className="h-60" /> : data.model_latency?.length ? (
            <div className="h-60">
              <ResponsiveContainer>
                <BarChart data={data.model_latency.map((m: any) => ({ ...m, model: m.model.split("/").pop().slice(0, 18) }))} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
                  <XAxis type="number" scale="log" domain={[1, "auto"]} allowDataOverflow stroke="rgba(255,255,255,.5)" fontSize={11} />
                  <YAxis type="category" dataKey="model" width={110} stroke="rgba(255,255,255,.5)" fontSize={10} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.05)" }} />
                  <Bar dataKey="p50" fill="#8b5cf6" radius={[0, 6, 6, 0]} />
                  <Bar dataKey="p95" fill="#ec4899" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="No latency samples" text="Latency is measured live — run a ranking first." />}
        </Card>
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-semibold">Recent activity</h2>
          {isLoading ? <Skeleton className="h-60" /> : data.recent_activity?.length ? (
            <ul className="divide-y divide-white/5">
              {data.recent_activity.map((a: any, i: number) => (
                <motion.li key={i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.03 }} className="flex items-center gap-3 py-2.5 text-sm">
                  <span className="rounded-lg bg-white/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-pink-200">{a.action}</span>
                  <span className="flex-1 truncate text-white/80">
                    {a.resource_type} {a.resource_id ? `#${a.resource_id.slice(0, 8)}` : ""} {a.details && <span className="text-white/45">— {a.details}</span>}
                  </span>
                  <span className="hidden text-xs text-white/40 sm:inline">{a.user_email ?? "system"}</span>
                  <span className="text-xs text-white/40">{fmtDate(a.created_at)}</span>
                </motion.li>
              ))}
            </ul>
          ) : <EmptyState title="No activity yet" />}
        </Card>
      </div>
    </div>
  );
}
