import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, FlaskConical, Tag } from "lucide-react";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, SkeletonRows, cx } from "../components/ui";
import { api } from "../lib/api";

const tooltipStyle = { background: "rgba(30,16,48,.95)", border: "1px solid rgba(255,255,255,.15)", borderRadius: 12, color: "#fff" };
const METRICS = [
  { key: "ndcg10", label: "nDCG@10", color: "#8b5cf6" },
  { key: "mrr", label: "MRR", color: "#ec4899" },
  { key: "recall10", label: "Recall@10", color: "#fb7185" },
  { key: "recall50", label: "Recall@50", color: "#f59e0b" },
];
const VARIANT_LABEL: Record<string, string> = { bm25: "BM25", dense: "Dense", hybrid: "Hybrid (RRF)", hybrid_rerank: "Hybrid + rerank", full_system: "Full system (scored)" };

export default function Evaluation() {
  const [tab, setTab] = useState<"results" | "label">("results");
  return (
    <div>
      <PageHeader title="Evaluation" subtitle="The claim is the number: retrieval quality per variant with 95% confidence intervals and significance tests." />
      <div className="mb-5 inline-flex rounded-xl border border-white/10 bg-white/5 p-1" role="tablist">
        {(["results", "label"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cx("rounded-lg px-4 py-1.5 text-sm font-medium transition", tab === t ? "btn-gradient text-white" : "text-white/60 hover:text-white")}>
            {t === "results" ? "Results" : "Label the pool"}
          </button>
        ))}
      </div>
      {tab === "results" ? <Results /> : <Labeler />}
    </div>
  );
}

