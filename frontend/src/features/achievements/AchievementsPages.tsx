import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, Paperclip, Plus, Trash2, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ProtectedFileLink } from "@/components/documents/ProtectedFileLink";
import { Alert } from "@/components/ui/Alert";
import { Badge, StatusBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { FormField, Input, Select, Textarea } from "@/components/ui/Form";
import { Modal } from "@/components/ui/Modal";
import { PageHeader } from "@/components/ui/Misc";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TableWrap, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { ApiError, api, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import type { Achievement, AchievementCategory, AchievementStatus } from "@/types";

const CATEGORIES: { value: AchievementCategory; label: string }[] = [
  { value: "COMPETITION", label: "Competition" },
  { value: "HACKATHON", label: "Hackathon" },
  { value: "PUBLICATION", label: "Paper / publication" },
  { value: "SPORTS", label: "Sports" },
  { value: "CERTIFICATION", label: "Certification" },
  { value: "OTHER", label: "Other" },
];
const categoryLabel = (c: AchievementCategory) => CATEGORIES.find((x) => x.value === c)?.label ?? c;

function message(err: unknown) {
  return err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
}

function Certificate({ a }: { a: Achievement }) {
  if (!a.file_url) return null;
  return (
    <ProtectedFileLink url={a.file_url}
      className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
      <Paperclip className="h-3 w-3" aria-hidden /> {a.file_name ?? "Certificate"}
    </ProtectedFileLink>
  );
}

function AchievementCard({ a, footer }: { a: Achievement; footer?: React.ReactNode }) {
  return (
    <Card>
      <CardBody className="space-y-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="font-semibold text-ink break-words">{a.title}</p>
            <p className="text-xs text-ink-muted">
              {categoryLabel(a.category)} · {formatDate(a.achieved_on)}
              {a.student_name && <> · {a.student_name} ({a.roll_number})</>}
            </p>
          </div>
          <StatusBadge status={a.status} />
        </div>
        {a.description && <p className="text-sm text-ink-muted whitespace-pre-line">{a.description}</p>}
        <Certificate a={a} />
        {a.status !== "PENDING" && (
          <p className="text-xs text-ink-subtle">
            {a.status === "VERIFIED" ? "Verified" : "Rejected"} by {a.reviewed_by}
            {a.reviewed_at && <> on {formatDate(a.reviewed_at)}</>}
            {a.review_note && <> — “{a.review_note}”</>}
          </p>
        )}
        {footer}
      </CardBody>
    </Card>
  );
}

// ── the student ───────────────────────────────────────────────────────────
export function MyAchievementsPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const list = useQuery({ queryKey: ["achievements", "me"], queryFn: () => api.get<Achievement[]>("/achievements/me") });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/achievements/${id}`),
    onSuccess: () => { setBanner("Achievement removed."); void queryClient.invalidateQueries({ queryKey: ["achievements"] }); },
    onError: (err) => setBanner(message(err)),
  });
  const rows = list.data ?? [];
  const mentor = rows.find((r) => r.mentor_name)?.mentor_name;

  return (
    <>
      <PageHeader
        title="My Achievements"
        description={"Competitions, hackathons, papers, sports and certifications. Your faculty mentor "
          + "verifies each one" + (mentor ? ` (${mentor}).` : ".")}
        breadcrumbs={[{ label: "Academics" }, { label: "My Achievements" }]}
        actions={<Button size="sm" onClick={() => setOpen(true)} icon={<Plus className="h-3.5 w-3.5" aria-hidden />}>
          Add achievement</Button>}
      />
      {banner && <Alert variant="success" className="mb-4" onDismiss={() => setBanner(null)}>{banner}</Alert>}
      {list.isLoading ? <LoadingState rows={3} /> : list.isError ? <ErrorState onRetry={() => void list.refetch()} /> :
        rows.length === 0 ? (
          <Card><EmptyState icon={<Award className="h-6 w-6" aria-hidden />} title="No achievements yet"
            description="Add a competition, hackathon, paper, sports result or certification. Your mentor will verify it."
            action={<Button size="sm" onClick={() => setOpen(true)}>Add your first achievement</Button>} /></Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {rows.map((a) => (
              <AchievementCard key={a.id} a={a} footer={a.status === "PENDING" && (
                <div className="flex justify-end">
                  <Button size="sm" variant="ghost" loading={remove.isPending && remove.variables === a.id}
                    icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />}
                    onClick={() => { if (window.confirm(`Remove “${a.title}”?`)) remove.mutate(a.id); }}>
                    Remove</Button>
                </div>
              )} />
            ))}
          </div>
        )}
      <AddAchievementModal open={open} onClose={() => setOpen(false)}
        onSaved={() => { setOpen(false); setBanner("Achievement added — your mentor has been told."); }} />
    </>
  );
}

function AddAchievementModal({ open, onClose, onSaved }: { open: boolean; onClose: () => void; onSaved: () => void }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<AchievementCategory>("COMPETITION");
  const [date, setDate] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const today = new Date().toISOString().slice(0, 10);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      let file_id: number | null = null;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        form.append("category", "CERTIFICATE");
        file_id = (await api.upload<{ id: number }>("/files", form)).id;
      }
      await api.post("/achievements", {
        title: title.trim(), category, achieved_on: date,
        description: description.trim() || null, file_id,
      });
      void queryClient.invalidateQueries({ queryKey: ["achievements"] });
      setTitle(""); setDate(""); setDescription(""); setFile(null);
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add an achievement"
      description="Your mentor will verify it. You can change or remove it until then.">
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert variant="danger">{error}</Alert>}
        <FormField label="Title" htmlFor="ach-title" required>
          <Input id="ach-title" value={title} onChange={(e) => setTitle(e.target.value)}
            minLength={3} maxLength={200} required placeholder="e.g. Smart India Hackathon — finalist" />
        </FormField>
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Category" htmlFor="ach-category" required>
            <Select id="ach-category" value={category} onChange={(e) => setCategory(e.target.value as AchievementCategory)}>
              {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </Select>
          </FormField>
          <FormField label="Date" htmlFor="ach-date" required>
            <Input id="ach-date" type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} required />
          </FormField>
        </div>
        <FormField label="Description" htmlFor="ach-description" hint="Optional — what you did, the team, the result.">
          <Textarea id="ach-description" rows={3} maxLength={2000} value={description}
            onChange={(e) => setDescription(e.target.value)} />
        </FormField>
        <FormField label="Certificate" htmlFor="ach-file" hint="Optional — PDF or image, up to 15 MB.">
          <Input id="ach-file" type="file" accept="application/pdf,image/png,image/jpeg,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </FormField>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={busy}>Add achievement</Button>
        </div>
      </form>
    </Modal>
  );
}

// ── the mentor ────────────────────────────────────────────────────────────
export function MenteeAchievementsPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<AchievementStatus | "">("PENDING");
  const [rejecting, setRejecting] = useState<Achievement | null>(null);
  const [note, setNote] = useState("");
  const [banner, setBanner] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const list = useQuery({
    queryKey: ["achievements", "mentees", status],
    queryFn: () => api.get<Achievement[]>(`/achievements/mentees${qs({ status: status || undefined })}`),
  });
  const review = useMutation({
    mutationFn: ({ id, decision, note }: { id: number; decision: AchievementStatus; note?: string }) =>
      api.post<Achievement>(`/achievements/${id}/review`, { decision, note: note || null }),
    onSuccess: (a) => {
      setBanner({ tone: "success", text: `“${a.title}” ${a.status === "VERIFIED" ? "verified" : "rejected"}; ${a.student_name} has been told.` });
      setRejecting(null); setNote("");
      void queryClient.invalidateQueries({ queryKey: ["achievements"] });
    },
    onError: (err) => setBanner({ tone: "danger", text: message(err) }),
  });
  const rows = list.data ?? [];

  return (
    <>
      <PageHeader title="Mentee Achievements"
        description="Achievements your mentees have added. Verify the genuine ones; reject with a reason otherwise."
        breadcrumbs={[{ label: "Support" }, { label: "Mentor–Mentee", to: "/mentorship" }, { label: "Achievements" }]}
        actions={
          <Select aria-label="Show" value={status} onChange={(e) => setStatus(e.target.value as AchievementStatus | "")}>
            <option value="PENDING">Waiting for me</option>
            <option value="VERIFIED">Verified</option>
            <option value="REJECTED">Rejected</option>
            <option value="">All</option>
          </Select>
        } />
      {banner && <Alert variant={banner.tone} className="mb-4" onDismiss={() => setBanner(null)}>{banner.text}</Alert>}
      {list.isLoading ? <LoadingState rows={3} /> : list.isError ? <ErrorState onRetry={() => void list.refetch()} /> :
        rows.length === 0 ? (
          <Card><EmptyState icon={<Award className="h-6 w-6" aria-hidden />}
            title={status === "PENDING" ? "Nothing waiting for you" : "No achievements here"}
            description="When one of your mentees adds an achievement, it appears here for you to verify." /></Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {rows.map((a) => (
              <AchievementCard key={a.id} a={a} footer={a.status === "PENDING" && (
                <div className="flex justify-end gap-2">
                  <Button size="sm" variant="secondary" icon={<XCircle className="h-3.5 w-3.5" aria-hidden />}
                    onClick={() => { setRejecting(a); setNote(""); }}>Reject</Button>
                  <Button size="sm" icon={<CheckCircle2 className="h-3.5 w-3.5" aria-hidden />}
                    loading={review.isPending && review.variables?.id === a.id}
                    onClick={() => review.mutate({ id: a.id, decision: "VERIFIED" })}>Verify</Button>
                </div>
              )} />
            ))}
          </div>
        )}
      <Modal open={rejecting !== null} onClose={() => setRejecting(null)} title="Reject this achievement"
        description={rejecting ? `“${rejecting.title}” — ${rejecting.student_name}. Tell them why.` : undefined}>
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          if (rejecting) review.mutate({ id: rejecting.id, decision: "REJECTED", note });
        }}>
          <FormField label="Reason" htmlFor="ach-reason" required>
            <Textarea id="ach-reason" rows={3} required minLength={3} maxLength={1000}
              value={note} onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. The certificate does not show your name." />
          </FormField>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setRejecting(null)}>Cancel</Button>
            <Button type="submit" variant="danger" loading={review.isPending}>Reject</Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

// ── the HoD (read-only) and the registrar ─────────────────────────────────
export function DepartmentAchievementsPage() {
  const { user } = useAuth();
  const isRegistrar = Boolean(user?.roles?.includes("SUPER_ADMIN"));
  const [status, setStatus] = useState<AchievementStatus | "">("");
  const [category, setCategory] = useState<AchievementCategory | "">("");
  const [semester, setSemester] = useState("");
  const list = useQuery({
    queryKey: ["achievements", "department", status, category, semester],
    queryFn: () => api.get<Achievement[]>(`/achievements/department${qs({
      status: status || undefined, category: category || undefined, semester: semester || undefined,
      department_code: isRegistrar ? "ICT" : undefined,
    })}`),
  });
  const rows = list.data ?? [];
  const count = (s: AchievementStatus) => rows.filter((r) => r.status === s).length;

  return (
    <>
      <PageHeader title="Department Achievements"
        description="Every student achievement in the department and its mentor's decision. Read-only — mentors verify."
        breadcrumbs={[{ label: "Department" }, { label: "Achievements" }]} />
      <Card>
        <CardHeader title={`${rows.length} achievement${rows.length === 1 ? "" : "s"}`}
          description={`${count("VERIFIED")} verified · ${count("PENDING")} waiting · ${count("REJECTED")} rejected`}
          action={
            <div className="flex flex-wrap gap-2">
              <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as AchievementStatus | "")}>
                <option value="">All statuses</option>
                <option value="PENDING">Waiting</option>
                <option value="VERIFIED">Verified</option>
                <option value="REJECTED">Rejected</option>
              </Select>
              <Select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value as AchievementCategory | "")}>
                <option value="">All categories</option>
                {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
              </Select>
              <Select aria-label="Semester" value={semester} onChange={(e) => setSemester(e.target.value)}>
                <option value="">All semesters</option>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => <option key={n} value={n}>Semester {n}</option>)}
              </Select>
            </div>
          } />
        {list.isLoading ? <LoadingState rows={4} /> : list.isError ? <ErrorState onRetry={() => void list.refetch()} /> :
          rows.length === 0 ? (
            <EmptyState compact icon={<Award className="h-6 w-6" aria-hidden />} title="No achievements match"
              description="Students' achievements appear here once they add them." />
          ) : (
            <TableWrap>
              <table className="w-full text-sm">
                <THead>
                  <TR><TH>Student</TH><TH>Achievement</TH><TH>Category</TH><TH>Date</TH><TH>Mentor</TH><TH>Status</TH></TR>
                </THead>
                <TBody>
                  {rows.map((a) => (
                    <TR key={a.id}>
                      <TD><div className="font-medium">{a.student_name}</div>
                        <div className="text-xs text-ink-muted">{a.roll_number} · Sem {a.semester}</div></TD>
                      <TD><div className="min-w-[14rem] max-w-sm break-words">{a.title}</div><Certificate a={a} /></TD>
                      <TD><Badge>{categoryLabel(a.category)}</Badge></TD>
                      <TD className="whitespace-nowrap">{formatDate(a.achieved_on)}</TD>
                      <TD className="text-xs">{a.mentor_name ?? "—"}</TD>
                      <TD><StatusBadge status={a.status} />
                        {a.review_note && <div className="mt-1 max-w-[14rem] text-xs text-ink-subtle">“{a.review_note}”</div>}</TD>
                    </TR>
                  ))}
                </TBody>
              </table>
            </TableWrap>
          )}
      </Card>
    </>
  );
}
