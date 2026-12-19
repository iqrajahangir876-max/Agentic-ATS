import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { GripVertical, KanbanSquare, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/Toast";
import { Badge, Button, EmptyState, ErrorState, Modal, PageHeader, ScoreRing, Skeleton, cx, fmtDate } from "../components/ui";
import { api } from "../lib/api";

const STAGE_META: Record<string, { label: string; tone: string }> = {
  applied: { label: "Applied", tone: "from-violet-500/30" },
  screening: { label: "Screening", tone: "from-fuchsia-500/30" },
  shortlisted: { label: "Shortlisted", tone: "from-pink-500/30" },
  interview: { label: "Interview", tone: "from-coral/30" },
  offer: { label: "Offer", tone: "from-emerald-500/30" },
  rejected: { label: "Rejected", tone: "from-rose-500/30" },
};

export default function Pipeline() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: jobs } = useQuery({ queryKey: ["jobs"], queryFn: () => api<any[]>("/jobs") });
  const [jobId, setJobId] = useState<number | null>(null);
  const jid = jobId ?? jobs?.[0]?.id;
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["pipeline", jid], queryFn: () => api(`/pipeline?job_id=${jid}`), enabled: !!jid });
  const { data: approvals } = useQuery({ queryKey: ["approvals", jid], queryFn: () => api<any[]>(`/approvals?job_id=${jid}&limit=8`), enabled: !!jid });
  const [dragging, setDragging] = useState<any | null>(null);
  const [overStage, setOverStage] = useState<string | null>(null);
  const [pending, setPending] = useState<{ card: any; to: string } | null>(null);
  const [reason, setReason] = useState("");

  const decide = useMutation({
    mutationFn: ({ card, to, reason }: { card: any; to: string; reason: string }) =>
      api(`/pipeline/${card.application_id}/decision`, { method: "POST", json: { to_stage: to, reason } }),
    onSuccess: (r: any) => {
      toast("success", `Moved to ${STAGE_META[r.stage].label} — approval #${r.approval_id} logged`);
      qc.invalidateQueries({ queryKey: ["pipeline", jid] });
      qc.invalidateQueries({ queryKey: ["approvals", jid] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e: any) => toast("error", e.message),
  });

  const requestMove = (card: any, to: string) => {
    if (!card || card.stage === to) return;
    if (data.requires_reason.includes(to)) {
      setReason("");
      setPending({ card, to });
    } else {
      decide.mutate({ card, to, reason: `Moved to ${STAGE_META[to].label} by recruiter` });
    }
  };

  return (
    <div>
      <PageHeader title="Candidate pipeline" subtitle="Drag cards between stages (or use the move menu). Offer and Reject always need a human reason." />
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Select job">
        {jobs?.map((j) => (
          <button key={j.id} role="tab" aria-selected={j.id === jid} onClick={() => setJobId(j.id)} className={cx("rounded-full border px-3.5 py-1.5 text-xs font-medium transition", j.id === jid ? "border-pink-400/50 bg-gradient-to-r from-violet-500/40 to-pink-500/30" : "border-white/15 bg-white/5 text-white/65 hover:bg-white/10")}>
            {j.title}
          </button>
        ))}
      </div>
      {error ? <ErrorState error={error} retry={refetch} /> : isLoading || !data ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-80" />)}</div>
      ) : Object.values(data.columns).every((c: any) => !c.length) ? (
        <EmptyState title="No candidates in this pipeline yet" text="Run a ranking for this job — the top 20 recommendations are added to “Applied”." icon={<KanbanSquare className="h-6 w-6" />} action={<Link to={`/ranking?job=${jid}`}><Button>Run ranking</Button></Link>} />
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-3">
          {data.stages.map((st: string) => (
            <section
              key={st}
              aria-label={`${STAGE_META[st].label} column`}
              onDragOver={(e) => { e.preventDefault(); setOverStage(st); }}
              onDragLeave={() => setOverStage(null)}
              onDrop={() => { setOverStage(null); requestMove(dragging, st); setDragging(null); }}
              className={cx("glass flex min-h-[420px] w-[250px] shrink-0 flex-col rounded-2xl bg-gradient-to-b to-transparent p-3 transition", STAGE_META[st].tone, overStage === st && "ring-2 ring-pink-400")}
            >
              <div className="mb-3 flex items-center justify-between px-1">
                <h2 className="text-sm font-semibold">{STAGE_META[st].label}</h2>
                <Badge>{data.columns[st].length}</Badge>
              </div>
              <ul className="flex-1 space-y-2">
                <AnimatePresence>
                  {data.columns[st].map((card: any) => (
                    <motion.li
                      key={card.application_id}
                      layout
                      initial={{ opacity: 0, scale: 0.95 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.9 }}
                      draggable
                      onDragStart={() => setDragging(card)}
                      onDragEnd={() => setDragging(null)}
                      className="cursor-grab rounded-xl border border-white/10 bg-plum-800/70 p-3 shadow-lg transition hover:-translate-y-0.5 hover:border-pink-400/30 active:cursor-grabbing"
                    >
                      <div className="flex items-start gap-2">
                        <GripVertical className="mt-0.5 h-4 w-4 shrink-0 text-white/30" aria-hidden />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold">{card.name}</p>
                          <p className="truncate text-[11px] text-white/50">{card.titles?.[0]} · {card.years_experience}y</p>
                        </div>
                        {card.score != null && <ScoreRing score={card.score} size={36} stroke={4} />}
                      </div>
                      <label className="mt-2 block">
                        <span className="sr-only">Move {card.name} to stage</span>
                        <select
                          value={st}
                          onChange={(e) => requestMove(card, e.target.value)}
                          className="w-full rounded-lg border border-white/10 bg-white/5 px-2 py-1 text-[11px] outline-none focus:border-pink-400"
                        >
                          {data.stages.map((s: string) => <option key={s} value={s} className="bg-plum-800">{s === st ? `In ${STAGE_META[s].label}` : `Move to ${STAGE_META[s].label}`}</option>)}
                        </select>
                      </label>
                    </motion.li>
                  ))}
                </AnimatePresence>
              </ul>
            </section>
          ))}
        </div>
      )}

      {approvals && approvals.length > 0 && (
        <div className="glass mt-5 rounded-2xl p-5">
          <h2 className="mb-3 font-semibold">Recent human decisions</h2>
          <ul className="space-y-2 text-sm">
            {approvals.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-2 rounded-xl bg-white/5 px-3 py-2">
                <Badge tone={a.action === "reject" ? "gap" : a.action === "offer" ? "match" : "violet"}>{a.action}</Badge>
                <span className="text-white/60">{a.from_stage} → {a.to_stage}</span>
                <span className="flex-1 truncate text-white/80">“{a.reason}”</span>
                <span className="text-xs text-white/45">{a.user_email} · {fmtDate(a.created_at)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <Modal open={!!pending} onClose={() => setPending(null)} title={pending ? `${pending.to === "rejected" ? "Reject" : "Make offer to"} ${pending.card.name}?` : ""}>
        <div className="mb-4 flex gap-3 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-sm text-amber-100">
          <ShieldAlert className="h-5 w-5 shrink-0" />
          This is a final decision. It will be recorded with your account, the time and the reason below. The AI only recommends — you decide.
        </div>
        <label className="block">
          <span className="mb-1.5 block text-xs font-medium text-white/70">Reason (required)</span>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} className="w-full rounded-xl border border-white/15 bg-white/5 p-3 text-sm outline-none focus:border-pink-400/60" placeholder="e.g. Strong Django evidence, interview went well" />
        </label>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setPending(null)}>Cancel</Button>
          <Button
            variant={pending?.to === "rejected" ? "danger" : "primary"}
            disabled={reason.trim().length < 3}
            loading={decide.isPending}
            onClick={() => pending && decide.mutate({ ...pending, reason }, { onSuccess: () => setPending(null) })}
          >
            Confirm {pending?.to === "rejected" ? "rejection" : "offer"}
          </Button>
        </div>
      </Modal>
    </div>
  );
}
