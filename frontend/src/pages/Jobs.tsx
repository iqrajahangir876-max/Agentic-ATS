import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Briefcase, MapPin, Pencil, Plus, RotateCcw, Trash2, Trophy, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorState, Input, Modal, PageHeader, SkeletonRows, Textarea, fmtDate, stagger } from "../components/ui";
import { api } from "../lib/api";

type Job = { id: number; title: string; description: string; location: string | null; structured: any; structured_edited: boolean; updated_at: string };

export default function Jobs() {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: jobs, isLoading, error, refetch } = useQuery({ queryKey: ["jobs"], queryFn: () => api<Job[]>("/jobs") });
  const [editing, setEditing] = useState<Job | null>(null);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const sel = jobs?.find((j) => j.id === selected) ?? jobs?.[0];

  const del = useMutation({
    mutationFn: (id: number) => api(`/jobs/${id}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); toast("success", "Job deleted"); setSelected(null); },
    onError: (e: any) => toast("error", e.message),
  });

  return (
    <div>
      <PageHeader title="Jobs" subtitle="Write a job description — the JD Extractor agent turns it into must-haves you can edit." actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> New job</Button>} />
      {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? <SkeletonRows n={6} /> : !jobs?.length ? (
        <EmptyState title="No jobs yet" text="Create your first job description to start ranking candidates." action={<Button onClick={() => setCreating(true)}>Create job</Button>} icon={<Briefcase className="h-6 w-6" />} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-5">
          <motion.ul variants={stagger.container} initial="hidden" animate="show" className="space-y-2 lg:col-span-2" aria-label="Jobs">
            {jobs.map((j) => (
              <motion.li key={j.id} variants={stagger.item}>
                <button
                  onClick={() => setSelected(j.id)}
                  aria-pressed={sel?.id === j.id}
                  className={`glass w-full rounded-2xl p-4 text-left transition-all hover:-translate-y-0.5 hover:bg-white/10 ${sel?.id === j.id ? "glow-pink" : ""}`}
                >
                  <p className="font-semibold">{j.title}</p>
                  <p className="mt-1 flex items-center gap-1 text-xs text-white/50"><MapPin className="h-3 w-3" /> {j.location || "—"} · {j.structured?.must_have?.length ?? 0} must-haves</p>
                </button>
              </motion.li>
            ))}
          </motion.ul>
          {sel && (
            <Card className="lg:col-span-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold">{sel.title}</h2>
                  <p className="text-xs text-white/50">Updated {fmtDate(sel.updated_at)}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link to={`/ranking?job=${sel.id}`}><Button size="sm"><Trophy className="h-3.5 w-3.5" /> Rank</Button></Link>
                  <Button size="sm" variant="ghost" onClick={() => setEditing(sel)}><Pencil className="h-3.5 w-3.5" /> Edit</Button>
                  <Button size="sm" variant="ghost" aria-label="Delete job" onClick={() => confirm(`Delete “${sel.title}”?`) && del.mutate(sel.id)}><Trash2 className="h-3.5 w-3.5" /></Button>
                </div>
              </div>
              <RequirementsEditor job={sel} />
              <details className="mt-5">
                <summary className="cursor-pointer text-sm font-semibold text-white/70">Full job description</summary>
                <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-[#6e3b2a]/[0.06] p-4 font-sans text-sm text-white/75">{sel.description}</pre>
              </details>
            </Card>
          )}
        </div>
      )}
      <JobForm open={creating || !!editing} job={editing} onClose={() => { setCreating(false); setEditing(null); }} />
    </div>
  );
}

function ChipEditor({ label, items, setItems, tone }: { label: string; items: string[]; setItems: (v: string[]) => void; tone: "violet" | "pink" }) {
  const [v, setV] = useState("");
  const add = () => {
    const t = v.trim();
    if (t && !items.includes(t)) setItems([...items, t]);
    setV("");
  };
  return (
    <div>
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-white/50">{label}</p>
      <div className="flex flex-wrap gap-2">
        <AnimatePresence>
          {items.map((s) => (
            <motion.span key={s} layout initial={{ scale: 0.8, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.8, opacity: 0 }}>
              <Badge tone={tone} className="py-1 text-xs">
                {s}
                <button aria-label={`Remove ${s}`} onClick={() => setItems(items.filter((x) => x !== s))} className="ml-1 rounded-full hover:text-white"><X className="h-3 w-3" /></button>
              </Badge>
            </motion.span>
          ))}
        </AnimatePresence>
        <input
          value={v}
          onChange={(e) => setV(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
          onBlur={add}
          placeholder="+ add skill"
          aria-label={`Add ${label}`}
          className="w-28 rounded-full border border-dashed border-white/20 bg-transparent px-3 py-1 text-xs outline-none focus:border-pink-400"
        />
      </div>
    </div>
  );
}

function RequirementsEditor({ job }: { job: Job }) {
  const qc = useQueryClient();
  const toast = useToast();
  const s = job.structured ?? {};
  const [must, setMust] = useState<string[]>(s.must_have ?? []);
  const [nice, setNice] = useState<string[]>(s.nice_to_have ?? []);
  const [years, setYears] = useState<number>(s.min_years ?? 0);
  const [edu, setEdu] = useState<string>(s.education ?? "");
  useEffect(() => {
    setMust(s.must_have ?? []); setNice(s.nice_to_have ?? []); setYears(s.min_years ?? 0); setEdu(s.education ?? "");
  }, [job.id, job.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = useMutation({
    mutationFn: () => api(`/jobs/${job.id}/structured`, { method: "PUT", json: { must_have: must, nice_to_have: nice, min_years: years, education: edu || null } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); toast("success", "Requirements saved — rankings will use your edits"); },
    onError: (e: any) => toast("error", e.message),
  });
  const reset = useMutation({
    mutationFn: () => api(`/jobs/${job.id}/re-extract`, { method: "POST" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); toast("info", "Re-extracted from the job description"); },
  });

  return (
    <div className="mt-5 space-y-4 rounded-2xl border border-white/10 bg-[#6e3b2a]/[0.06] p-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold">Structured requirements</p>
        <Badge tone={job.structured_edited ? "amber" : "violet"}>{job.structured_edited ? "edited by recruiter" : s.extractor ?? "extracted"}</Badge>
      </div>
      <ChipEditor label="Must-have" items={must} setItems={setMust} tone="violet" />
      <ChipEditor label="Nice-to-have" items={nice} setItems={setNice} tone="pink" />
      <p className="text-[11px] text-white/45">Tip: write alternatives as “Selenium / Cypress” — either one satisfies the requirement.</p>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Minimum years" type="number" min={0} max={40} value={years} onChange={(e) => setYears(Number(e.target.value))} />
        <label className="block">
          <span className="mb-1.5 block text-xs font-medium text-white/70">Education</span>
          <select value={edu} onChange={(e) => setEdu(e.target.value)} className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2.5 text-sm outline-none focus:border-pink-400/60">
            {["", "Diploma", "Associate", "Bachelor", "Master", "PhD"].map((o) => <option key={o} value={o} className="bg-plum-800">{o || "No requirement"}</option>)}
          </select>
        </label>
      </div>
      <div className="flex gap-2">
        <Button size="sm" onClick={() => save.mutate()} loading={save.isPending}>Save requirements</Button>
        <Button size="sm" variant="ghost" onClick={() => reset.mutate()} loading={reset.isPending}><RotateCcw className="h-3.5 w-3.5" /> Re-extract</Button>
      </div>
    </div>
  );
}

function JobForm({ open, job, onClose }: { open: boolean; job: Job | null; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [loc, setLoc] = useState("");
  useEffect(() => {
    setTitle(job?.title ?? "");
    setDesc(job?.description ?? "Requirements\n- 3+ years of experience\n- \n\nNice to have\n- ");
    setLoc(job?.location ?? "");
  }, [job, open]);
  const m = useMutation({
    mutationFn: () => api(job ? `/jobs/${job.id}` : "/jobs", { method: job ? "PUT" : "POST", json: { title, description: desc, location: loc || null } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); toast("success", job ? "Job updated" : "Job created — requirements extracted"); onClose(); },
    onError: (e: any) => toast("error", e.message),
  });
  return (
    <Modal open={open} onClose={onClose} title={job ? "Edit job" : "New job"} wide>
      <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Job title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} />
          <Input label="Location" value={loc} onChange={(e) => setLoc(e.target.value)} placeholder="e.g. Lahore, Remote" />
        </div>
        <Textarea label="Job description (use “Requirements” and “Nice to have” headings for best extraction)" rows={12} value={desc} onChange={(e) => setDesc(e.target.value)} required minLength={20} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={m.isPending}>{job ? "Save" : "Create & extract"}</Button>
        </div>
      </form>
    </Modal>
  );
}
