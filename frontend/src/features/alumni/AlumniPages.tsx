import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap, MapPin, ShieldCheck } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, LinkButton } from "@/components/ui/Button";
import { Card, CardBody } from "@/components/ui/Card";
import { Checkbox, FormField, Input, Textarea } from "@/components/ui/Form";
import { PageHeader } from "@/components/ui/Misc";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { api, qs, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Page } from "@/types";

export interface AlumniProfile {
  student_id: number; name: string; program: string; department: string;
  graduation_year: number | null; personal_email: string | null; phone: string | null;
  linkedin_url: string | null; organization: string | null; job_title: string | null;
  location: string | null; tech_stack: string | null; interests: string | null; bio: string | null;
  available_for_mentoring: boolean; is_listed: boolean; share_email: boolean;
  share_phone: boolean; share_linkedin: boolean; consent_version: string; consent_text: string;
  consent_updated_at: string | null;
}
const message = (err: unknown) => err instanceof ApiError ? err.message : "Could not save. Please try again.";

export function AlumniDirectoryPage() {
  const { user } = useAuth();
  const [filters, setFilters] = useState({ q: "", graduation_year: "", mentoring: false });
  const [page, setPage] = useState(1);
  const list = useQuery({ queryKey: ["alumni-directory", user?.id, filters, page], staleTime: 0,
    queryFn: () => api.get<Page<AlumniProfile>>(`/alumni${qs({ ...filters, page })}`) });
  return <>
    <PageHeader title="Alumni network" description="Learn from graduates, discover career paths and connect through the channels they choose to share."
      actions={user?.student?.status === "GRADUATED" ? <LinkButton to="/alumni/me">My alumni profile</LinkButton> : undefined} />
    <Card><CardBody>
      <form aria-label="Find alumni" onSubmit={(e) => {
        e.preventDefault(); const f = new FormData(e.currentTarget); setPage(1);
        setFilters({ q: String(f.get("q")), graduation_year: String(f.get("year")), mentoring: f.has("mentoring") });
      }} className="flex flex-wrap items-end gap-3">
        <FormField label="Name, organization, role, skills or location"><Input type="search" name="q" maxLength={100} /></FormField>
        <FormField label="Graduation year"><Input type="number" name="year" min={1950} max={2100} /></FormField>
        <Checkbox name="mentoring" label="Available for mentoring" className="min-h-12 items-center" />
        <Button type="submit" variant="secondary">Find alumni</Button>
      </form>
    </CardBody></Card>
    <p className="my-4 text-sm text-ink-muted">For signed-in CampusHub users. Please respect each alumnus’s contact preferences.</p>
    {list.isPending ? <LoadingState rows={3} /> : list.isError ? <ErrorState message={message(list.error)} /> : <>
      {!list.data.items.length && <EmptyState title="No alumni profiles shared yet" description="Graduates appear here after they save a profile and give consent. Try another search if filters are applied." />}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{list.data.items.map((a) => <Card key={a.student_id}><CardBody className="space-y-3">
        <div className="flex items-start gap-3"><GraduationCap className="h-6 w-6 text-accent" aria-hidden /><div>
          <h2 className="font-semibold text-ink">{a.name}</h2><p className="text-xs text-ink-muted">{a.department} · {a.graduation_year ?? "Graduation year not added"}</p>
        </div></div>
        <p className="text-sm font-medium">{[a.job_title, a.organization].filter(Boolean).join(" at ") || "Career details not added"}</p>
        {a.location && <p className="flex items-center gap-1 text-xs text-ink-muted"><MapPin className="h-3 w-3" aria-hidden />{a.location}</p>}
        {a.available_for_mentoring && <Badge>Open to mentoring</Badge>}
        {a.tech_stack && <p className="text-sm"><strong>Skills:</strong> {a.tech_stack}</p>}
        {a.interests && <p className="text-sm"><strong>Can help with:</strong> {a.interests}</p>}
        {a.bio && <p className="text-sm text-ink-muted whitespace-pre-wrap break-words">{a.bio}</p>}
        <div className="flex flex-wrap gap-3 text-sm text-accent">
          {a.personal_email && <a href={`mailto:${a.personal_email}`} className="underline">Email</a>}
          {a.phone && <a href={`tel:${a.phone.replace(/[^+\d]/g, "")}`} className="underline">{a.phone}</a>}
          {a.linkedin_url && <a href={a.linkedin_url} target="_blank" rel="noopener noreferrer" className="underline">LinkedIn</a>}
          {!a.personal_email && !a.phone && !a.linkedin_url && <span className="text-ink-subtle">Contact details are private.</span>}
        </div>
      </CardBody></Card>)}</div>
      <div className="mt-5 flex items-center gap-3"><Button variant="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
        <span className="text-sm">Page {page} · {list.data.total} alumni</span>
        <Button variant="secondary" disabled={page * list.data.page_size >= list.data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
    </>}
  </>;
}

export function AlumniHomePage() {
  const { user } = useAuth();
  return <>
    <PageHeader title={`Welcome back, ${user?.full_name ?? "alumnus"}`} description="Your CampusHub alumni dashboard. Keep your career journey current and decide how juniors can connect with you." />
    <div className="grid gap-4 md:grid-cols-3">{[
      ["Your career profile", "Add your organization, role, skills and mentoring interests.", "/alumni/me", "Edit profile"],
      ["Your sharing choices", "Choose whether to appear in the directory and which contact channels to share.", "/alumni/consent", "Review consent"],
      ["Your alumni network", "Find other graduates and explore career paths.", "/alumni", "Explore alumni"],
    ].map(([title, text, path, label]) => <Card key={path}><CardBody className="space-y-3"><h2 className="font-semibold">{title}</h2><p className="text-sm text-ink-muted">{text}</p><LinkButton to={path} variant="secondary">{label}</LinkButton></CardBody></Card>)}</div>
  </>;
}

export function AlumniProfilePage({ consentOnly = false }: { consentOnly?: boolean }) {
  const { user } = useAuth();
  const profile = useQuery({ queryKey: ["alumni-own", user?.id], queryFn: () => api.get<AlumniProfile>("/alumni/me"),
    enabled: user?.student?.status === "GRADUATED", staleTime: 0 });
  if (user?.student?.status !== "GRADUATED") return <EmptyState title="For graduates" description="Your alumni profile opens after your department records your graduation. Current students can browse the alumni network." action={<LinkButton to="/alumni">Browse alumni</LinkButton>} />;
  if (profile.isPending) return <LoadingState rows={4} />;
  if (profile.isError) return <ErrorState message={message(profile.error)} />;
  return <>
    <PageHeader title={consentOnly ? "Alumni sharing consent" : "My alumni profile"}
      description={consentOnly ? "You control what juniors and other signed-in campus users can see." : "Use a personal email you can access after college. These details do not change your sign-in credentials."}
      actions={<LinkButton to={consentOnly ? "/alumni/me" : "/alumni/consent"} variant="secondary">{consentOnly ? "Edit profile" : "Sharing consent"}</LinkButton>} />
    {consentOnly ? <ConsentForm initial={profile.data} /> : <ProfileForm initial={profile.data} />}
  </>;
}

function ProfileForm({ initial }: { initial: AlumniProfile }) {
  const { user } = useAuth(); const client = useQueryClient(); const errorRef = useRef<HTMLDivElement>(null);
  const [notice, setNotice] = useState("");
  const save = useMutation({ mutationFn: (body: unknown) => api.put<AlumniProfile>("/alumni/me", body),
    onSuccess: (data) => { client.setQueryData(["alumni-own", user?.id], data); void client.invalidateQueries({ queryKey: ["alumni-directory"] }); setNotice("Profile saved. Review your sharing consent to control directory visibility."); },
    onError: () => requestAnimationFrame(() => errorRef.current?.focus()) });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setNotice(""); const form = new FormData(e.currentTarget);
    const data: Record<string, unknown> = {};
    for (const name of ["personal_email", "phone", "linkedin_url", "organization", "job_title", "location", "tech_stack", "interests", "bio"])
      data[name] = String(form.get(name) ?? "").trim() || null;
    data.graduation_year = form.get("graduation_year") ? Number(form.get("graduation_year")) : null;
    data.available_for_mentoring = form.has("available_for_mentoring"); save.mutate(data);
  }
  return <Card><CardBody><form aria-label="Alumni career profile" onSubmit={submit} className="max-w-2xl space-y-4">
    <p className="text-sm text-ink-muted">{initial.name} · {initial.program}</p>
    <FormField label="Graduation year"><Input name="graduation_year" type="number" min={1950} max={new Date().getFullYear()} defaultValue={initial.graduation_year ?? ""} /></FormField>
    <FormField label="Personal email"><Input name="personal_email" type="email" autoComplete="email" maxLength={255} defaultValue={initial.personal_email ?? ""} /></FormField>
    <FormField label="Phone number"><Input name="phone" type="tel" autoComplete="tel" maxLength={30} defaultValue={initial.phone ?? ""} /></FormField>
    <FormField label="LinkedIn profile" hint="Use https://www.linkedin.com/in/your-profile"><Input name="linkedin_url" type="url" autoCapitalize="none" spellCheck={false} maxLength={500} defaultValue={initial.linkedin_url ?? ""} /></FormField>
    {([ ["organization", "Organization", 200, "organization"], ["job_title", "Role / job title", 150, "organization-title"],
      ["location", "City / country", 150, "address-level2"], ["tech_stack", "Tech stack and skills", 500, "off"], ["interests", "Topics you can help juniors with", 500, "off"] ] as const).map(([name, label, max, autocomplete]) =>
      <FormField key={name} label={label}><Input name={name} maxLength={max} autoComplete={autocomplete} defaultValue={initial[name] ?? ""} /></FormField>)}
    <FormField label="About your journey"><Textarea name="bio" maxLength={2000} defaultValue={initial.bio ?? ""} /></FormField>
    <Checkbox name="available_for_mentoring" label="I am open to mentoring juniors" defaultChecked={initial.available_for_mentoring} />
    {save.isError && <div ref={errorRef} tabIndex={-1}><Alert variant="danger">{message(save.error)}</Alert></div>}
    {notice && <Alert variant="success">{notice}</Alert>}
    <Button type="submit" loading={save.isPending}>Save alumni profile</Button>
    <p className="text-sm text-ink-muted">Directory: {initial.is_listed ? "Visible with your selected contact channels" : "Hidden"}. <Link to="/alumni/consent" className="text-accent underline">Review sharing choices</Link></p>
  </form></CardBody></Card>;
}

