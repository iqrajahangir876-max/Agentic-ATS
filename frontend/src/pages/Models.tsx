import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Boxes, FileText, GitBranch } from "lucide-react";
import { useState } from "react";
import { Badge, Card, EmptyState, ErrorState, Modal, PageHeader, SkeletonRows, cx, stagger } from "../components/ui";
import { api } from "../lib/api";

function Markdown({ text }: { text: string }) {
  // tiny, safe markdown renderer (headings, tables, lists, bold) — no HTML injection
  const lines = text.split("\n");
  const out: any[] = [];
  let table: string[][] = [];
  const flush = () => {
    if (!table.length) return;
    const rows = table.filter((r) => !r.every((c) => /^-+$/.test(c.trim())));
    out.push(
      <table key={`t${out.length}`} className="my-3 w-full text-sm">
        <tbody className="divide-y divide-white/10">
          {rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={cx("py-1.5 pr-3 align-top", j === 0 && "text-white/55", i === 0 && "font-semibold")}>{inline(c.trim())}</td>)}</tr>)}
        </tbody>
      </table>,
    );
    table = [];
  };
  const inline = (s: string) => s.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((p, i) => p.startsWith("**") ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith("`") ? <code key={i} className="rounded bg-white/10 px-1 text-[12px]">{p.slice(1, -1)}</code> : p);
  lines.forEach((l, i) => {
    if (l.startsWith("|")) { table.push(l.split("|").slice(1, -1)); return; }
    flush();
    if (l.startsWith("# ")) out.push(<h2 key={i} className="mb-2 text-lg font-bold">{inline(l.slice(2))}</h2>);
    else if (l.startsWith("## ")) out.push(<h3 key={i} className="mb-1 mt-4 font-semibold text-pink-200">{inline(l.slice(3))}</h3>);
    else if (l.startsWith("- ")) out.push(<li key={i} className="ml-5 list-disc text-sm text-white/80">{inline(l.slice(2))}</li>);
    else if (l.trim()) out.push(<p key={i} className="my-1.5 text-sm text-white/80">{inline(l)}</p>);
  });
  flush();
  return <div>{out}</div>;
}

export default function Models() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["models"], queryFn: () => api<any[]>("/models"), refetchInterval: 20000 });
  const { data: tools } = useQuery({ queryKey: ["tools"], queryFn: () => api<any[]>("/tools") });
  const { data: versions } = useQuery({ queryKey: ["index-versions"], queryFn: () => api<any[]>("/index/versions") });
  const [cardId, setCardId] = useState<string | null>(null);
  const { data: card, isLoading: cl } = useQuery({ queryKey: ["card", cardId], queryFn: () => api(`/models/${cardId}/card`), enabled: !!cardId });

  if (error) return <ErrorState error={error} retry={refetch} />;
  return (
    <div>
      <PageHeader title="Model registry" subtitle="Every model the system uses. Latency is measured from real calls (p95), not hard-coded." />
      {isLoading ? <SkeletonRows /> : !data?.length ? <EmptyState title="No models registered" /> : (
        <motion.div variants={stagger.container} initial="hidden" animate="show" className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((m) => (
            <motion.div key={m.id} variants={stagger.item}>
              <Card hover className="flex h-full flex-col">
                <div className="flex items-start justify-between gap-2">
                  <div className="btn-gradient grid h-10 w-10 shrink-0 place-items-center rounded-xl"><Boxes className="h-5 w-5" /></div>
                  <Badge tone={m.active ? "match" : "neutral"}>{m.active ? "active" : "standby"}</Badge>
                </div>
                <p className="mt-3 break-all font-semibold">{m.id}</p>
                <p className="mt-1 text-xs text-white/55">{m.task}</p>
                <dl className="mt-4 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                  <div><dt className="text-white/40">Version</dt><dd className="truncate">{m.version}</dd></div>
                  <div><dt className="text-white/40">Licence</dt><dd className="truncate">{m.licence}</dd></div>
                  <div><dt className="text-white/40">p95 latency</dt><dd>{m.p95_latency_ms != null ? `${m.p95_latency_ms} ms` : "—"} <span className="text-white/35">({m.samples} samples)</span></dd></div>
                  <div><dt className="text-white/40">Cost / 1k tokens</dt><dd>${m.cost_per_1k_tokens}</dd></div>
                  <div className="col-span-2"><dt className="text-white/40">Fallback</dt><dd className="truncate">{m.fallback ?? "—"}</dd></div>
                </dl>
                <button onClick={() => setCardId(encodeURIComponent(m.id))} className="mt-4 inline-flex items-center gap-1.5 self-start text-xs font-semibold text-pink-300 hover:text-pink-200">
                  <FileText className="h-3.5 w-3.5" /> View model card
                </button>
              </Card>
            </motion.div>
          ))}
        </motion.div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Tool registry (what agents can call)</h2>
          <ul className="space-y-2 text-sm">
            {tools?.map((t) => (
              <li key={t.name} className="rounded-xl bg-white/5 px-3 py-2">
                <p className="font-mono text-xs text-pink-200">{t.name}<span className="text-white/40">({(t.input_schema.required ?? []).join(", ")})</span></p>
                <p className="text-xs text-white/60">{t.description}</p>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-semibold"><GitBranch className="h-4 w-4" /> Index versions</h2>
          <ul className="space-y-1.5 text-xs">
            {versions?.map((v) => (
              <li key={v.version} className="flex items-center gap-2 rounded-lg bg-white/5 px-3 py-2">
                <span className="font-mono">{v.version}</span>
                {v.is_active && <Badge tone="match">active</Badge>}
                {v.purged && <Badge tone="gap">purged (erasure)</Badge>}
                <span className="ml-auto text-white/50">{v.doc_count} docs · {v.embedding_model.split("/").pop()}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Modal open={!!cardId} onClose={() => setCardId(null)} title="Model card" wide>
        {cl || !card ? <SkeletonRows n={5} /> : (
          <div>
            <Markdown text={card.markdown} />
            {card.measured_latency?.samples > 0 && (
              <p className="mt-4 rounded-xl bg-violet-500/10 p-3 text-xs">Measured live: p50 {card.measured_latency.p50_latency_ms} ms · p95 {card.measured_latency.p95_latency_ms} ms over {card.measured_latency.samples} calls.</p>
            )}
            {card.evaluation && (
              <div className="mt-3 rounded-xl bg-pink-500/10 p-3 text-xs">
                <p className="mb-1 font-semibold">Latest evaluation (nDCG@10)</p>
                {Object.entries(card.evaluation).map(([k, v]: any) => <p key={k}>{k}: {v.ndcg10?.mean?.toFixed?.(3) ?? JSON.stringify(v).slice(0, 80)}</p>)}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
