import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Scale, ShieldCheck, Trash2 } from "lucide-react";
import { useState } from "react";
import { useToast } from "../components/Toast";
import { useAuth } from "../lib/auth";
import { Badge, Button, Card, EmptyState, ErrorState, Input, MiniBar, Modal, PageHeader, SkeletonRows, fmtDate, useDebounced } from "../components/ui";
import { api } from "../lib/api";

const ACTIONS = ["", "view", "rank", "decision", "export", "erase", "upload", "login", "settings_update", "retention"];

export default function Audit() {
  const qc = useQueryClient();
  const toast = useToast();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const dq = useDebounced(q);
  const { data: logs, isLoading, error, refetch } = useQuery({
    queryKey: ["audit", dq, action],
    queryFn: () => api<any[]>(`/audit?limit=300${dq ? `&q=${encodeURIComponent(dq)}` : ""}${action ? `&action=${action}` : ""}`),
  });
  const { data: cands } = useQuery({ queryKey: ["candidates", ""], queryFn: () => api<any[]>("/candidates") });
  const { data: settings } = useQuery({ queryKey: ["settings"], queryFn: () => api("/settings") });
  const { data: fair, isLoading: fl } = useQuery({ queryKey: ["fairness"], queryFn: () => api("/audit/fairness") });
  const [eraseId, setEraseId] = useState<string>("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [days, setDays] = useState<number | "">("");
  const target = cands?.find((c) => String(c.id) === eraseId);

  const erase = useMutation({
    mutationFn: () => api(`/candidates/${eraseId}`, { method: "DELETE" }),
    onSuccess: (r: any) => {
      toast("success", `Erased: DB rows, file, embeddings; new index ${r.new_index_version}; purged ${r.purged_versions.length} old version(s)`);
      setConfirmOpen(false); setEraseId(""); setConfirmText("");
      ["candidates", "audit", "dashboard", "fairness", "index-versions"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
    onError: (e: any) => toast("error", e.message),
  });
  const saveRetention = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", json: { retention_days: Number(days) } }),
    onSuccess: () => { toast("success", "Retention period saved"); qc.invalidateQueries({ queryKey: ["settings"] }); },
    onError: (e: any) => toast("error", e.message),
  });
  const runRetention = useMutation({
    mutationFn: () => api("/audit/retention/run", { method: "POST" }),
    onSuccess: (r: any) => { toast("info", `Retention run: ${r.deleted} candidate(s) older than ${r.retention_days} days deleted`); qc.invalidateQueries({ queryKey: ["audit"] }); },
    onError: (e: any) => toast("error", e.message),
  });

  return (
    <div>
      <PageHeader title="Audit & privacy" subtitle="Who saw what, who decided what — plus erasure, retention and fairness checks." />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-semibold"><Trash2 className="h-4 w-4 text-rose-300" /> Right to erasure</h2>
          <p className="mb-3 text-xs text-white/55">Deletes the candidate's DB rows, uploaded file, cached embeddings and every index version that contained their vector. Cannot be undone.</p>
          <label className="block">
            <span className="mb-1.5 block text-xs font-medium text-white/70">Candidate</span>
            <select value={eraseId} onChange={(e) => setEraseId(e.target.value)} className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm outline-none focus:border-pink-400/60">
              <option value="" className="bg-plum-800">Select a candidate…</option>
              {cands?.map((c) => <option key={c.id} value={c.id} className="bg-plum-800">#{c.id} {c.name}</option>)}
            </select>
          </label>
          <Button variant="danger" className="mt-3 w-full" disabled={!eraseId} onClick={() => setConfirmOpen(true)}>Erase candidate</Button>
        </Card>
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-semibold"><ShieldCheck className="h-4 w-4 text-violet-300" /> Retention</h2>
          <p className="mb-3 text-xs text-white/55">Candidates older than this are deleted when retention runs (button below, or <code>python retention.py</code> on a schedule).</p>
          <Input label={`Retention period (days) — current: ${settings?.retention_days ?? "…"}`} type="number" min={1} max={3650} value={days} onChange={(e) => setDays(e.target.value === "" ? "" : Number(e.target.value))} placeholder={String(settings?.retention_days ?? 365)} />
          <div className="mt-3 flex gap-2">
            <Button size="sm" onClick={() => saveRetention.mutate()} disabled={!days} loading={saveRetention.isPending}>Save</Button>
            <Button size="sm" variant="ghost" onClick={() => runRetention.mutate()} loading={runRetention.isPending} disabled={user?.role !== "admin"} title={user?.role !== "admin" ? "Admin only" : undefined}>Run retention now</Button>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-semibold"><Scale className="h-4 w-4 text-amber-300" /> Fairness slices</h2>
          {fl ? <SkeletonRows n={3} /> : !fair?.rankings_used ? <EmptyState title="No rankings yet" text="Slice metrics use the latest ranking per job." /> : (
            <div className="space-y-4 text-xs">
              <p className="text-white/55">Selection rate = share of each group in the top {fair.top_k} across {fair.rankings_used} job ranking(s). Disparate-impact ratio below 0.8 fails the four-fifths rule.</p>
              {Object.entries(fair.slices).map(([dim, s]: any) => (
                <div key={dim}>
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="font-semibold capitalize">{dim.replace("_", " ")}</span>
                    <Badge tone={s.passes_four_fifths ? "match" : "gap"}>DI {s.disparate_impact_ratio ?? "n/a"}</Badge>
                  </div>
                  {s.groups.map((g: any) => (
                    <div key={g.group} className="mb-1 grid grid-cols-[1fr_70px_40px] items-center gap-2">
                      <span className="truncate text-white/70">{g.group} <span className="text-white/35">n={g.n}</span></span>
                      <MiniBar value={g.selection_rate * 100} color="#f7931e" />
                      <span className="text-right font-mono">{(g.selection_rate * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Card className="mt-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">Audit log</h2>
          <select value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter by action" className="ml-auto rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm outline-none">
            {ACTIONS.map((a) => <option key={a} value={a} className="bg-plum-800">{a || "All actions"}</option>)}
          </select>
          <div className="w-64"><Input placeholder="Search details, user, resource…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search audit log" /></div>
        </div>
        {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? <SkeletonRows /> : !logs?.length ? <EmptyState title="No audit entries match" /> : (
          <div className="max-h-[520px] overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-plum-800/95 text-left text-xs uppercase tracking-wide text-white/45">
                <tr><th className="py-2 pr-3">Time</th><th className="pr-3">User</th><th className="pr-3">Action</th><th className="pr-3">Resource</th><th>Details (PII-redacted)</th></tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {logs.map((l) => (
                  <tr key={l.id} className="hover:bg-white/5">
                    <td className="whitespace-nowrap py-2 pr-3 text-xs text-white/55">{fmtDate(l.created_at)}</td>
                    <td className="pr-3 text-xs">{l.user_email ?? "system"}</td>
                    <td className="pr-3"><Badge tone={l.action === "erase" ? "gap" : l.action === "decision" ? "amber" : "violet"}>{l.action}</Badge></td>
                    <td className="pr-3 text-xs text-white/70">{l.resource_type}{l.resource_id ? ` #${l.resource_id.slice(0, 10)}` : ""}</td>
                    <td className="max-w-md truncate text-xs text-white/60" title={l.details}>{l.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={confirmOpen} onClose={() => setConfirmOpen(false)} title="Permanently erase candidate?">
        <div className="mb-4 flex gap-3 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-100">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          <span>This deletes <b>{target?.name}</b> everywhere: database, file, embeddings and index. Type <b>ERASE</b> to confirm.</span>
        </div>
        <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} aria-label="Type ERASE to confirm" placeholder="ERASE" />
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirmOpen(false)}>Cancel</Button>
          <Button variant="danger" disabled={confirmText !== "ERASE"} loading={erase.isPending} onClick={() => erase.mutate()}>Erase permanently</Button>
        </div>
      </Modal>
    </div>
  );
}