function ConsentForm({ initial }: { initial: AlumniProfile }) {
  const { user } = useAuth(); const client = useQueryClient();
  const [listed, setListed] = useState(initial.is_listed); const [accepted, setAccepted] = useState(false);
  const [channels, setChannels] = useState({ share_email: initial.share_email, share_phone: initial.share_phone, share_linkedin: initial.share_linkedin });
  const [saved, setSaved] = useState(false); const errorRef = useRef<HTMLDivElement>(null);
  const save = useMutation({ mutationFn: (body: unknown) => api.put<AlumniProfile>("/alumni/me/consent", body),
    onSuccess: (data) => { client.setQueryData(["alumni-own", user?.id], data); void client.invalidateQueries({ queryKey: ["alumni-directory"] }); setListed(data.is_listed); setChannels({ share_email: data.share_email, share_phone: data.share_phone, share_linkedin: data.share_linkedin }); setAccepted(false); setSaved(true); },
    onError: () => requestAnimationFrame(() => errorRef.current?.focus()) });
  return <Card><CardBody><form aria-labelledby="consent-heading" className="max-w-2xl space-y-5" onSubmit={(e) => {
    e.preventDefault(); const form = new FormData(e.currentTarget); setSaved(false);
    save.mutate({ is_listed: listed, share_email: form.has("share_email"), share_phone: form.has("share_phone"),
      share_linkedin: form.has("share_linkedin"), accepted, version: initial.consent_version });
  }}>
    <h2 id="consent-heading" className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-5 w-5 text-accent" aria-hidden />Your choice, your network</h2>
    <p className="text-sm leading-relaxed">{initial.consent_text}</p>
    <p className="text-xs text-ink-subtle">Consent version {initial.consent_version}. {initial.consent_updated_at && `Last updated ${new Date(initial.consent_updated_at).toLocaleDateString()}.`}</p>
    <Checkbox name="is_listed" label="List my career profile in the alumni directory" checked={listed} onChange={(e) => { setListed(e.target.checked); setSaved(false); }} />
    <fieldset className="space-y-3" disabled={!listed}><legend className="mb-3 font-medium text-sm">Contact channels juniors may use</legend>
      <Checkbox name="share_email" label="Share my personal email" checked={channels.share_email} onChange={e => setChannels({ ...channels, share_email: e.target.checked })} />
      <Checkbox name="share_phone" label="Share my phone number" checked={channels.share_phone} onChange={e => setChannels({ ...channels, share_phone: e.target.checked })} />
      <Checkbox name="share_linkedin" label="Share my LinkedIn profile" checked={channels.share_linkedin} onChange={e => setChannels({ ...channels, share_linkedin: e.target.checked })} />
    </fieldset>
    {listed && <Checkbox name="accepted" label="I have read the statement above and consent to these sharing choices" required checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />}
    {save.isError && <div ref={errorRef} tabIndex={-1}><Alert variant="danger">{message(save.error)}</Alert></div>}
    {saved && <Alert variant="success">{initial.is_listed ? "Sharing choices saved." : "Your profile is hidden from the directory."}</Alert>}
    <div className="flex flex-wrap gap-3"><Button type="submit" loading={save.isPending}>Save sharing choices</Button>
      <Button type="button" variant="secondary" disabled={save.isPending} onClick={() => { setSaved(false); save.mutate({ is_listed: false, version: initial.consent_version }); }}>Withdraw all directory consent</Button></div>
    <p className="text-xs text-ink-subtle">Withdrawing keeps your saved profile private so you can update it or share again later. Professional details and your bio are included when listed; keep private details out of those fields.</p>
  </form></CardBody></Card>;
}
