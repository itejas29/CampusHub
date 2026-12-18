import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, LinkButton } from "@/components/ui/Button";
import { Card, CardBody } from "@/components/ui/Card";
import { FormField, Input, Select, Textarea } from "@/components/ui/Form";
import { PageHeader } from "@/components/ui/Misc";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { api, ApiError, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Page } from "@/types";

interface StudentMatch { id: number; name: string; roll_number: string; department: string; semester: number; mentor_name: string | null }
interface Concern {
  id: number; student_id: number; student_name: string; roll_number: string; semester: number;
  department: string; title: string; category: string; description: string; occurred_on: string;
  status: string; version: number; reporter_name: string; mentor_name: string;
  coordinator_name: string | null; hod_name: string | null; created_at: string;
  allowed_actions: string[]; can_open_student_profile: boolean;
  coordinators: { id: number; name: string }[];
  events: { id: number; action: string; from_status: string | null; to_status: string; note: string | null; actor: string; created_at: string }[];
}
const label = (v: string) => v.toLowerCase().replaceAll("_", " ");
const message = (e: unknown) => e instanceof ApiError ? e.message : "Could not complete the request. Please try again.";

export function ConcernsPage() {
  const { user } = useAuth(); const [page, setPage] = useState(1);
  const list = useQuery({ queryKey: ["concerns", user?.id, page], staleTime: 0,
    queryFn: () => api.get<Page<Concern>>(`/concerns${qs({ page })}`) });
  return <>
    <PageHeader title="Student concerns" description="Raise factual concerns and follow the confidential review: faculty → assigned mentor → Mentor–Mentee coordinator → HoD."
      actions={<LinkButton to="/concerns/new">Raise a concern</LinkButton>} />
    <Alert title="Private review">A report is an allegation for review, not a disciplinary finding. Only reports you raised or cases handed to you appear here. Academic status is not changed by this workflow.</Alert>
    <div className="mt-5 space-y-3">
      {list.isPending ? <LoadingState rows={3} /> : list.isError ? <ErrorState message={message(list.error)} /> : <>
        {!list.data.items.length && <EmptyState title="No concerns in your inbox" description="New cases appear when you raise a concern or receive a handoff." />}
        {list.data.items.map((c) => <Card key={c.id}><CardBody className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1"><Link className="font-semibold text-accent hover:underline" to={`/concerns/${c.id}`}>#{c.id} · {c.title}</Link>
            <p className="text-sm text-ink-muted">{c.student_name} · {c.roll_number} · {c.department} · Semester {c.semester}</p>
            <p className="text-xs text-ink-subtle">Reported by {c.reporter_name} · {new Date(c.created_at).toLocaleDateString()}</p></div>
          <div className="flex items-center gap-2"><Badge>{label(c.status)}</Badge>{c.allowed_actions.length > 0 && <Badge>Needs your review</Badge>}</div>
        </CardBody></Card>)}
        <div className="flex items-center gap-3"><Button variant="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><span className="text-sm">Page {page} · {list.data.total} cases</span>
          <Button variant="secondary" disabled={page * list.data.page_size >= list.data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
      </>}
    </div>
  </>;
}

export function NewConcernPage() {
  const { user } = useAuth(); const navigate = useNavigate(); const client = useQueryClient();
  const [search, setSearch] = useState(""); const [studentId, setStudentId] = useState("");
  const errorRef = useRef<HTMLDivElement>(null);
  const students = useQuery({ queryKey: ["concern-students", user?.id, search], enabled: search.length >= 2,
    queryFn: () => api.get<StudentMatch[]>(`/concerns/students${qs({ q: search })}`) });
  const create = useMutation({ mutationFn: (body: unknown) => api.post<Concern>("/concerns", body),
    onSuccess: (c) => { void client.invalidateQueries({ queryKey: ["concerns"] }); navigate(`/concerns/${c.id}`); },
    onError: () => requestAnimationFrame(() => errorRef.current?.focus()) });
  const selected = students.data?.find((s) => String(s.id) === studentId);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const form = new FormData(e.currentTarget);
    create.mutate({ student_id: Number(studentId), title: form.get("title"), category: form.get("category"),
      occurred_on: form.get("occurred_on"), description: form.get("description") });
  }
  return <>
    <PageHeader title="Raise a student concern" description="Record what you observed, when it happened and why a review is needed. The student's assigned mentor receives it first." actions={<LinkButton to="/concerns" variant="secondary">Back to inbox</LinkButton>} />
    <Card><CardBody className="max-w-3xl space-y-5">
      <form aria-label="Find student for concern" className="flex items-end gap-3" onSubmit={(e) => {
        e.preventDefault(); setStudentId(""); setSearch(String(new FormData(e.currentTarget).get("q") ?? "").trim());
      }}>
        <FormField label="Find student by name or roll number" required><Input name="q" type="search" required minLength={2} maxLength={100} /></FormField>
        <Button type="submit" variant="secondary">Find student</Button>
      </form>
      {students.isFetching && <p role="status">Searching students…</p>}
      {students.isError && <Alert variant="danger">{message(students.error)}</Alert>}
      {search && students.data?.length === 0 && <Alert>No active students match. Try a roll number.</Alert>}
      <form aria-label="New student concern" className="space-y-4" onSubmit={submit}>
        <FormField label="Student" required><Select name="student_id" value={studentId} required onChange={(e) => setStudentId(e.target.value)}>
          <option value="">Select a search result…</option>{students.data?.map((s) => <option value={s.id} key={s.id}>{s.name} · {s.roll_number} · {s.department}</option>)}
        </Select></FormField>
        {selected && <Alert title={`Semester ${selected.semester} · ${selected.department}`}>{selected.mentor_name ? `Assigned mentor: ${selected.mentor_name}.` : "No assigned mentor. Ask the department to assign one before submitting this report."}</Alert>}
        <FormField label="Concern title" required><Input name="title" required minLength={5} maxLength={200} /></FormField>
        <FormField label="Category" required><Select name="category" required defaultValue="DISCIPLINE">
          <option value="DISCIPLINE">Disciplinary concern</option><option value="ATTENDANCE">Attendance</option>
          <option value="ACADEMIC_SUPPORT">Academic support</option><option value="WELLBEING">Wellbeing</option><option value="OTHER">Other</option>
        </Select></FormField>
        <FormField label="Incident date" required><Input name="occurred_on" type="date" required max={new Date().toLocaleDateString("en-CA")} /></FormField>
        <FormField label="Factual description" hint="Include the context and observations. Avoid unnecessary personal information or conclusions about guilt." required>
          <Textarea name="description" required minLength={20} maxLength={5000} rows={6} />
        </FormField>
        {create.isError && <div ref={errorRef} tabIndex={-1}><Alert variant="danger">{message(create.error)}</Alert></div>}
        <Button type="submit" loading={create.isPending}>Send to assigned mentor</Button>
      </form>
    </CardBody></Card>
  </>;
}

