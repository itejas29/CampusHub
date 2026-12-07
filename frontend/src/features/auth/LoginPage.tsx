import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight, BookOpen, Briefcase, Eye, EyeOff, ShieldCheck, Sparkles, Users,
} from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Alert } from "@/components/ui/Alert";
import { CampusHubMark, EnergyGrid } from "@/components/brand/Brand";
import { Button } from "@/components/ui/Button";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const inputClass =
  "h-11 w-full rounded-lg border border-line-strong bg-surface px-3.5 text-base text-ink sm:text-sm " +
  "placeholder:text-ink-subtle transition-[border-color,box-shadow] duration-150 " +
  "hover:border-ink-subtle/60 focus:border-accent focus:outline-none focus:ring-4 focus:ring-accent/15";

export function LoginPage() {
  const { signIn, status, user } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const busy = useRef(false);

  if (status === "authenticated") {
    const state = location.state as { from?: string; forUser?: number | null } | null;
    // A page saved from someone else's session is not this person's to open:
    // a student signing in after a faculty member landed on the faculty page
    // and was told they had no access.
    const theirs = state?.forUser == null || state.forUser === user?.id;
    return <Navigate to={(theirs && state?.from) || "/"} replace />;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy.current) return;
    if (!email.trim() || !password) {
      setError(new ApiError(0, "validation", "Enter your university email and password."));
      return;
    }
    busy.current = true;
    setError(null);
    setSubmitting(true);
    try {
      await signIn(email.trim(), password);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err
          : new ApiError(0, "network", "Could not reach the server. Check your connection and try again."),
      );
    } finally {
      busy.current = false;
      setSubmitting(false);
    }
  }


  return (
    <div className="flex min-h-dvh flex-col bg-canvas text-ink lg:flex-row">
      {/* ── Hero: the campus, the university, what the portal does ───────── */}
      <section className="relative hidden overflow-hidden bg-navy lg:flex lg:w-[54%] lg:min-h-dvh">
        <img
          src="/pdeu_campus.jpg"
          alt=""
          className="absolute inset-0 h-full w-full object-cover object-center"
        />
        <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-navy-deep via-navy/70 to-navy/30" />
        <EnergyGrid tone="dark" className="absolute inset-0 h-full w-full opacity-80" />
        <div aria-hidden className="absolute -left-24 bottom-10 h-72 w-72 rounded-full bg-electric/30 blur-3xl" />

        <div className="relative z-10 flex w-full flex-col justify-between p-10 xl:p-12">
          <div className="flex items-center gap-2.5">
            <CampusHubMark className="h-10 w-10 shadow-glow-accent rounded-[10px]" title="" />
            <span>
              <span className="block font-heading text-base font-semibold leading-tight text-white">CampusHub</span>
              <span className="block text-2xs font-semibold uppercase tracking-[0.14em] text-white/60">Gandhinagar, Gujarat</span>
            </span>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-xl text-white"
          >
            <p className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold text-white/90 backdrop-blur-sm">
              <Sparkles className="h-3.5 w-3.5 text-electric" aria-hidden />
              One portal for every academic workflow
            </p>
            <h1 className="mt-4 font-heading text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
              Pandit Deendayal Energy University
            </h1>
            <p className="mt-3 max-w-lg text-sm leading-relaxed text-white/75">
              Elective registration, NPTEL credit transfer, CSSI and internship evaluation,
              mentoring and campus life — for students, faculty and administration.
            </p>
            <ul className="mt-6 grid max-w-lg grid-cols-2 gap-2.5">
              {[
                [BookOpen, "Electives & minors"],
                [Briefcase, "Internships & CSSI"],
                [Users, "Mentor–mentee"],
                [ShieldCheck, "Every action audited"],
              ].map(([Icon, label]) => {
                const I = Icon as typeof BookOpen;
                return (
                  <li key={label as string} className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.06] px-3 py-2 text-xs font-medium text-white/85 backdrop-blur-sm">
                    <I className="h-4 w-4 shrink-0 text-electric" aria-hidden />
                    {label as string}
                  </li>
                );
              })}
            </ul>
          </motion.div>
        </div>
      </section>

      {/* ── Sign-in form ─────────────────────────────────────────────────── */}
      <main className="relative flex flex-1 items-center justify-center px-4 py-10 sm:px-6 lg:py-8">
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-64 bg-gradient-to-b from-surface-soft to-transparent lg:hidden" />
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
          className="relative w-full max-w-[440px] rounded-2xl border border-line bg-surface p-6 shadow-lg sm:p-8"
        >
          <div className="flex flex-col items-center text-center">
            {/* The official logo's lettering is white — it needs the navy behind it,
                or only the emblem shows on a white card. */}
            <div className="relative flex w-full justify-center overflow-hidden rounded-xl bg-brand-gradient px-5 py-4">
              <div aria-hidden className="hero-grid absolute inset-0 opacity-40" />
              <img
                src="/pdeu_logo.png"
                alt="Pandit Deendayal Energy University"
                className="relative h-12 w-auto max-w-full object-contain"
              />
            </div>
            <h2 className="mt-4 font-heading text-xl font-semibold tracking-tight text-ink">
              Sign in to CampusHub
            </h2>
            <p className="mt-1 text-sm text-ink-muted">Use your university email and password.</p>
          </div>

          <AnimatePresence initial={false}>
            {error && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="overflow-hidden"
              >
                <div className="pt-5">
                  <Alert variant="danger">{error.message}</Alert>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-sm font-medium text-ink">
                University email
              </label>
              <input
                id="login-email"
                name="email"
                spellCheck={false}
                type="email"
                inputMode="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Your university email"
                autoComplete="username"
                className={inputClass}
                required
                aria-invalid={error?.code === "validation" && !email.trim() ? true : undefined}
              />
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-sm font-medium text-ink">
                Password
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  className={`${inputClass} pr-11`}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center rounded-r-lg text-ink-subtle transition-colors hover:text-ink"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}
                </button>
              </div>
            </div>

            <Button type="submit" variant="accent" size="lg" loading={submitting} className="w-full" iconRight={!submitting && <ArrowRight className="h-4 w-4" aria-hidden />}>
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>

          <p className="mt-6 text-center text-xs text-ink-subtle">
            Pandit Deendayal Energy University · Gandhinagar
          </p>
        </motion.div>
      </main>

    </div>
  );
}
