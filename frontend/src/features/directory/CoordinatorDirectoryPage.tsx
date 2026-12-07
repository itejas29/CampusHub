import { useQuery } from "@tanstack/react-query";
import { Mail, MapPin, Phone, Users } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { Select } from "@/components/ui/Form";
import { PageHeader, SearchInput } from "@/components/ui/Misc";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TableWrap, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { api } from "@/lib/api";
import type { DirectoryEntry, DirectoryKind } from "@/types";

const KINDS: { value: DirectoryKind; label: string }[] = [
  { value: "HOD", label: "Head of Department" },
  { value: "MODULE", label: "Module coordinator" },
  { value: "PORTFOLIO", label: "Department portfolio" },
  { value: "LAB", label: "Lab" },
];
const TONE: Record<DirectoryKind, "accent" | "brand" | "neutral" | "info"> = {
  HOD: "accent", MODULE: "brand", PORTFOLIO: "neutral", LAB: "info",
};

/**
 * Who coordinates what, across every department — read-only. Any faculty
 * member (HoDs, coordinators and department offices included) sees all of it;
 * appointing stays on the role board.
 */
export function CoordinatorDirectoryPage() {
  const [search, setSearch] = useState("");
  const [department, setDepartment] = useState("");
  const [responsibility, setResponsibility] = useState("");
  const [kind, setKind] = useState<DirectoryKind | "">("");
  const list = useQuery({
    queryKey: ["directory", "coordinators"],
    queryFn: () => api.get<DirectoryEntry[]>("/directory/coordinators"),
  });
  const rows = list.data ?? [];

  const departments = useMemo(() => [...new Map(rows.map((r) => [
    r.scope_department_code ?? "", r.scope_department_name ?? "Institution-wide",
  ])).entries()].sort((a, b) => a[1].localeCompare(b[1])), [rows]);
  const responsibilities = useMemo(
    () => [...new Set(rows.map((r) => r.responsibility))].sort(), [rows]);

  const shown = rows.filter((r) => {
    if (department && (r.scope_department_code ?? "") !== department) return false;
    if (responsibility && r.responsibility !== responsibility) return false;
    if (kind && r.kind !== kind) return false;
    const q = search.trim().toLowerCase();
    return !q || [r.name, r.responsibility, r.designation, r.faculty_department_name,
      r.scope_department_name, r.employee_code].some((v) => v?.toLowerCase().includes(q));
  });

  return (
    <>
      <PageHeader
        title="Coordinator Directory"
        description="Every Head of Department, module coordinator and department portfolio holder across the institution. Read-only — appointments are made on the role board."
        breadcrumbs={[{ label: "Support" }, { label: "Coordinator Directory" }]}
      />
      <Card>
        <CardHeader
          title={`${shown.length} ${shown.length === 1 ? "person" : "people"}`}
          description={rows.length !== shown.length ? `of ${rows.length}` : undefined}
          action={
            <div className="flex flex-wrap gap-2">
              <SearchInput value={search} onChange={setSearch} placeholder="Search name or responsibility" />
              <Select aria-label="Type" value={kind} onChange={(e) => setKind(e.target.value as DirectoryKind | "")}>
                <option value="">All types</option>
                {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
              </Select>
              <Select aria-label="Department" value={department} onChange={(e) => setDepartment(e.target.value)}>
                <option value="">All departments</option>
                {departments.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </Select>
              <Select aria-label="Responsibility" value={responsibility}
                onChange={(e) => setResponsibility(e.target.value)}>
                <option value="">All responsibilities</option>
                {responsibilities.map((r) => <option key={r} value={r}>{r}</option>)}
              </Select>
            </div>
          }
        />
        {list.isLoading ? <LoadingState rows={6} /> : list.isError ? <ErrorState onRetry={() => void list.refetch()} /> :
          shown.length === 0 ? (
            <EmptyState compact icon={<Users className="h-6 w-6" aria-hidden />} title="No coordinators match"
              description="Try another department, responsibility or search." />
          ) : (
            <TableWrap>
              <table className="w-full text-sm">
                <THead>
                  <TR><TH>Responsibility</TH><TH>For</TH><TH>Coordinator</TH><TH>Department</TH><TH>Contact</TH></TR>
                </THead>
                <TBody>
                  {shown.map((r) => (
                    <TR key={`${r.kind}-${r.faculty_id ?? r.name}-${r.responsibility}-${r.scope_department_code ?? "all"}`}>
                      <TD>
                        <div className="min-w-[12rem] max-w-xs">
                          <div className="font-medium text-ink break-words">{r.responsibility}</div>
                          <Badge tone={TONE[r.kind]} className="mt-1">{KINDS.find((k) => k.value === r.kind)?.label}</Badge>
                          {r.remarks && <p className="mt-1 text-xs text-ink-subtle break-words">{r.remarks}</p>}
                        </div>
                      </TD>
                      <TD className="whitespace-nowrap">{r.scope_department_name ?? "Institution-wide"}</TD>
                      <TD>
                        <div className="min-w-[11rem] font-medium text-ink">{r.name}</div>
                        <div className="text-xs text-ink-muted">{r.designation}{r.employee_code && <> · {r.employee_code}</>}</div>
                      </TD>
                      <TD className="text-xs">{r.faculty_department_name ?? "—"}</TD>
                      <TD className="text-xs">
                        <div className="space-y-0.5">
                          {r.email && <a href={`mailto:${r.email}`} className="flex items-center gap-1 text-accent hover:underline">
                            <Mail className="h-3 w-3" aria-hidden />{r.email}</a>}
                          {r.phone && <div className="flex items-center gap-1 text-ink-muted"><Phone className="h-3 w-3" aria-hidden />{r.phone}</div>}
                          {r.cabin && <div className="flex items-center gap-1 text-ink-muted"><MapPin className="h-3 w-3" aria-hidden />Cabin {r.cabin}</div>}
                        </div>
                      </TD>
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