export function ConcernDetailPage() {
  const { caseId } = useParams(); const { user } = useAuth();
  const detail = useQuery({ queryKey: ["concern-detail", user?.id, caseId], staleTime: 0,
    queryFn: () => api.get<Concern>(`/concerns/${caseId}`) });
  if (detail.isPending) return <LoadingState rows={4} />;
  if (detail.isError) return <ErrorState message={message(detail.error)} />;
  const c = detail.data;
  return <>
    <PageHeader title={`Concern #${c.id}: ${c.title}`} description={`${c.student_name} · ${c.roll_number} · ${c.department} · Semester ${c.semester}`}
      actions={<LinkButton to="/concerns" variant="secondary">Back to inbox</LinkButton>} />
    <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(18rem,1fr)]"><div className="space-y-5">
      <Card><CardBody className="space-y-3"><Badge>{label(c.status)}</Badge>
        <p className="text-sm text-ink-muted">{label(c.category)} · Incident {c.occurred_on} · Reported by {c.reporter_name}</p>
        <p className="whitespace-pre-wrap break-words text-sm">{c.description}</p>
        {c.can_open_student_profile && <Link to={`/people/students/${c.student_id}`} className="text-accent underline text-sm">Open student profile</Link>}
      </CardBody></Card>
      <Card><CardBody><h2 className="mb-4 font-semibold">Review history</h2><ol className="space-y-4">{c.events.map((event) => <li key={event.id} className="border-l-2 border-line pl-4">
        <p className="text-sm font-medium capitalize">{label(event.action)} · {event.actor}</p>
        <p className="text-xs text-ink-subtle">{new Date(event.created_at).toLocaleString()} → {label(event.to_status)}</p>
        <p className="mt-1 whitespace-pre-wrap break-words text-sm text-ink-muted">{event.note ?? "Review note visible to case handlers only."}</p>
      </li>)}</ol></CardBody></Card>
    </div><div className="space-y-5"><Card><CardBody className="space-y-2 text-sm"><h2 className="font-semibold">Review route</h2>
      <p>Mentor: {c.mentor_name}</p><p>Coordinator: {c.coordinator_name ?? "Awaiting mentor handoff"}</p><p>HoD: {c.hod_name ?? "Awaiting coordinator handoff"}</p>
      <p className="text-xs text-ink-muted">Confidential case. No academic penalty or student-status change is applied by these controls.</p>
    </CardBody></Card>
      {c.allowed_actions.length > 0 ? <ReviewForm key={c.version} concern={c} /> : <Alert>This case is waiting for its current handler, or is closed. You have no action at this stage.</Alert>}
    </div></div>
  </>;
}

