import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import {
  Activity, AlertTriangle, CheckCircle2, ChevronRight, Filter, GitCompare, Loader2, Play, RotateCcw, Save, ShieldCheck, SlidersHorizontal, Sparkles, XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useToast } from "../components/Toast";
import {
  Badge, Button, Card, Drawer, EmptyState, ErrorState, Input, MiniBar, Modal, PageHeader, ScoreRing, Skeleton, SkeletonRows, cx, fmtDate, useDebounced,
} from "../components/ui";
import { api, openAuthedFile, SUBSCORE_COLORS, SUBSCORE_LABELS } from "../lib/api";

const STATES = ["PLAN", "EXTRACT_JD", "RETRIEVE", "RERANK", "SCORE", "CRITIC_CHECK", "COMPLIANCE_CHECK", "EXPLAIN", "AWAIT_HUMAN", "DONE"];
const STATE_LABEL: Record<string, string> = {
  PLAN: "Plan", EXTRACT_JD: "Extract JD", RETRIEVE: "Retrieve", RERANK: "Rerank", SCORE: "Score", CRITIC_CHECK: "Critic",
  COMPLIANCE_CHECK: "Compliance", EXPLAIN: "Explain", AWAIT_HUMAN: "Human review", DONE: "Done",
};

export default function Ranking() {
  const [params, setParams] = useSearchParams();
  const qc = useQueryClient();
  const toast = useToast();
  const { data: jobs, isLoading: jobsLoading, error: jobsError } = useQuery({ queryKey: ["jobs"], queryFn: () => api<any[]>("/jobs") });
  const jobId = Number(params.get("job")) || jobs?.[0]?.id;
  const [runId, setRunId] = useState<string | null>(null);
  const [filters, setFilters] = useState({ min_years: "", location: "", required_skill: "" });
  const [showFilters, setShowFilters] = useState(false);

  // latest run for the selected job
  const { data: runs } = useQuery({
    queryKey: ["runs", jobId],
    queryFn: () => api<any[]>(`/rankings?job_id=${jobId}&limit=1`),
    enabled: !!jobId,
  });
  useEffect(() => {
    setRunId(runs?.[0]?.id ?? null);
  }, [runs, jobId]);

  const { data: run, error: runError } = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api(`/rankings/${runId}`),
    enabled: !!runId,
    refetchInterval: (q) => (q.state.data && ["queued", "running"].includes((q.state.data as any).status) ? 700 : false),
  });

  const start = useMutation({
    mutationFn: () => {
      const f: any = {};
      if (filters.min_years) f.min_years = Number(filters.min_years);
      if (filters.location) f.location = filters.location;
      if (filters.required_skill) f.required_skill = filters.required_skill;
      return api("/rankings", { method: "POST", json: { job_id: jobId, filters: f } });
    },
    onSuccess: (r: any) => {
      setRunId(r.job_id);
      toast("info", "Ranking started — agents are working");
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: any) => toast("error", e.message),
  });

  const running = run && ["queued", "running"].includes(run.status);

  if (jobsError) return <ErrorState error={jobsError} />;
  return (
    <div>
      <PageHeader
        title="Ranking & shortlist"
        subtitle="Six agents plan, retrieve, rerank, score, verify and explain. You make the final call."
        actions={
          <>
            <Button variant="ghost" onClick={() => setShowFilters((v) => !v)} aria-expanded={showFilters}><Filter className="h-4 w-4" /> Filters</Button>
            <Button onClick={() => start.mutate()} loading={start.isPending || !!running} disabled={!jobId}><Play className="h-4 w-4" /> {running ? "Running…" : "Run ranking"}</Button>
          </>
        }
      />
      {jobsLoading ? <Skeleton className="h-12" /> : !jobs?.length ? (
        <EmptyState title="No jobs to rank for" text="Create a job description first." action={<Link to="/jobs"><Button>Create job</Button></Link>} />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Select job">
            {jobs.map((j) => (
              <button
                key={j.id}
                role="tab"
                aria-selected={j.id === jobId}
                onClick={() => setParams({ job: String(j.id) })}
                className={cx("rounded-full border px-3.5 py-1.5 text-xs font-medium transition", j.id === jobId ? "border-pink-400/50 bg-gradient-to-r from-violet-500/40 to-pink-500/30 text-white" : "border-white/15 bg-white/5 text-white/65 hover:bg-white/10")}
              >
                {j.title}
              </button>
            ))}
          </div>
          <AnimatePresence>
            {showFilters && (
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                <Card className="mb-4 grid gap-3 sm:grid-cols-3">
                  <Input label="Min. years of experience" type="number" min={0} value={filters.min_years} onChange={(e) => setFilters({ ...filters, min_years: e.target.value })} />
                  <Input label="Location contains" value={filters.location} onChange={(e) => setFilters({ ...filters, location: e.target.value })} placeholder="e.g. Lahore" />
                  <Input label="Required skill" value={filters.required_skill} onChange={(e) => setFilters({ ...filters, required_skill: e.target.value })} placeholder="e.g. Python" />
                </Card>
              </motion.div>
            )}
          </AnimatePresence>
          {run && <AgentStepper run={run} />}
          {runError ? <ErrorState error={runError} /> : !runId ? (
            <EmptyState title="No ranking for this job yet" text="Press “Run ranking” — you'll watch each agent work in real time." icon={<Sparkles className="h-6 w-6" />} action={<Button onClick={() => start.mutate()} loading={start.isPending}>Run ranking</Button>} />
          ) : !run || running ? (
            <Card className="mt-4"><SkeletonRows n={6} /></Card>
          ) : run.status === "failed" ? (
            <ErrorState error={new Error(run.error ?? "Ranking failed")} retry={() => start.mutate()} />
          ) : (
            <Results run={run} />
          )}
        </>
      )}
    </div>
  );
}

