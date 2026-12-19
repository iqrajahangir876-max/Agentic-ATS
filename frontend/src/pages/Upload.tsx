import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, FileText, Loader2, ScanLine, ShieldAlert, UploadCloud, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { useToast } from "../components/Toast";
import { Badge, Card, ConfidenceBadge, Drawer, EmptyState, ErrorState, Input, PageHeader, SkeletonRows, cx, useDebounced } from "../components/ui";
import { api, uploadWithProgress } from "../lib/api";

type FileRow = { name: string; status: "uploading" | "parsed" | "error"; error?: string; candidate?: any };

export default function UploadPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [rows, setRows] = useState<FileRow[]>([]);
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const [openId, setOpenId] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const { data: cands, isLoading, error, refetch } = useQuery({
    queryKey: ["candidates", dq],
    queryFn: () => api<any[]>(`/candidates${dq ? `?q=${encodeURIComponent(dq)}` : ""}`),
  });

  const handle = async (files: FileList | File[]) => {
    const list = Array.from(files).filter((f) => /\.(pdf|docx)$/i.test(f.name));
    const rejected = Array.from(files).length - list.length;
    if (rejected) toast("error", `${rejected} file(s) skipped — only PDF and DOCX are supported`);
    if (!list.length) return;
    setRows((r) => [...list.map((f) => ({ name: f.name, status: "uploading" as const })), ...r]);
    setProgress(0);
    try {
      const res = await uploadWithProgress(list, setProgress);
      setRows((r) => {
        const map = new Map(res.results.map((x: any) => [x.file_name, x]));
        return r.map((row) => {
          const x: any = map.get(row.name);
          return x && row.status === "uploading" ? { name: row.name, status: x.status, error: x.error, candidate: x.candidate } : row;
        });
      });
      const ok = res.results.filter((x: any) => x.status === "parsed").length;
      toast(ok ? "success" : "error", `${ok}/${res.results.length} resume(s) parsed and indexed`);
      qc.invalidateQueries({ queryKey: ["candidates"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    } catch (e: any) {
      setRows((r) => r.map((row) => (row.status === "uploading" ? { ...row, status: "error", error: e.message } : row)));
      toast("error", e.message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <div>
      <PageHeader title="Upload resumes" subtitle="Drop PDF or DOCX files. Each one is parsed as a document — every field keeps its page, character span and confidence." />
      <motion.div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); handle(e.dataTransfer.files); }}
        animate={{ scale: drag ? 1.01 : 1 }}
        className={cx("glass relative flex flex-col items-center justify-center rounded-3xl border-2 border-dashed px-6 py-12 text-center transition-colors", drag ? "border-pink-400 bg-pink-500/10" : "border-white/20")}
      >
        <motion.div animate={{ y: drag ? -6 : [0, -4, 0] }} transition={{ repeat: drag ? 0 : Infinity, duration: 2.4 }} className="btn-gradient mb-4 grid h-14 w-14 place-items-center rounded-2xl">
          <UploadCloud className="h-7 w-7 text-white" />
        </motion.div>
        <p className="text-lg font-semibold">Drag & drop resumes here</p>
        <p className="mt-1 text-sm text-white/55">PDF (including scanned — OCR fallback) or DOCX · up to 10 MB each</p>
        <button onClick={() => inputRef.current?.click()} className="btn-gradient mt-5 rounded-xl px-5 py-2.5 text-sm font-semibold">Browse files</button>
        <input ref={inputRef} type="file" multiple accept=".pdf,.docx" className="hidden" aria-label="Choose resume files" onChange={(e) => e.target.files && handle(e.target.files)} />
        {progress !== null && (
          <div className="mt-6 w-full max-w-sm" aria-label={`Upload progress ${progress}%`}>
            <div className="h-2 overflow-hidden rounded-full bg-white/10">
              <motion.div className="h-full bg-gradient-to-r from-violet-500 via-pink-500 to-amber-400" animate={{ width: `${progress}%` }} />
            </div>
            <p className="mt-2 text-xs text-white/60">{progress < 100 ? `Uploading… ${progress}%` : "Parsing, extracting fields and re-indexing…"}</p>
          </div>
        )}
      </motion.div>

      {rows.length > 0 && (
        <Card className="mt-5">
          <h2 className="mb-3 font-semibold">This session</h2>
          <ul className="space-y-2">
            <AnimatePresence>
              {rows.map((r, i) => (
                <motion.li key={r.name + i} layout initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-3 rounded-xl bg-white/5 px-3 py-2.5 text-sm">
                  {r.status === "uploading" && <Loader2 className="h-4 w-4 animate-spin text-violet-300" />}
                  {r.status === "parsed" && <CheckCircle2 className="h-4 w-4 text-emerald-300" />}
                  {r.status === "error" && <XCircle className="h-4 w-4 text-rose-300" />}
                  <span className="flex-1 truncate">{r.name}</span>
                  {r.candidate && <Badge tone="violet">{r.candidate.name}</Badge>}
                  {r.candidate?.used_ocr && <Badge tone="amber"><ScanLine className="h-3 w-3" /> OCR</Badge>}
                  {r.candidate?.injection_flags?.length > 0 && <Badge tone="gap"><ShieldAlert className="h-3 w-3" /> injection removed</Badge>}
                  {r.error && <span className="text-xs text-rose-300">{r.error}</span>}
                  {r.candidate && <button onClick={() => setOpenId(r.candidate.id)} className="text-xs font-semibold text-pink-300 hover:text-pink-200">View fields</button>}
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </Card>
      )}

      <Card className="mt-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">All candidates {cands && <span className="text-white/45">({cands.length})</span>}</h2>
          <div className="w-64"><Input placeholder="Search name or title…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search candidates" /></div>
        </div>
        {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? <SkeletonRows /> : !cands?.length ? (
          <EmptyState title={q ? "No matches" : "No candidates yet"} text={q ? "Try another search." : "Upload resumes or run scripts/seed.py to load the 50 demo resumes."} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-white/45">
                <tr><th className="py-2 pr-3">Name</th><th className="pr-3">Title</th><th className="pr-3">Years</th><th className="pr-3">Skills</th><th className="pr-3">Flags</th><th /></tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {cands.map((c) => (
                  <tr key={c.id} className="transition hover:bg-white/5">
                    <td className="py-2.5 pr-3 font-medium">{c.name}</td>
                    <td className="pr-3 text-white/70">{c.titles?.[0] ?? "—"}</td>
                    <td className="pr-3">{c.years_experience}</td>
                    <td className="pr-3 text-white/60">{c.skills.slice(0, 4).join(", ")}{c.skills.length > 4 && ` +${c.skills.length - 4}`}</td>
                    <td className="space-x-1 pr-3">
                      <Badge>{c.file_type}</Badge>
                      {c.used_ocr && <Badge tone="amber">OCR</Badge>}
                      {c.injection_flags.length > 0 && <Badge tone="gap">injection</Badge>}
                      {c.sensitive_flags.length > 0 && <Badge tone="pink" title="Protected attributes detected and masked from scoring">masked×{c.sensitive_flags.length}</Badge>}
                    </td>
                    <td><button onClick={() => setOpenId(c.id)} className="text-xs font-semibold text-pink-300 hover:text-pink-200">Details</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <CandidateDrawer id={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}

function CandidateDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data: c, isLoading, error } = useQuery({ queryKey: ["candidate", id], queryFn: () => api(`/candidates/${id}`), enabled: id !== null });
  return (
    <Drawer open={id !== null} onClose={onClose} title={<div><p className="font-bold">{c?.name ?? "Candidate"}</p><p className="text-xs text-white/50">{c?.file_name}</p></div>}>
      {error ? <ErrorState error={error} /> : isLoading || !c ? <SkeletonRows /> : (
        <div className="space-y-5">
          {c.parse_warnings.length > 0 && (
            <div className="space-y-1 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-sm text-amber-100">
              {c.parse_warnings.map((w: string, i: number) => <p key={i} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{w}</p>)}
            </div>
          )}
          <div>
            <h3 className="mb-2 text-sm font-semibold">Extracted fields</h3>
            <div className="overflow-x-auto rounded-xl border border-white/10">
              <table className="w-full text-sm">
                <thead className="bg-white/5 text-left text-xs text-white/50"><tr><th className="px-3 py-2">Field</th><th>Value</th><th>Page</th><th>Span</th><th className="pr-3">Confidence</th></tr></thead>
                <tbody className="divide-y divide-white/5">
                  {c.fields.filter((f: any) => f.field !== "date_range").map((f: any) => (
                    <tr key={f.id}>
                      <td className="px-3 py-1.5 text-white/60">{f.field}</td>
                      <td className="max-w-[260px] truncate">{f.value}</td>
                      <td>{f.source_page}</td>
                      <td className="font-mono text-[11px] text-white/45">{f.char_start}–{f.char_end}</td>
                      <td className="pr-3"><ConfidenceBadge value={f.confidence} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          {(c.injection_flags.length > 0 || c.sensitive_flags.length > 0) && (
            <div className="grid gap-3 sm:grid-cols-2">
              {c.injection_flags.length > 0 && (
                <div className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm">
                  <p className="mb-1 font-semibold text-rose-200">Prompt-injection removed</p>
                  {c.injection_flags.map((f: any, i: number) => <p key={i} className="text-rose-100/80">“{f.text}” <span className="text-xs">({f.rule})</span></p>)}
                </div>
              )}
              {c.sensitive_flags.length > 0 && (
                <div className="rounded-xl border border-pink-400/30 bg-pink-500/10 p-3 text-sm">
                  <p className="mb-1 font-semibold text-pink-200">Protected attributes (masked, not scored)</p>
                  <div className="flex flex-wrap gap-1">{c.sensitive_flags.map((f: any, i: number) => <Badge key={i} tone="pink">{f.attribute}</Badge>)}</div>
                </div>
              )}
            </div>
          )}
          <div>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold"><FileText className="h-4 w-4" /> Parsed document ({c.parsed.pages?.length ?? 1} page{(c.parsed.pages?.length ?? 1) > 1 ? "s" : ""})</h3>
            <div className="max-h-96 space-y-0.5 overflow-y-auto rounded-xl bg-[#6e3b2a]/[0.06] p-4 font-mono text-xs leading-relaxed">
              {c.parsed.lines?.map((l: any, i: number) => (
                <div key={i} className="flex gap-3">
                  <span className="w-16 shrink-0 text-white/30">p{l.page} {l.section.slice(0, 4)}</span>
                  <span className="text-white/80">{l.text}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </Drawer>
  );
}