function ReviewForm({ concern: c }: { concern: Concern }) {
  const { user } = useAuth(); const client = useQueryClient(); const [verb, setVerb] = useState(c.allowed_actions[0]);
  const errorRef = useRef<HTMLDivElement>(null);
  const update = useMutation({ mutationFn: (body: unknown) => api.post<Concern>(`/concerns/${c.id}/actions`, body),
    onSuccess: (data) => { client.setQueryData(["concern-detail", user?.id, String(c.id)], data);
      void client.invalidateQueries({ queryKey: ["concerns"] }); },
    onError: () => requestAnimationFrame(() => errorRef.current?.focus()) });
  const destination = c.status === "MENTOR_REVIEW" ? "coordinator" : "HoD";
  const actionLabel = (v: string) => v === "FORWARD" ? `Forward to ${destination}` : v === "RETURN" ? "Return for clarification" : v === "RESOLVE" ? "Close as resolved" : "Dismiss concern";
  return <Card><CardBody><form aria-label="Review concern" className="space-y-4" onSubmit={(e) => {
    e.preventDefault(); const form = new FormData(e.currentTarget);
    update.mutate({ action: verb, note: form.get("note"), expected_version: c.version,
      coordinator_faculty_id: form.get("coordinator") ? Number(form.get("coordinator")) : null });
  }}><h2 className="font-semibold">Your review</h2>
    <fieldset className="space-y-2"><legend className="mb-2 text-sm font-medium">Next action</legend>{c.allowed_actions.map((v) => <label className="flex items-center gap-2 min-h-10 text-sm" key={v}>
      <input type="radio" name="action" value={v} checked={verb === v} onChange={() => setVerb(v)} />{actionLabel(v)}
    </label>)}</fieldset>
    {c.status === "MENTOR_REVIEW" && verb === "FORWARD" && <>
      <FormField label="Mentor–Mentee coordinator" required><Select name="coordinator" required defaultValue=""><option value="">Choose a coordinator…</option>{c.coordinators.map((f) => <option value={f.id} key={f.id}>{f.name}</option>)}</Select></FormField>
      {!c.coordinators.length && <Alert variant="warning">No active Mentor–Mentee coordinator is appointed for this department. Ask the HoD to appoint one before forwarding.</Alert>}
    </>}
    <FormField label="Review note" required><Textarea name="note" required minLength={10} maxLength={3000} rows={5} /></FormField>
    {update.isError && <div ref={errorRef} tabIndex={-1}><Alert variant="danger">{message(update.error)} <Button type="button" variant="ghost" size="sm" onClick={() => { void client.invalidateQueries({ queryKey: ["concern-detail"] }); }}>Reload case</Button></Alert></div>}
    <Button type="submit" loading={update.isPending}>{actionLabel(verb)}</Button>
  </form></CardBody></Card>;
}