function AgentStepper({ run }: { run: any }) {
  const history: string[] = run.state_history ?? [];
  const loops = history.filter((s) => s === "RETRIEVE").length - 1;
  const current = run.state;
  const idx = STATES.indexOf(current);
  return (
    <Card className="mb-4 overflow-x-auto">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold"><Activity className="h-4 w-4 text-pink-300" /> Agent state machine</p>
        <div className="flex flex-wrap items-center gap-2 text-xs text-white/55">
          {loops > 0 && <Badge tone="amber">critic sent back to RETRIEVE ×{loops}</Badge>}
          {run.index_version && <Badge>index {run.index_version}</Badge>}
          <span>{run.steps} steps · {(run.total_latency_ms / 1000).toFixed(1)}s</span>
          <Link to={`/traces?run=${run.id}`} className="font-semibold text-pink-300 hover:text-pink-200">View trace →</Link>
        </div>
      </div>
      <ol className="flex min-w-[760px] items-center" aria-label="Agent progress">
        {STATES.map((s, i) => {
          const done = run.status === "failed" ? history.includes(s) && s !== current : i < idx || current === "DONE";
          const active = s === current && current !== "DONE";
          const failed = run.status === "failed" && s === history[history.length - 2];
          return (
            <li key={s} className="flex flex-1 items-center last:flex-none" aria-current={active ? "step" : undefined}>
              <div className="flex flex-col items-center gap-1.5">
                <motion.div
                  className={cx(
                    "grid h-8 w-8 place-items-center rounded-full border text-[11px] font-bold",
                    done && "border-emerald-400/50 bg-emerald-500/20 text-emerald-200",
                    active && "on-solid border-pink-400 bg-gradient-to-br from-violet-500 to-pink-500",
                    failed && "border-rose-400 bg-rose-500/30",
                    !done && !active && !failed && "border-white/15 bg-white/5 text-white/40",
                  )}
                  animate={active ? { boxShadow: ["0 0 0 0 rgba(247,147,30,.6)", "0 0 0 10px rgba(247,147,30,0)"] } : {}}
                  transition={{ repeat: Infinity, duration: 1.4 }}
                >
                  {done ? <CheckCircle2 className="h-4 w-4" /> : active && run.status === "running" ? <Loader2 className="h-4 w-4 animate-spin" /> : i + 1}
                </motion.div>
                <span className={cx("whitespace-nowrap text-[10px]", active ? "font-semibold text-pink-200" : "text-white/50")}>{STATE_LABEL[s]}</span>
              </div>
              {i < STATES.length - 1 && (
                <div className="mx-1 mb-5 h-0.5 flex-1 overflow-hidden rounded bg-white/10">
                  <motion.div className="h-full bg-gradient-to-r from-violet-500 to-pink-500" initial={{ width: 0 }} animate={{ width: done || i < idx ? "100%" : "0%" }} transition={{ duration: 0.4 }} />
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function Results({ run }: { run: any }) {
  const qc = useQueryClient();
  const toast = useToast();
  const result = run.result;
  const [weights, setWeights] = useState<Record<string, number>>(result.weights);
  const dw = useDebounced(weights, 200);
  const [cands, setCands] = useState<any[]>(result.candidates);
  const [onlyPass, setOnlyPass] = useState(false);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [explain, setExplain] = useState<any | null>(null);
  const [compareOpen, setCompareOpen] = useState(false);
  const [approveOpen, setApproveOpen] = useState(false);
  const first = useRef(true);

  useEffect(() => {
    setWeights(result.weights);
    setCands(result.candidates);
    first.current = true;
  }, [run.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (first.current) { first.current = false; return; }
    api(`/rankings/${run.id}/rerank`, { method: "POST", json: { weights: dw } }).then((r: any) => setCands(r.candidates)).catch((e) => toast("error", e.message));
  }, [dw]); // eslint-disable-line react-hooks/exhaustive-deps

  const saveDefault = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", json: { weights } }),
    onSuccess: () => { toast("success", "Saved as default weights"); qc.invalidateQueries({ queryKey: ["settings"] }); },
  });

  const shown = useMemo(
    () => cands.filter((c) => (!onlyPass || c.must_have_pass) && (!q || c.name.toLowerCase().includes(q.toLowerCase()))),
    [cands, onlyPass, q],
  );
  const total = Object.values(weights).reduce((a, b) => a + b, 0) || 1;
  const toggle = (id: number) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s.slice(-1), id]));

  return (
    <div className="grid gap-4 xl:grid-cols-4">
      <div className="space-y-4 xl:col-span-1">
        <Card>
          <p className="mb-3 flex items-center gap-2 text-sm font-semibold"><SlidersHorizontal className="h-4 w-4 text-pink-300" /> Scoring weights</p>
          <div className="space-y-3.5">
            {Object.keys(SUBSCORE_LABELS).map((k) => (
              <label key={k} className="block">
                <span className="mb-1 flex justify-between text-xs">
                  <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: SUBSCORE_COLORS[k] }} />{SUBSCORE_LABELS[k]}</span>
                  <span className="font-mono text-white/60">{Math.round(((weights[k] ?? 0) / total) * 100)}%</span>
                </span>
                <input type="range" min={0} max={1} step={0.01} value={weights[k] ?? 0} onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })} className="w-full" aria-label={`${SUBSCORE_LABELS[k]} weight`} />
              </label>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-white/45">Moving a slider re-ranks live from the stored subscores — no models are re-run.</p>
          <div className="mt-3 flex gap-2">
            <Button size="sm" variant="ghost" onClick={() => setWeights(result.weights)}><RotateCcw className="h-3.5 w-3.5" /> Reset</Button>
            <Button size="sm" variant="ghost" onClick={() => saveDefault.mutate()} loading={saveDefault.isPending}><Save className="h-3.5 w-3.5" /> Save default</Button>
          </div>
        </Card>
        <Card>
          <p className="mb-2 text-sm font-semibold">Run summary</p>
          <dl className="space-y-1.5 text-xs">
            <Row k="Judge" v={<Badge tone={result.judge_mode === "llm" ? "pink" : "amber"}>{result.judge_mode}</Badge>} />
            {result.llm_error && <Row k="LLM fallback" v={<span className="text-amber-200">{result.llm_error}</span>} />}
            <Row k="Must-haves" v={(result.jd?.must_have ?? []).join(", ") || "—"} />
            <Row k="Min years" v={result.jd?.min_years} />
            <Row k="Critic" v={result.critic?.decision} />
            <Row k="Unverified claims" v={result.critic?.unverified_claims?.length ?? 0} />
            <Row k="Protected attrs masked" v={`${result.compliance?.candidates_with_protected_attributes ?? 0} candidates`} />
            <Row k="Injections neutralised" v={result.compliance?.injection_attempts_neutralised ?? 0} />
            <Row k="Created" v={fmtDate(run.created_at)} />
          </dl>
          {run.state === "AWAIT_HUMAN" ? (
            <Button className="mt-4 w-full" onClick={() => setApproveOpen(true)}><ShieldCheck className="h-4 w-4" /> Approve shortlist</Button>
          ) : (
            <p className="mt-4 flex items-center gap-2 rounded-xl bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200"><CheckCircle2 className="h-4 w-4" /> Reviewed by a human</p>
          )}
        </Card>
      </div>

      <Card className="xl:col-span-3">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">Ranked candidates <span className="text-white/45">({shown.length})</span></h2>
          <label className="ml-auto flex items-center gap-2 text-xs text-white/70">
            <input type="checkbox" checked={onlyPass} onChange={(e) => setOnlyPass(e.target.checked)} className="accent-pink-500" /> Meets all must-haves
          </label>
          <div className="w-48"><Input placeholder="Filter by name…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter candidates by name" /></div>
          <Button size="sm" variant="ghost" disabled={selected.length !== 2} onClick={() => setCompareOpen(true)}><GitCompare className="h-3.5 w-3.5" /> Compare ({selected.length}/2)</Button>
        </div>
        {!shown.length ? <EmptyState title="No candidates match" text="Relax the filters or the must-have toggle." /> : (
          <LayoutGroup>
            <ul className="space-y-2">
              {shown.map((c) => (
                <motion.li
                  layout
                  key={c.candidate_id}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ layout: { type: "spring", stiffness: 300, damping: 30 } }}
                  className={cx("group grid grid-cols-[auto_auto_1fr_auto] items-center gap-4 rounded-2xl border border-white/10 bg-white/[0.04] p-3 transition hover:border-pink-400/30 hover:bg-white/[0.08] md:grid-cols-[auto_auto_minmax(0,1.3fr)_minmax(0,1fr)_auto]", selected.includes(c.candidate_id) && "border-pink-400/50 bg-pink-500/10")}
                >
                  <input type="checkbox" checked={selected.includes(c.candidate_id)} onChange={() => toggle(c.candidate_id)} aria-label={`Select ${c.name} for comparison`} className="accent-pink-500" />
                  <div className="flex items-center gap-3">
                    <span className="w-6 text-center text-sm font-bold text-white/50">#{c.rank}</span>
                    <ScoreRing score={c.final_score} />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{c.name}</p>
                    <p className="truncate text-xs text-white/50">{c.titles?.[0] ?? "—"} · {c.years_experience} yrs{c.location ? ` · ${c.location}` : ""}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {c.must_have_pass ? <Badge tone="match">all must-haves</Badge> : c.gaps.slice(0, 3).map((g: string) => <Badge key={g} tone="gap">no {g}</Badge>)}
                      {c.used_ocr && <Badge tone="amber">OCR</Badge>}
                      {c.compliance_flags?.length > 0 && <Badge tone="pink" title="Protected attributes masked, not scored">masked</Badge>}
                      {c.injection_flags > 0 && <Badge tone="gap">injection removed</Badge>}
                    </div>
                  </div>
                  <div className="hidden grid-cols-3 gap-x-3 gap-y-1.5 md:grid">
                    {Object.keys(SUBSCORE_LABELS).map((k) => (
                      <div key={k}>
                        <p className="truncate text-[9px] uppercase tracking-wide text-white/40">{SUBSCORE_LABELS[k].split(" ")[0]}</p>
                        <MiniBar value={c.subscores[k]} color={SUBSCORE_COLORS[k]} label={SUBSCORE_LABELS[k]} />
                      </div>
                    ))}
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => setExplain(c)} aria-label={`Explain ranking of ${c.name}`}>Why <ChevronRight className="h-3.5 w-3.5" /></Button>
                </motion.li>
              ))}
            </ul>
          </LayoutGroup>
        )}
      </Card>
      <ExplanationDrawer cand={explain} onClose={() => setExplain(null)} />
      <CompareModal open={compareOpen} onClose={() => setCompareOpen(false)} runId={run.id} ids={selected} />
      <ApproveModal open={approveOpen} onClose={() => setApproveOpen(false)} runId={run.id} />
    </div>
  );
}

