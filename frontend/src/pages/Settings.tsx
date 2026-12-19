import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, KeyRound, Sparkles, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, ErrorState, Input, PageHeader, SkeletonRows, cx } from "../components/ui";
import { api, SUBSCORE_COLORS, SUBSCORE_LABELS } from "../lib/api";

export default function Settings() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["settings"], queryFn: () => api("/settings") });
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [model, setModel] = useState("");
  const [testResult, setTestResult] = useState<any>(null);
  useEffect(() => {
    if (data) { setWeights(data.weights); setModel(data.openrouter_model); }
  }, [data]);

  const save = useMutation({
    mutationFn: (body: any) => api("/settings", { method: "PUT", json: body }),
    onSuccess: () => { toast("success", "Settings saved"); qc.invalidateQueries({ queryKey: ["settings"] }); qc.invalidateQueries({ queryKey: ["health"] }); },
    onError: (e: any) => toast("error", e.message),
  });
  const test = useMutation({ mutationFn: () => api("/settings/llm/test", { method: "POST" }), onSuccess: setTestResult });

  if (error) return <ErrorState error={error} retry={refetch} />;
  if (isLoading || !data) return <SkeletonRows n={6} />;
  const total = Object.values(weights).reduce((a, b) => a + b, 0) || 1;

  return (
    <div>
      <PageHeader title="Settings" subtitle="Default scoring weights and the LLM judge." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-4 font-semibold">Default scoring weights</h2>
          <div className="space-y-4">
            {data.subscores.map((k: string) => (
              <label key={k} className="block">
                <span className="mb-1 flex justify-between text-sm">
                  <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: SUBSCORE_COLORS[k] }} />{SUBSCORE_LABELS[k]}</span>
                  <span className="font-mono text-white/60">{Math.round(((weights[k] ?? 0) / total) * 100)}%</span>
                </span>
                <input type="range" min={0} max={1} step={0.01} value={weights[k] ?? 0} onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })} className="w-full" aria-label={`${SUBSCORE_LABELS[k]} default weight`} />
              </label>
            ))}
          </div>
          <div className="mt-5 flex gap-2">
            <Button onClick={() => save.mutate({ weights })} loading={save.isPending}>Save weights</Button>
            <Button variant="ghost" onClick={() => setWeights(data.default_weights)}>Restore factory defaults</Button>
          </div>
        </Card>

        <Card>
          <h2 className="mb-1 flex items-center gap-2 font-semibold"><Sparkles className="h-4 w-4 text-pink-300" /> LLM judge (OpenRouter)</h2>
          <p className="mb-4 text-sm text-white/55">The LLM only writes explanations and rubric verdicts that must cite evidence. It never changes scores. If it is off or fails, the rule-based judge is used automatically.</p>
          <div className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2.5">
              <span className="flex items-center gap-2"><KeyRound className="h-4 w-4" /> API key in .env</span>
              <Badge tone={data.llm_key_present ? "match" : "amber"}>{data.llm_key_present ? "present (hidden)" : "not set"}</Badge>
            </div>
            <div className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2.5">
              <span>Active judge</span>
              <Badge tone={data.llm_active ? "pink" : "amber"}>{data.active_judge}</Badge>
            </div>
            {data.llm_status?.last_error && (
              <div className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-100">
                Last LLM error: <b>{data.llm_status.last_error}</b> — explanations are using the rule-based fallback.
                {data.llm_status.breaker_open && ` Retrying automatically in ${data.llm_status.breaker_seconds_left}s.`}
              </div>
            )}
            <label className="flex cursor-pointer items-center justify-between rounded-xl bg-white/5 px-3 py-2.5">
              <span>Use LLM when available</span>
              <button
                role="switch"
                aria-checked={data.llm_enabled}
                onClick={() => save.mutate({ llm_enabled: !data.llm_enabled })}
                className={cx("relative h-6 w-11 rounded-full transition", data.llm_enabled ? "bg-gradient-to-r from-violet-500 to-pink-500" : "bg-white/15")}
              >
                <span className={cx("absolute top-0.5 h-5 w-5 rounded-full bg-[#fffaf3] shadow transition-all", data.llm_enabled ? "left-[22px]" : "left-0.5")} />
              </button>
            </label>
            <div className="flex items-end gap-2">
              <div className="flex-1"><Input label="OpenRouter model" value={model} onChange={(e) => setModel(e.target.value)} placeholder="openai/gpt-4.1-mini" /></div>
              <Button variant="ghost" onClick={() => save.mutate({ openrouter_model: model })} disabled={!model || model === data.openrouter_model}>Save</Button>
            </div>
            <Button variant="ghost" onClick={() => test.mutate()} loading={test.isPending} className="w-full">Test LLM connection</Button>
            {testResult && (
              <p className={cx("flex items-start gap-2 rounded-xl px-3 py-2 text-xs", testResult.ok ? "bg-emerald-500/10 text-emerald-200" : "bg-rose-500/10 text-rose-200")}>
                {testResult.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <XCircle className="h-4 w-4 shrink-0" />} {testResult.message}
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