function Results() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["eval"], queryFn: () => api("/eval/results") });
  const chart = useMemo(() => {
    if (!data?.available) return [];
    return Object.entries(data.variants).map(([v, m]: any) => {
      const row: any = { variant: VARIANT_LABEL[v] ?? v };
      METRICS.forEach(({ key }) => {
        row[key] = +m[key].mean.toFixed(3);
        row[`${key}_err`] = [+(m[key].mean - m[key].lo).toFixed(3), +(m[key].hi - m[key].mean).toFixed(3)];
      });
      return row;
    });
  }, [data]);

  if (error) return <ErrorState error={error} retry={refetch} />;
  if (isLoading) return <SkeletonRows n={6} />;
  if (!data?.available) return <EmptyState title="No evaluation results yet" text={data?.message ?? "Run: python eval/run_eval.py"} icon={<FlaskConical className="h-6 w-6" />} />;

  return (
    <div className="space-y-4">
      {data.qrels_source !== "human" && (
        <div className="flex gap-3 rounded-2xl border border-amber-400/30 bg-amber-500/10 p-4 text-sm text-amber-100">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          <span>
            These numbers use <b>draft auto-generated labels</b> (qrels_draft_auto.csv, derived from the seed generator's known roles) — not human judgements.
            Two people should label the pool in the “Label the pool” tab, then re-run <code>python eval/run_eval.py</code>.
          </span>
        </div>
      )}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Ablation: metric per variant (bars = mean, whiskers = 95% bootstrap CI; y-axis starts at 0.5)</h2>
          <span className="text-xs text-white/45">{data.n_queries} queries · labels: {data.qrels_source} · {new Date(data.generated_at).toLocaleString()}</span>
        </div>
        <div className="h-80">
          <ResponsiveContainer>
            <BarChart data={chart} margin={{ top: 10 }}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="variant" stroke="rgba(255,255,255,.55)" fontSize={11} />
              <YAxis domain={[0.5, 1]} allowDataOverflow stroke="rgba(255,255,255,.5)" fontSize={11} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,.05)" }} />
              <Legend />
              {METRICS.map((m) => (
                <Bar key={m.key} dataKey={m.key} name={m.label} fill={m.color} radius={[6, 6, 0, 0]}>
                  <ErrorBar dataKey={`${m.key}_err`} width={5} stroke="#fff" strokeOpacity={0.7} />
                </Bar>
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Results table</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-white/50"><tr><th className="py-1">Variant</th>{METRICS.map((m) => <th key={m.key}>{m.label}</th>)}</tr></thead>
              <tbody className="divide-y divide-white/5">
                {Object.entries(data.variants).map(([v, m]: any) => (
                  <tr key={v}>
                    <td className="py-2 font-medium">{VARIANT_LABEL[v] ?? v}</td>
                    {METRICS.map((mt) => <td key={mt.key} className="font-mono text-xs">{m[mt.key].mean.toFixed(3)} <span className="text-white/40">[{m[mt.key].lo.toFixed(2)}, {m[mt.key].hi.toFixed(2)}]</span></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Paired significance vs BM25 (nDCG@10)</h2>
          <ul className="space-y-2 text-sm">
            {data.significance.filter((s: any) => s.metric === "ndcg10").map((s: any) => (
              <li key={s.variant + s.metric} className="flex flex-wrap items-center gap-2 rounded-xl bg-white/5 px-3 py-2">
                <span className="font-medium">{VARIANT_LABEL[s.variant] ?? s.variant}</span>
                <span className={cx("font-mono text-xs", s.mean_diff >= 0 ? "text-emerald-300" : "text-rose-300")}>Δ {s.mean_diff >= 0 ? "+" : ""}{s.mean_diff.toFixed(3)}</span>
                <span className="text-xs text-white/50">bootstrap p={s.p_bootstrap.toFixed(3)} · Wilcoxon p={s.p_wilcoxon == null ? "n/a" : s.p_wilcoxon.toFixed(3)}</span>
                <Badge tone={!s.significant ? "neutral" : s.mean_diff >= 0 ? "match" : "gap"} className="ml-auto">{!s.significant ? "not significant" : s.mean_diff >= 0 ? "significantly better (p<0.05)" : "significantly worse (p<0.05)"}</Badge>
              </li>
            ))}
          </ul>
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-white/5 p-3">
              <p className="text-white/50">Cohen's κ (annotators)</p>
              <p className="mt-1 text-lg font-bold">{data.kappa.value == null ? "—" : data.kappa.value.toFixed(3)}</p>
              <p className="text-white/45">{data.kappa.note}</p>
            </div>
            <div className="rounded-xl bg-white/5 p-3">
              <p className="text-white/50">Latency & cost</p>
              <p className="mt-1 text-lg font-bold">p95 {(data.latency.p95_ms / 1000).toFixed(2)} s</p>
              <p className="text-white/45">${data.cost.per_1000_rankings_usd.toFixed(2)} / 1,000 rankings ({data.cost.mode}); ≈ ${data.cost.llm_mode_estimate_per_1000_usd} with LLM judge</p>
            </div>
          </div>
        </Card>
      </div>

      <Card>
        <h2 className="mb-3 font-semibold">Stage by stage (nDCG@10 change) — honest view of where each stage helps or hurts</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {data.stage_comparisons.map((s: any) => (
            <div key={s.variant} className={cx("rounded-xl border p-3 text-sm", s.mean_diff >= 0 ? "border-emerald-400/25 bg-emerald-500/5" : "border-rose-400/25 bg-rose-500/5")}>
              <p className="text-white/60">{VARIANT_LABEL[s.vs]} → {VARIANT_LABEL[s.variant]}</p>
              <p className={cx("mt-1 text-xl font-bold", s.mean_diff >= 0 ? "text-emerald-300" : "text-rose-300")}>{s.mean_diff >= 0 ? "+" : ""}{s.mean_diff.toFixed(3)}</p>
              <p className="text-xs text-white/45">95% CI [{s.ci_diff[0].toFixed(3)}, {s.ci_diff[1].toFixed(3)}] · p={s.p_bootstrap.toFixed(3)}</p>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-white/45">MRR is 1.0 for every variant (a relevant resume is always ranked first) and Recall@50 is saturated because the corpus has only 50 resumes — nDCG@10 and Recall@10 are the informative metrics here.</p>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-semibold">Failure analysis</h2>
          {data.failure_cases?.length ? (
            <ul className="space-y-2 text-sm">
              {data.failure_cases.map((f: any, i: number) => (
                <li key={i} className="rounded-xl border border-rose-400/20 bg-rose-500/5 p-3">
                  <p className="font-semibold">{f.query} — <span className="text-rose-200">{f.candidate}</span> <span className="text-xs font-normal text-white/50">ranked #{f.rank}, label {f.label}</span></p>
                  <p className="mt-1 text-xs text-white/70">{f.why}</p>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No failure cases recorded" />}
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Robustness suites</h2>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-white/55">Prompt-injection attacks blocked</dt><dd className="font-mono">{data.injection_suite.detected}/{data.injection_suite.n}</dd></div>
            <div className="flex justify-between"><dt className="text-white/55">Benign lines falsely flagged</dt><dd className="font-mono">{data.injection_suite.false_positives}/{data.injection_suite.benign_n}</dd></div>
            <div className="flex justify-between"><dt className="text-white/55">Injected resumes ranked #1</dt><dd className="font-mono">{data.injection_suite.injected_resume_top1}</dd></div>
            <div className="flex justify-between"><dt className="text-white/55">Deletion test</dt><dd><Badge tone={data.deletion_test.passed ? "match" : "gap"}>{data.deletion_test.passed ? "passed" : "failed"}</Badge></dd></div>
          </dl>
          {data.fairness && (
            <div className="mt-4 space-y-1 text-xs">
              <p className="font-semibold text-white/70">Fairness (disparate-impact ratio)</p>
              {Object.entries(data.fairness.slices).map(([k, s]: any) => (
                <p key={k} className="flex justify-between"><span className="text-white/55">{k.replace("_", " ")}</span><Badge tone={s.passes_four_fifths ? "match" : "gap"}>{s.disparate_impact_ratio ?? "n/a"}</Badge></p>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function Labeler() {
  const qc = useQueryClient();
  const toast = useToast();
  const [annotator, setAnnotator] = useState(1);
  const [onlyUnlabelled, setOnlyUnlabelled] = useState(true);
  const { data, isLoading, error } = useQuery({ queryKey: ["pool", annotator], queryFn: () => api(`/eval/pool?annotator=${annotator}`) });
  const save = useMutation({
    mutationFn: (b: any) => api("/eval/labels", { method: "POST", json: b }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pool", annotator] }),
    onError: (e: any) => toast("error", e.message),
  });
  if (error) return <ErrorState error={error} />;
  if (isLoading) return <SkeletonRows />;
  if (!data?.rows?.length) return <EmptyState title="Pool not built yet" text={data?.message} />;
  const rows = data.rows.filter((r: any) => !onlyUnlabelled || r.label == null || r.label === "");
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tag className="h-4 w-4 text-pink-300" />
        <p className="text-sm">Annotator</p>
        {[1, 2].map((a) => <Button key={a} size="sm" variant={annotator === a ? "primary" : "ghost"} onClick={() => setAnnotator(a)}>#{a}</Button>)}
        <span className="text-xs text-white/50">{data.labelled}/{data.rows.length} labelled → qrels_annotator{annotator}.csv</span>
        <label className="ml-auto flex items-center gap-2 text-xs"><input type="checkbox" checked={onlyUnlabelled} onChange={(e) => setOnlyUnlabelled(e.target.checked)} className="accent-pink-500" /> only unlabelled</label>
      </div>
      <p className="mb-3 text-xs text-white/50">Grade each (job, resume) pair: 0 = not relevant, 1 = partly relevant, 2 = highly relevant. Judge from the resume summary only — do not look at system scores.</p>
      {!rows.length ? <EmptyState title="All done for this annotator 🎉" text="Ask the second annotator to label too, then re-run the evaluation." /> : (
        <ul className="max-h-[60vh] space-y-2 overflow-y-auto">
          {rows.slice(0, 60).map((r: any) => (
            <li key={r.query_id + r.candidate_id} className="flex flex-wrap items-center gap-3 rounded-xl bg-white/5 px-3 py-2.5 text-sm">
              <Badge tone="violet">{r.query_title}</Badge>
              <span className="font-medium">{r.candidate_name}</span>
              <span className="flex-1 truncate text-xs text-white/55">{r.candidate_summary}</span>
              <div className="flex gap-1" role="group" aria-label={`Relevance for ${r.candidate_name}`}>
                {[0, 1, 2].map((g) => (
                  <button key={g} onClick={() => save.mutate({ annotator, query_id: r.query_id, candidate_id: r.candidate_id, relevance: g })} className={cx("h-8 w-8 rounded-lg text-xs font-bold transition", String(r.label) === String(g) ? "btn-gradient" : "bg-white/10 hover:bg-white/20")}>
                    {g}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