function Row({ k, v }: { k: string; v: any }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-white/50">{k}</dt>
      <dd className="text-right text-white/85">{v}</dd>
    </div>
  );
}

function ApproveModal({ open, onClose, runId }: { open: boolean; onClose: () => void; runId: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("Reviewed evidence for the top candidates; shortlist accepted for screening.");
  const m = useMutation({
    mutationFn: () => api(`/rankings/${runId}/approve`, { method: "POST", json: { note } }),
    onSuccess: () => { toast("success", "Shortlist approved and logged"); qc.invalidateQueries({ queryKey: ["run", runId] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); onClose(); },
    onError: (e: any) => toast("error", e.message),
  });
  return (
    <Modal open={open} onClose={onClose} title="Approve recommended shortlist">
      <p className="mb-3 text-sm text-white/65">The system only recommends. Your approval is recorded with your name, time and note. Individual reject/offer decisions happen in the Pipeline.</p>
      <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} aria-label="Approval note" className="w-full rounded-xl border border-white/15 bg-white/5 p-3 text-sm outline-none focus:border-pink-400/60" />
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button onClick={() => m.mutate()} loading={m.isPending} disabled={note.trim().length < 3}>Approve</Button>
      </div>
    </Modal>
  );
}

function CompareModal({ open, onClose, runId, ids }: { open: boolean; onClose: () => void; runId: string; ids: number[] }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["compare", runId, ids],
    queryFn: () => api(`/rankings/${runId}/compare?a=${ids[0]}&b=${ids[1]}`),
    enabled: open && ids.length === 2,
  });
  const [a, b] = data ? (data.a.rank <= data.b.rank ? [data.a, data.b] : [data.b, data.a]) : [null, null];
  return (
    <Modal open={open} onClose={onClose} title="Why does one candidate rank above the other?" wide>
      {error ? <ErrorState error={error} /> : isLoading || !data ? <SkeletonRows n={4} /> : (
        <div className="space-y-5">
          <div className="rounded-xl bg-gradient-to-r from-violet-500/20 to-pink-500/15 p-4 text-sm">{data.summary}</div>
          <div className="grid grid-cols-2 gap-4">
            {[a, b].map((c: any) => (
              <div key={c.candidate_id} className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
                <ScoreRing score={c.final_score} size={56} />
                <div><p className="font-semibold">#{c.rank} {c.name}</p><p className="text-xs text-white/50">{c.titles?.[0]} · {c.years_experience} yrs</p></div>
              </div>
            ))}
          </div>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-white/50"><tr><th className="py-1">Subscore</th><th>Weight</th><th>#{a.rank}</th><th>#{b.rank}</th><th>Weighted diff</th></tr></thead>
            <tbody className="divide-y divide-white/5">
              {data.rows.map((r: any) => {
                const d = a.candidate_id === data.a.candidate_id ? r.weighted_diff : -r.weighted_diff;
                return (
                  <tr key={r.subscore}>
                    <td className="py-2">{SUBSCORE_LABELS[r.subscore]}</td>
                    <td className="font-mono text-white/60">{Math.round(r.weight * 100)}%</td>
                    <td>{a.subscores[r.subscore].toFixed(0)}</td>
                    <td>{b.subscores[r.subscore].toFixed(0)}</td>
                    <td>
                      <div className="flex items-center gap-2">
                        <div className="relative h-2 w-28 rounded bg-white/10">
                          <motion.div className={cx("absolute top-0 h-2 rounded", d >= 0 ? "left-1/2 bg-emerald-400" : "right-1/2 bg-rose-400")} initial={{ width: 0 }} animate={{ width: `${Math.min(50, Math.abs(d) * 2.5)}%` }} />
                          <div className="absolute left-1/2 top-[-2px] h-3 w-px bg-white/40" />
                        </div>
                        <span className={cx("font-mono text-xs", d >= 0 ? "text-emerald-300" : "text-rose-300")}>{d >= 0 ? "+" : ""}{d.toFixed(1)}</span>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="grid gap-3 sm:grid-cols-2 text-xs">
            <div><p className="mb-1 font-semibold text-white/70">Skills only #{a.rank} has</p><div className="flex flex-wrap gap-1">{(a.candidate_id === data.a.candidate_id ? data.skills_only_a : data.skills_only_b).map((s: string) => <Badge key={s} tone="match">{s}</Badge>)}</div></div>
            <div><p className="mb-1 font-semibold text-white/70">Skills only #{b.rank} has</p><div className="flex flex-wrap gap-1">{(a.candidate_id === data.a.candidate_id ? data.skills_only_b : data.skills_only_a).map((s: string) => <Badge key={s} tone="violet">{s}</Badge>)}</div></div>
          </div>
        </div>
      )}
    </Modal>
  );
}

function ExplanationDrawer({ cand, onClose }: { cand: any | null; onClose: () => void }) {
  const [active, setActive] = useState<string | null>(null);
  const { data: detail } = useQuery({ queryKey: ["candidate", cand?.candidate_id], queryFn: () => api(`/candidates/${cand.candidate_id}`), enabled: !!cand });
  const viewerRef = useRef<HTMLDivElement>(null);
  useEffect(() => setActive(null), [cand?.candidate_id]);
  useEffect(() => {
    if (!active) return;
    viewerRef.current?.querySelector(`[data-ev="${active}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [active]);

  if (!cand) return <Drawer open={false} onClose={onClose} title=""><div /></Drawer>;
  const exp = cand.explanation ?? {};
  const evidence: any[] = cand.evidence ?? [];
  const spans = evidence.filter((e) => e.matched && e.char_start != null);

  return (
    <Drawer open={!!cand} onClose={onClose} title={<div className="flex items-center gap-3"><ScoreRing score={cand.final_score} size={44} /><div><p className="font-bold">#{cand.rank} {cand.name}</p><p className="text-xs text-white/50">{cand.titles?.[0]} · {cand.years_experience} yrs</p></div></div>}>
      <div className="space-y-6">
        <section aria-label="Subscores">
          <h3 className="mb-3 text-sm font-semibold">Score breakdown <span className="font-normal text-white/45">(final = Σ weight × subscore)</span></h3>
          <div className="space-y-2.5">
            {Object.keys(SUBSCORE_LABELS).map((k) => (
              <div key={k} className="grid grid-cols-[150px_1fr_110px] items-center gap-3 text-xs">
                <span>{SUBSCORE_LABELS[k]}</span>
                <MiniBar value={cand.subscores[k]} color={SUBSCORE_COLORS[k]} />
                <span className="text-right font-mono text-white/60">{cand.subscores[k].toFixed(0)} × {(cand.weights[k] * 100).toFixed(0)}% = <b className="text-white">{cand.contributions[k].toFixed(1)}</b></span>
              </div>
            ))}
          </div>
        </section>

        <section aria-label="Explanation">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Explanation</h3>
            <Badge tone={exp.judge?.startsWith("rule") ? "amber" : "pink"}><Sparkles className="h-3 w-3" /> {exp.judge}</Badge>
          </div>
          {exp.fallback_reason && <p className="mb-2 flex items-center gap-1.5 text-[11px] text-amber-200/80"><AlertTriangle className="h-3 w-3" /> LLM fallback: {exp.fallback_reason}</p>}
          <ul className="space-y-2">
            {exp.sentences?.map((s: any, i: number) => (
              <li key={i} className="rounded-xl bg-white/5 p-3 text-sm">
                {s.text}{" "}
                {s.evidence_ids.map((id: string) => (
                  <button key={id} onClick={() => setActive(id)} className={cx("ml-1 rounded-md px-1.5 py-0.5 font-mono text-[10px]", active === id ? "on-solid bg-pink-500" : "bg-violet-500/25 text-violet-200 hover:bg-violet-500/40")} aria-label={`Show evidence ${id}`}>
                    {id}
                  </button>
                ))}
              </li>
            ))}
          </ul>
          {exp.dropped_sentences > 0 && <p className="mt-2 text-[11px] text-white/45">{exp.dropped_sentences} LLM sentence(s) dropped because they did not cite real evidence.</p>}
        </section>

        <section aria-label="Evidence by criterion">
          <h3 className="mb-2 text-sm font-semibold">Evidence per criterion</h3>
          <ul className="space-y-1.5">
            {evidence.map((e) => (
              <li key={e.id}>
                <button
                  onClick={() => e.char_start != null && setActive(e.id)}
                  className={cx("flex w-full items-start gap-3 rounded-xl border px-3 py-2 text-left text-xs transition", e.matched ? "border-emerald-400/20 bg-emerald-500/5 hover:bg-emerald-500/10" : "border-rose-400/25 bg-rose-500/5", active === e.id && "ring-2 ring-pink-400")}
                >
                  {e.matched ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />}
                  <span className="flex-1">
                    <span className="font-semibold">{e.criterion}</span> <span className="font-mono text-white/35">{e.id}</span>
                    {e.resume_span_text ? <span className="mt-0.5 block text-white/65">“{e.context ?? e.resume_span_text}”</span> : <span className="mt-0.5 block text-rose-200/80">{e.context ?? "Not found in resume"}</span>}
                    {e.unverified && <span className="block text-amber-200">Critic: claim not found at the cited span — downgraded</span>}
                  </span>
                  {e.page && <Badge>p.{e.page}</Badge>}
                </button>
              </li>
            ))}
          </ul>
          {cand.gaps.length > 0 && <p className="mt-3 rounded-xl bg-rose-500/10 px-3 py-2 text-xs text-rose-200">Must-have gaps: {cand.gaps.join(", ")}</p>}
        </section>

        <section aria-label="Resume with highlighted evidence">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Resume (evidence highlighted)</h3>
            <button onClick={() => openAuthedFile(`/candidates/${cand.candidate_id}/file`)} className="text-xs font-semibold text-pink-300 hover:text-pink-200">Open original file ↗</button>
          </div>
          <div ref={viewerRef} className="max-h-[420px] overflow-y-auto rounded-xl bg-[#6e3b2a]/[0.06] p-4 text-[13px] leading-relaxed">
            {!detail ? <SkeletonRows n={4} /> : <ResumeViewer lines={detail.parsed.lines ?? []} spans={spans} active={active} />}
          </div>
        </section>

        <section aria-label="Models used" className="text-xs">
          <h3 className="mb-2 text-sm font-semibold">Models used</h3>
          <div className="flex flex-wrap gap-1.5">{cand.models_used?.map((m: string) => <Badge key={m} tone="violet">{m}</Badge>)}</div>
          <p className="mt-2 text-white/45">Retrieval: BM25 rank {cand.retrieval?.bm25_rank ?? "—"}, dense rank {cand.retrieval?.dense_rank ?? "—"}, RRF {cand.retrieval?.rrf_score ?? "—"}, reranker logit {cand.retrieval?.reranker_logit ?? "—"}</p>
        </section>
      </div>
    </Drawer>
  );
}

function ResumeViewer({ lines, spans, active }: { lines: any[]; spans: any[]; active: string | null }) {
  let lastPage = 0;
  return (
    <div>
      {lines.map((l, i) => {
        const pageBreak = l.page !== lastPage;
        lastPage = l.page;
        const hits = spans.filter((s) => s.char_start < l.char_end && s.char_end > l.char_start).sort((a, b) => a.char_start - b.char_start);
        const parts: any[] = [];
        let pos = l.char_start;
        hits.forEach((s) => {
          const st = Math.max(s.char_start, pos);
          const en = Math.min(s.char_end, l.char_end);
          if (st < pos || st >= en) return;
          if (st > pos) parts.push(l.text.slice(pos - l.char_start, st - l.char_start));
          parts.push(
            <mark key={s.id + st} data-ev={s.id} className={cx("ev", active === s.id && "ev-active")} title={`${s.id}: ${s.criterion}`}>
              {l.text.slice(st - l.char_start, en - l.char_start)}
            </mark>,
          );
          pos = en;
        });
        if (pos < l.char_end) parts.push(l.text.slice(pos - l.char_start));
        return (
          <div key={i}>
            {pageBreak && <div className="my-2 flex items-center gap-2 text-[10px] uppercase tracking-widest text-white/30"><span className="h-px flex-1 bg-white/10" />page {l.page}<span className="h-px flex-1 bg-white/10" /></div>}
            <p className={cx(l.section !== lines[i - 1]?.section && i > 0 && "mt-2", /^[A-Z][A-Za-z &]+$/.test(l.text) && l.text.length < 30 ? "font-bold text-pink-200" : "text-white/80")}>{parts}</p>
          </div>
        );
      })}
    </div>
  );
}
