import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Activity, AlertCircle, Bot, Clock, Coins, Cpu, User, Wrench } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { Badge, Card, EmptyState, ErrorState, PageHeader, SkeletonRows, cx, fmtDate } from "../components/ui";
import { api } from "../lib/api";

export default function Traces() {
  const [params, setParams] = useSearchParams();
  const { data: runs, isLoading, error } = useQuery({ queryKey: ["runs-all"], queryFn: () => api<any[]>("/rankings?limit=30"), refetchInterval: 5000 });
  const { data: jobs } = useQuery({ queryKey: ["jobs"], queryFn: () => api<any[]>("/jobs") });
  const runId = params.get("run") ?? runs?.[0]?.id;
  const { data: trace, isLoading: tl, error: te } = useQuery({
    queryKey: ["trace", runId],
    queryFn: () => api(`/rankings/${runId}/trace`),
    enabled: !!runId,
    refetchInterval: (q) => (q.state.data && ["queued", "running"].includes((q.state.data as any).run.status) ? 800 : false),
  });
  const jobTitle = (id: number) => jobs?.find((j) => j.id === id)?.title ?? `Job ${id}`;
  const maxLat = Math.max(1, ...(trace?.steps ?? []).map((s: any) => s.latency_ms));

  if (error) return <ErrorState error={error} />;
  return (
    <div>
      <PageHeader title="Agent traces" subtitle="Every step: which agent, which tool, which model, how long, how many tokens, what it cost." />
      {isLoading ? <SkeletonRows /> : !runs?.length ? (
        <EmptyState title="No runs yet" text="Run a ranking and its full trace will appear here." icon={<Activity className="h-6 w-6" />} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-4">
          <Card className="max-h-[75vh] overflow-y-auto p-3 lg:col-span-1">
            <ul className="space-y-1.5" aria-label="Ranking runs">
              {runs.map((r) => (
                <li key={r.id}>
                  <button onClick={() => setParams({ run: r.id })} aria-pressed={r.id === runId} className={cx("w-full rounded-xl px-3 py-2.5 text-left text-xs transition", r.id === runId ? "bg-gradient-to-r from-violet-500/30 to-pink-500/20" : "hover:bg-white/5")}>
                    <p className="truncate text-sm font-semibold">{jobTitle(r.job)}</p>
                    <p className="mt-0.5 flex items-center gap-2 text-white/50">
                      <Badge tone={r.status === "failed" ? "gap" : r.status === "done" ? "match" : r.status === "awaiting_human" ? "amber" : "violet"}>{r.status}</Badge>
                      {fmtDate(r.created_at)}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <div className="lg:col-span-3">
            {te ? <ErrorState error={te} /> : tl || !trace ? <SkeletonRows n={8} /> : (
              <>
                <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
                  {[
                    [Activity, "Steps", trace.steps.length],
                    [Clock, "Total latency", `${(trace.run.total_latency_ms / 1000).toFixed(2)} s`],
                    [Coins, "Cost", `$${trace.run.total_cost_usd.toFixed(5)}`],
                    [Cpu, "Index version", trace.run.index_version ?? "—"],
                  ].map(([Icon, k, v]: any) => (
                    <Card key={k} className="p-4">
                      <Icon className="h-4 w-4 text-pink-300" />
                      <p className="mt-2 truncate text-lg font-bold">{v}</p>
                      <p className="text-xs text-white/50">{k}</p>
                    </Card>
                  ))}
                </div>
                <ol className="relative space-y-3 border-l border-white/10 pl-6" aria-label="Trace timeline">
                  {trace.steps.map((s: any, i: number) => (
                    <motion.li key={s.step_no} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.04 }} className="relative">
                      <span className={cx("absolute -left-[33px] top-3 grid h-5 w-5 place-items-center rounded-full border", s.status === "error" ? "border-rose-400 bg-rose-500/40" : s.agent === "Human" ? "border-emerald-400 bg-emerald-500/40" : "border-pink-400/60 bg-gradient-to-br from-violet-500 to-pink-500")}>
                        {s.status === "error" ? <AlertCircle className="h-3 w-3" /> : s.agent === "Human" ? <User className="h-3 w-3" /> : <Bot className="h-3 w-3" />}
                      </span>
                      <Card className="p-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs text-white/40">#{s.step_no}</span>
                          <Badge tone="violet">{s.state}</Badge>
                          <span className="font-semibold">{s.agent}</span>
                          {s.tool && <Badge><Wrench className="h-3 w-3" /> {s.tool}</Badge>}
                          {s.model_id && <Badge tone="pink">{s.model_id}</Badge>}
                          <span className="ml-auto text-xs text-white/45">{fmtDate(s.timestamp)}</span>
                        </div>
                        <div className="mt-3 grid gap-2 text-xs md:grid-cols-2">
                          <p className="rounded-lg bg-[#6e3b2a]/[0.06] p-2.5"><span className="mb-0.5 block text-[10px] uppercase tracking-wide text-white/40">Input</span>{s.input_summary || "—"}</p>
                          <p className="rounded-lg bg-[#6e3b2a]/[0.06] p-2.5"><span className="mb-0.5 block text-[10px] uppercase tracking-wide text-white/40">Output</span>{s.output_summary || "—"}</p>
                        </div>
                        <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-white/55">
                          <span className="flex items-center gap-1"><Clock className="h-3 w-3" /> {s.latency_ms.toFixed(1)} ms</span>
                          <span>tokens: {s.tokens}</span>
                          <span>cost: ${s.cost_usd.toFixed(5)}</span>
                          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10" aria-hidden>
                            <motion.div className="h-full bg-gradient-to-r from-violet-500 to-amber-400" initial={{ width: 0 }} animate={{ width: `${(s.latency_ms / maxLat) * 100}%` }} />
                          </div>
                        </div>
                      </Card>
                    </motion.li>
                  ))}
                </ol>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
