import { motion } from "framer-motion";
import { BarChart3, FileSearch, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";
import { Background } from "../components/Layout";
import { useToast } from "../components/Toast";
import { Button, Input } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function Login() {
  const { login, register } = useAuth();
  const toast = useToast();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("admin@ats.local");
  const [password, setPassword] = useState("Admin@123");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, password, name);
      toast("success", mode === "login" ? "Welcome back" : "Account created");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative grid min-h-screen place-items-center overflow-hidden px-4 py-10">
      <Background />
      <div className="relative z-10 grid w-full max-w-5xl items-center gap-10 lg:grid-cols-2">
        <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.5 }} className="hidden lg:block">
          <div className="btn-gradient mb-6 grid h-14 w-14 place-items-center rounded-2xl">
            <BarChart3 className="h-7 w-7 text-white" />
          </div>
          <h1 className="text-5xl font-extrabold leading-tight tracking-tight">
            Hire with <span className="text-gradient">evidence</span>,<br /> not guesswork.
          </h1>
          <p className="mt-4 max-w-md text-white/65">
            Agentic ATS finds the right resumes for a job, ranks them with a score you can defend, shows the exact resume line behind every claim —
            and never makes a final decision without a human.
          </p>
          <div className="mt-8 space-y-3">
            {[
              [FileSearch, "Hybrid search + cross-encoder reranking"],
              [Sparkles, "Six agents with full, replayable traces"],
              [ShieldCheck, "Bias masking, audit log and real erasure"],
            ].map(([Icon, t]: any, i) => (
              <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 + i * 0.1 }} className="flex items-center gap-3 text-sm text-white/80">
                <span className="glass grid h-8 w-8 place-items-center rounded-lg">
                  <Icon className="h-4 w-4 text-pink-300" />
                </span>
                {t}
              </motion.div>
            ))}
          </div>
        </motion.div>

        <motion.form
          onSubmit={submit}
          initial={{ opacity: 0, y: 20, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.45 }}
          className="glass glow-violet mx-auto w-full max-w-md space-y-4 rounded-3xl p-8"
          aria-label={mode === "login" ? "Sign in" : "Create account"}
        >
          <div>
            <h2 className="text-2xl font-bold">{mode === "login" ? "Sign in" : "Create your account"}</h2>
            <p className="mt-1 text-sm text-white/55">{mode === "login" ? "Demo admin is pre-filled for you." : "New accounts get the recruiter role."}</p>
          </div>
          {mode === "register" && <Input label="Full name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />}
          <Input label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          <Input label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} autoComplete={mode === "login" ? "current-password" : "new-password"} />
          {error && (
            <p role="alert" className="rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
              {error}
            </p>
          )}
          <Button type="submit" loading={busy} className="w-full">
            {mode === "login" ? "Sign in" : "Create account"}
          </Button>
          <p className="text-center text-sm text-white/60">
            {mode === "login" ? "No account?" : "Already registered?"}{" "}
            <button
              type="button"
              className="font-semibold text-pink-300 hover:text-pink-200"
              onClick={() => {
                setMode(mode === "login" ? "register" : "login");
                setError(null);
                if (mode === "login") { setEmail(""); setPassword(""); }
              }}
            >
              {mode === "login" ? "Register" : "Sign in"}
            </button>
          </p>
        </motion.form>
      </div>
    </div>
  );
}
