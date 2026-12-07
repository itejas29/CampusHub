import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, ArrowRight, CheckCircle2, GraduationCap, ShieldAlert, TrendingUp, Users,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert } from "@/components/ui/Alert";
import { Badge, StatusBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardFooter, CardHeader } from "@/components/ui/Card";
import { Checkbox, FormActions, FormField, Input, Select } from "@/components/ui/Form";
import { Avatar, PageHeader, SearchInput } from "@/components/ui/Misc";
import { Modal } from "@/components/ui/Modal";
import { StatGrid, StatTile } from "@/components/ui/StatTile";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TBody, TD, TH, THead, TR, TableEmpty, TableWrap } from "@/components/ui/Table";
import { ApiError, api, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { roman } from "@/lib/utils";
import type { PromotionCandidate, PromotionResult, PromotionRoster, PromotionSummary } from "@/types";

type StatusFilter = "all" | "eligible" | "held";

export function SemesterPromotionPage() {
  const { hasRole } = useAuth();
  const isSuperAdmin = hasRole("SUPER_ADMIN");
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialDept = searchParams.get("department_id") ?? "";
  const [departmentId, setDepartmentId] = useState(initialDept);
  const [fromSemester, setFromSemester] = useState<number>(3);
  const [semesterInitialized, setSemesterInitialized] = useState(false);
  const [programId, setProgramId] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  // Student IDs manually unchecked/held back in the current promotion batch.
  const [heldIds, setHeldIds] = useState<Set<number>>(new Set());
  const [markHeldAsYearBack, setMarkHeldAsYearBack] = useState(false);
  const [holdReason, setHoldReason] = useState("");
  const [graduateFinalSemester, setGraduateFinalSemester] = useState(true);

  // Modal state for flagging/clearing Year Back on an individual student.
  const [yearBackTarget, setYearBackTarget] = useState<PromotionCandidate | null>(null);
  const [yearBackNote, setYearBackNote] = useState("");

  // Preview & confirm promotion modal state.
  const [previewResult, setPreviewResult] = useState<PromotionResult | null>(null);
  const [lastResult, setLastResult] = useState<PromotionResult | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const summary = useQuery({
    queryKey: ["promotion-summary", departmentId || "default"],
    queryFn: () =>
      api.get<PromotionSummary>(
        `/admin/promotions/summary${qs({ department_id: departmentId || undefined })}`,
      ),
  });

  const resolvedDeptId = summary.data?.department.id;

  // Pick the first semester that actually has active students on initial load.
  useEffect(() => {
    if (!summary.data || semesterInitialized) return;
    const populated = summary.data.semesters.find((s) => s.active_count > 0);
    if (populated) setFromSemester(populated.semester);
    setSemesterInitialized(true);
  }, [summary.data, semesterInitialized]);

  // Clear manual holds when switching department, semester, or programme.
  useEffect(() => {
    setHeldIds(new Set());
    setMarkHeldAsYearBack(false);
    setHoldReason("");
  }, [resolvedDeptId, fromSemester, programId]);

  const roster = useQuery({
    queryKey: ["promotion-candidates", resolvedDeptId, fromSemester, programId],
    enabled: Boolean(resolvedDeptId),
    queryFn: () =>
      api.get<PromotionRoster>(
        `/admin/promotions/candidates${qs({
          department_id: resolvedDeptId,
          from_semester: fromSemester,
          program_id: programId || undefined,
        })}`,
      ),
  });

  const yearBackMutation = useMutation({
    mutationFn: (payload: { student_ids: number[]; is_year_back: boolean; reason?: string | null }) =>
      api.post("/admin/promotions/year-back", payload),
    onSuccess: () => {
      setActionError(null);
      setYearBackTarget(null);
      setYearBackNote("");
      qc.invalidateQueries({ queryKey: ["promotion-summary"] });
      qc.invalidateQueries({ queryKey: ["promotion-candidates"] });
      qc.invalidateQueries({ queryKey: ["students"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "Could not update year-back status.");
    },
  });

  const previewMutation = useMutation({
    mutationFn: () =>
      api.post<PromotionResult>("/admin/promotions/promote", {
        department_id: resolvedDeptId,
        from_semester: fromSemester,
        program_id: programId ? Number(programId) : null,
        hold_student_ids: Array.from(heldIds),
        mark_held_as_year_back: markHeldAsYearBack,
        hold_reason: holdReason.trim() || null,
        graduate_final_semester: graduateFinalSemester,
        dry_run: true,
      }),
    onSuccess: (res) => {
      setActionError(null);
      setPreviewResult(res);
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "Could not preview promotion.");
    },
  });

  const promoteMutation = useMutation({
    mutationFn: () =>
      api.post<PromotionResult>("/admin/promotions/promote", {
        department_id: resolvedDeptId,
        from_semester: fromSemester,
        program_id: programId ? Number(programId) : null,
        hold_student_ids: Array.from(heldIds),
        mark_held_as_year_back: markHeldAsYearBack,
        hold_reason: holdReason.trim() || null,
        graduate_final_semester: graduateFinalSemester,
        dry_run: false,
      }),
    onSuccess: (res) => {
      setActionError(null);
      setPreviewResult(null);
      setLastResult(res);
      setHeldIds(new Set());
      setMarkHeldAsYearBack(false);
      setHoldReason("");
      qc.invalidateQueries({ queryKey: ["promotion-summary"] });
      qc.invalidateQueries({ queryKey: ["promotion-candidates"] });
      qc.invalidateQueries({ queryKey: ["students"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "Could not promote students.");
    },
  });

  const candidates = roster.data?.candidates ?? [];

  const counts = useMemo(() => {
    let eligibleToPromote = 0;
    let willGraduate = 0;
    let yearBack = 0;
    let manualHold = 0;
    let inactive = 0;

    for (const c of candidates) {
      if (c.status !== "ACTIVE") {
        inactive += 1;
      } else if (c.is_year_back) {
        yearBack += 1;
      } else if (heldIds.has(c.id)) {
        manualHold += 1;
      } else if (c.will_graduate) {
        willGraduate += 1;
      } else {
        eligibleToPromote += 1;
      }
    }
    return { eligibleToPromote, willGraduate, yearBack, manualHold, inactive };
  }, [candidates, heldIds]);

  const filteredCandidates = useMemo(() => {
    const q = search.trim().toLowerCase();
    return candidates.filter((c) => {
      if (q) {
        const hit =
          c.full_name.toLowerCase().includes(q) ||
          c.roll_number.toLowerCase().includes(q) ||
          c.email.toLowerCase().includes(q);
        if (!hit) return false;
      }
      if (statusFilter === "eligible") {
        return c.eligible_for_promotion && !heldIds.has(c.id);
      }
      if (statusFilter === "held") {
        return c.is_year_back || heldIds.has(c.id) || c.status !== "ACTIVE";
      }
      return true;
    });
  }, [candidates, search, statusFilter, heldIds]);

  const toggleHold = (id: number) => {
    setHeldIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const holdAllWithBacklogs = () => {
    const withBacklogs = candidates
      .filter((c) => c.eligible_for_promotion && c.backlog_count > 0)
      .map((c) => c.id);
    setHeldIds(new Set(withBacklogs));
  };

  if (summary.isLoading) return <LoadingState rows={5} />;
  if (summary.error || !summary.data) {
    return (
      <ErrorState
        message={summary.error instanceof Error ? summary.error.message : undefined}
        onRetry={() => summary.refetch()}
      />
    );
  }

  const dept = summary.data.department;
  const maxSemester = Math.max(...summary.data.semesters.map((s) => s.semester), 8);
  const isFinalSemester = candidates.some((c) => c.will_graduate);
  const totalAdvancing = counts.eligibleToPromote + counts.willGraduate;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Semester promotion"
        description="Promote a semester cohort to the next semester while stopping students flagged with a year back or held back manually."
        breadcrumbs={[{ label: "Administration" }, { label: "Semester promotion" }]}
        meta={
          <>
            <Badge tone="brand" className="font-mono">{dept.code}</Badge>
            <Badge tone="neutral">{dept.name}</Badge>
          </>
        }
        actions={
          isSuperAdmin && summary.data.departments.length > 1 && (
            <div className="w-56">
              <Select
                aria-label="Department"
                value={String(dept.id)}
                onChange={(e) => {
                  const next = e.target.value;
                  setDepartmentId(next);
                  setProgramId("");
                  setSemesterInitialized(false);
                  setLastResult(null);
                  setSearchParams(next ? { department_id: next } : {});
                }}
              >
                {summary.data.departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </Select>
            </div>
          )
        }
      />

      {actionError && (
        <Alert variant="danger" title="Action could not be completed">
          {actionError}
        </Alert>
      )}

      {lastResult && (
        <Alert variant="success" title="Semester promotion completed">
          <strong>{lastResult.department.code} · Semester {roman(lastResult.from_semester)}</strong>:{" "}
          {lastResult.promoted_count} promoted
          {lastResult.graduated_count > 0 ? `, ${lastResult.graduated_count} graduated` : ""},{" "}
          {lastResult.held_year_back_count + lastResult.held_manual_count} held back in Semester{" "}
          {roman(lastResult.from_semester)}.
        </Alert>
      )}

      {/* Semester selector strip */}
      <Card>
        <CardHeader
          title="1. Choose semester to promote"
          description="Select a semester cohort. Year-back counts show students currently blocked from advancing."
          icon={<TrendingUp className="h-4 w-4 text-ink-subtle" aria-hidden />}
        />
        <CardBody>
          <div className="grid gap-2.5 sm:grid-cols-2 md:grid-cols-4">
            {summary.data.semesters.map((bucket) => {
              const selected = bucket.semester === fromSemester;
              const isFinal = bucket.semester >= maxSemester;
              return (
                <button
                  key={bucket.semester}
                  type="button"
                  onClick={() => {
                    setFromSemester(bucket.semester);
                    setLastResult(null);
                  }}
                  className={`cursor-pointer rounded-lg border p-3 text-left transition-colors ${
                    selected
                      ? "border-accent bg-accent-soft/60 ring-2 ring-accent/20"
                      : "border-line bg-surface hover:border-line-strong hover:bg-surface-muted/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-heading text-sm font-semibold text-ink">
                      Sem {roman(bucket.semester)}{" "}
                      <span className="font-normal text-ink-subtle">
                        → {isFinal ? "Graduated" : `Sem ${roman(bucket.semester + 1)}`}
                      </span>
                    </span>
                    {bucket.year_back_count > 0 && (
                      <Badge tone="danger">{bucket.year_back_count} YB</Badge>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-ink-muted tabular-nums">
                    {bucket.active_count} active · {bucket.eligible_count} eligible
                  </p>
                </button>
              );
            })}
          </div>
        </CardBody>
      </Card>

      {/* Live summary tiles */}
      <StatGrid>
        <StatTile
          label={isFinalSemester ? "Eligible to promote / graduate" : "Eligible to promote"}
          value={totalAdvancing}
          hint={`From Sem ${roman(fromSemester)}`}
          icon={GraduationCap}
          tone="success"
        />
        <StatTile
          label="Year-back holds"
          value={counts.yearBack}
          hint="Blocked until cleared"
          icon={ShieldAlert}
          tone={counts.yearBack > 0 ? "danger" : "neutral"}
        />
        <StatTile
          label="Held back (this run)"
          value={counts.manualHold}
          hint="Unchecked in table below"
          icon={AlertTriangle}
          tone={counts.manualHold > 0 ? "warning" : "neutral"}
        />
        <StatTile
          label="Inactive / skipped"
          value={counts.inactive}
          hint="On leave, withdrawn or graduated"
          icon={Users}
          tone="neutral"
        />
      </StatGrid>

      {/* Roster & Year-back controls */}
      <Card>
        <CardHeader
          title={`2. Review Semester ${roman(fromSemester)} students`}
          description="Uncheck any student to hold them back for this promotion, or mark a persistent Year Back so they are blocked automatically."
          icon={<Users className="h-4 w-4 text-ink-subtle" aria-hidden />}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder="Name or roll number"
                className="w-full sm:w-52"
              />
              {summary.data.programs.length > 1 && (
                <Select
                  aria-label="Filter by programme"
                  value={programId}
                  onChange={(e) => setProgramId(e.target.value)}
                  className="w-full sm:w-44"
                >
                  <option value="">All programmes</option>
                  {summary.data.programs.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.name}
                    </option>
                  ))}
                </Select>
              )}
              <Select
                aria-label="Filter by eligibility"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
                className="w-full sm:w-40"
              >
                <option value="all">All ({candidates.length})</option>
                <option value="eligible">Eligible ({totalAdvancing})</option>
                <option value="held">
                  Held / Year back ({counts.yearBack + counts.manualHold + counts.inactive})
                </option>
              </Select>
            </div>
          }
        />

        {roster.isLoading ? (
          <LoadingState rows={6} />
        ) : roster.error ? (
          <ErrorState onRetry={() => roster.refetch()} compact />
        ) : candidates.length === 0 ? (
          <EmptyState
            compact
            title={`No students in ${dept.code} Semester ${roman(fromSemester)}`}
            description="Choose another semester above to promote its cohort."
          />
        ) : (
          <>
            {candidates.some((c) => c.eligible_for_promotion && c.backlog_count > 0) && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface-muted/40 px-5 py-2.5 text-xs text-ink-muted">
                <span>
                  Students with active backlogs are present in this semester. You can hold them back individually or in one click.
                </span>
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="secondary" onClick={holdAllWithBacklogs}>
                    Hold students with backlogs
                  </Button>
                  {heldIds.size > 0 && (
                    <Button size="sm" variant="ghost" onClick={() => setHeldIds(new Set())}>
                      Reset manual holds
                    </Button>
                  )}
                </div>
              </div>
            )}

            <TableWrap>
              <THead>
                <TH width="7%">Promote</TH>
                <TH width="24%">Student</TH>
                <TH width="11%">Roll no.</TH>
                <TH width="10%">Programme</TH>
                <TH width="7%">Div</TH>
                <TH width="8%" align="right">CPI</TH>
                <TH width="8%" align="right">Backlogs</TH>
                <TH width="13%">Standing</TH>
                <TH width="12%" align="right">Year back</TH>
              </THead>
              <TBody>
                {filteredCandidates.length === 0 ? (
                  <TableEmpty colSpan={9}>No students match this filter.</TableEmpty>
                ) : (
                  filteredCandidates.map((student) => {
                    const checked = student.eligible_for_promotion && !heldIds.has(student.id);
                    const manuallyHeld = student.eligible_for_promotion && heldIds.has(student.id);
                    return (
                      <TR
                        key={student.id}
                        className={
                          student.is_year_back
                            ? "bg-danger-soft/20"
                            : manuallyHeld
                            ? "bg-warning-soft/25"
                            : undefined
                        }
                      >
                        <TD>
                          <Checkbox
                            aria-label={`Promote ${student.full_name}`}
                            label=""
                            checked={checked}
                            disabled={!student.eligible_for_promotion}
                            onChange={() => toggleHold(student.id)}
                          />
                        </TD>
                        <TD>
                          <div className="flex items-center gap-2.5">
                            <Avatar name={student.full_name} src={student.avatar_url} size="sm" />
                            <div className="min-w-0">
                              <Link
                                to={`/people/students/${student.id}`}
                                className="truncate font-medium text-ink hover:text-brand hover:underline"
                              >
                                {student.full_name}
                              </Link>
                              <p className="truncate text-2xs text-ink-subtle">{student.email}</p>
                            </div>
                          </div>
                        </TD>
                        <TD className="font-mono text-xs tabular">{student.roll_number}</TD>
                        <TD className="text-xs text-ink-muted">{student.program_code ?? "—"}</TD>
                        <TD className="text-xs">{student.division ?? "—"}</TD>
                        <TD align="right" className="tabular text-xs font-medium">
                          {student.cpi?.toFixed(2) ?? "—"}
                        </TD>
                        <TD align="right">
                          {student.backlog_count > 0 ? (
                            <Badge tone="warning">{student.backlog_count}</Badge>
                          ) : (
                            <span className="text-ink-subtle">0</span>
                          )}
                        </TD>
                        <TD>
                          <div className="flex flex-col items-start gap-1">
                            {student.status !== "ACTIVE" ? (
                              <StatusBadge status={student.status} />
                            ) : student.is_year_back ? (
                              <>
                                <Badge tone="danger">Year back</Badge>
                                {student.year_back_reason && (
                                  <span className="max-w-[160px] truncate text-2xs text-ink-subtle" title={student.year_back_reason}>
                                    {student.year_back_reason}
                                  </span>
                                )}
                              </>
                            ) : manuallyHeld ? (
                              <Badge tone="warning">Held back</Badge>
                            ) : student.will_graduate ? (
                              <Badge tone="info">Graduates</Badge>
                            ) : (
                              <Badge tone="success">
                                → Sem {roman(student.target_semester ?? student.current_semester + 1)}
                              </Badge>
                            )}
                          </div>
                        </TD>
                        <TD align="right">
                          {student.status === "ACTIVE" && (
                            student.is_year_back ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={yearBackMutation.isPending}
                                onClick={() =>
                                  yearBackMutation.mutate({
                                    student_ids: [student.id],
                                    is_year_back: false,
                                  })
                                }
                              >
                                Clear hold
                              </Button>
                            ) : (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => {
                                  setYearBackTarget(student);
                                  setYearBackNote("");
                                }}
                              >
                                Mark year back
                              </Button>
                            )
                          )}
                        </TD>
                      </TR>
                    );
                  })
                )}
              </TBody>
            </TableWrap>

            {/* Footer controls for manual holds & execute */}
            <CardFooter className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div className="space-y-3">
                {heldIds.size > 0 && (
                  <div className="space-y-2 rounded-lg border border-warning/30 bg-warning-soft/30 p-3">
                    <Checkbox
                      label={`Also flag these ${heldIds.size} held-back student(s) as Year Back`}
                      description="If checked, they will remain blocked from future semester promotions until cleared."
                      checked={markHeldAsYearBack}
                      onChange={(e) => setMarkHeldAsYearBack(e.target.checked)}
                    />
                    <Input
                      aria-label="Hold reason"
                      placeholder="Optional reason (e.g. Excess backlogs / Year back 2026)"
                      value={holdReason}
                      maxLength={250}
                      onChange={(e) => setHoldReason(e.target.value)}
                    />
                  </div>
                )}
                {isFinalSemester && (
                  <Checkbox
                    label="Mark passing final-semester students as Graduated"
                    description="Students completing their final semester transition to Graduated; held-back students stay active in this semester."
                    checked={graduateFinalSemester}
                    onChange={(e) => setGraduateFinalSemester(e.target.checked)}
                  />
                )}
              </div>

              <Button
                variant="primary"
                disabled={
                  previewMutation.isPending ||
                  promoteMutation.isPending ||
                  (totalAdvancing === 0 && !(heldIds.size > 0 && markHeldAsYearBack))
                }
                icon={<ArrowRight className="h-4 w-4" aria-hidden />}
                onClick={() => previewMutation.mutate()}
              >
                {previewMutation.isPending
                  ? "Checking cohort…"
                  : `Promote ${totalAdvancing} student${totalAdvancing === 1 ? "" : "s"}`}
              </Button>
            </CardFooter>
          </>
        )}
      </Card>

      {/* Mark Year Back modal */}
      <Modal
        open={Boolean(yearBackTarget)}
        onClose={() => setYearBackTarget(null)}
        title="Mark student as Year Back"
        description={
          yearBackTarget
            ? `${yearBackTarget.full_name} (${yearBackTarget.roll_number}) will stay in Semester ${roman(yearBackTarget.current_semester)} and be stopped from semester promotions until cleared.`
            : undefined
        }
        size="sm"
      >
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!yearBackTarget) return;
            yearBackMutation.mutate({
              student_ids: [yearBackTarget.id],
              is_year_back: true,
              reason: yearBackNote.trim() || null,
            });
          }}
        >
          <FormField
            label="Reason (optional)"
            hint="Visible to HoD / Super Admin and recorded in the audit log."
          >
            <Input
              data-autofocus
              value={yearBackNote}
              maxLength={250}
              onChange={(e) => setYearBackNote(e.target.value)}
              placeholder="e.g. Year back — backlogs exceed limit"
            />
          </FormField>
          <FormActions>
            <Button type="button" variant="secondary" onClick={() => setYearBackTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" variant="danger" disabled={yearBackMutation.isPending}>
              {yearBackMutation.isPending ? "Saving…" : "Mark year back"}
            </Button>
          </FormActions>
        </form>
      </Modal>

      {/* Preview & Confirm Promotion modal */}
      <Modal
        open={Boolean(previewResult)}
        onClose={() => setPreviewResult(null)}
        title={`Confirm ${dept.code} Semester ${roman(fromSemester)} promotion`}
        description="Review the exact numbers below before committing."
        size="md"
      >
        {previewResult && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-success/30 bg-success-soft/30 p-3">
                <p className="text-xs text-ink-muted">Will promote</p>
                <p className="mt-0.5 font-heading text-xl font-semibold text-success tabular-nums">
                  {previewResult.promoted_count}
                </p>
              </div>
              {previewResult.graduated_count > 0 && (
                <div className="rounded-lg border border-info/30 bg-info-soft/30 p-3">
                  <p className="text-xs text-ink-muted">Will graduate</p>
                  <p className="mt-0.5 font-heading text-xl font-semibold text-info tabular-nums">
                    {previewResult.graduated_count}
                  </p>
                </div>
              )}
              <div className="rounded-lg border border-warning/30 bg-warning-soft/30 p-3">
                <p className="text-xs text-ink-muted">Stopped / held back</p>
                <p className="mt-0.5 font-heading text-xl font-semibold text-warning tabular-nums">
                  {previewResult.held_year_back_count +
                    previewResult.held_manual_count +
                    previewResult.skipped_inactive_count}
                </p>
              </div>
            </div>

            {previewResult.held_students.length > 0 && (
              <div className="rounded-lg border border-line bg-surface-muted/40 p-3">
                <p className="text-xs font-medium text-ink">
                  Students NOT promoted (staying in Semester {roman(fromSemester)}):
                </p>
                <ul className="mt-2 max-h-44 space-y-1.5 overflow-y-auto text-xs">
                  {previewResult.held_students.map((h) => (
                    <li key={h.id} className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium text-ink">
                        <span className="font-mono text-ink-muted">{h.roll_number}</span> · {h.full_name}
                      </span>
                      <Badge tone={h.kind === "year_back" ? "danger" : h.kind === "manual_hold" ? "warning" : "neutral"}>
                        {h.reason}
                      </Badge>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <FormActions>
              <Button type="button" variant="secondary" onClick={() => setPreviewResult(null)}>
                Cancel
              </Button>
              <Button
                type="button"
                variant="primary"
                disabled={promoteMutation.isPending}
                icon={<CheckCircle2 className="h-4 w-4" aria-hidden />}
                onClick={() => promoteMutation.mutate()}
              >
                {promoteMutation.isPending ? "Promoting…" : "Confirm promotion"}
              </Button>
            </FormActions>
          </div>
        )}
      </Modal>
    </div>
  );
}
