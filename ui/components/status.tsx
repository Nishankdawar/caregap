"use client";
import { useEffect, useState } from "react";
import { Card } from "@/components/ui/card";
import { api, Run, Status } from "@/lib/api";

// [status field, label, card colour, number colour]
const CARDS: [string, string, string, string][] = [
  ["members", "Members", "bg-blue-50 ring-blue-200", "text-blue-800"],
  ["in_worklist", "On the call list", "bg-emerald-50 ring-emerald-200", "text-emerald-800"],
  ["consent_needs_review", "Consent needs review", "bg-amber-50 ring-amber-200", "text-amber-800"],
  ["contact_blocked", "Do not call", "bg-red-50 ring-red-200", "text-red-800"],
  ["col_e_open", "COL-E pending", "bg-violet-50 ring-violet-200", "text-violet-800"],
  ["cbp_open", "CBP pending", "bg-pink-50 ring-pink-200", "text-pink-800"],
  ["claims", "Claims", "bg-cyan-50 ring-cyan-200", "text-cyan-800"],
  ["rejected_records", "Rejected records", "bg-slate-100 ring-slate-300", "text-slate-800"],
];
const RESULT: Record<string, string> = {
  done: "bg-emerald-100 text-emerald-900", running: "bg-blue-100 text-blue-900",
  failed: "bg-red-100 text-red-900", stopped: "bg-amber-100 text-amber-900",
};
const Result = ({ run }: { run: Run }) => (
  <span className={`rounded-full px-2 py-0.5 font-medium ${RESULT[run.status] ?? ""}`}>{run.status}</span>
);

const time = (value: string | null) => (value ? new Date(value).toLocaleString("en-GB",
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–");
const count = (run: Run, key: string) => run.stats[key] ?? 0;

// Loading is automatic, so the screen only needs to refresh what it shows.
export function useStatus() {
  const [status, setStatus] = useState<Status | null>(null);
  useEffect(() => {
    const load = () => api<Status>("/admin/status").then(setStatus).catch(() => setStatus(null));
    load();
    const timer = setInterval(load, 30_000);
    return () => clearInterval(timer);
  }, []);
  return status;
}

export function LastLoad({ status }: { status: Status | null }) {
  const run = status?.recent_runs[0];
  if (!status) return null;
  if (!run) return <p className="text-sm text-muted-foreground">No data has been loaded yet.</p>;
  return (
    <p className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900">
      <b>Data ingestion job</b>
      {status.load_every_minutes ? ` (automatic, every ${status.load_every_minutes} minutes)` : ""}: last run #{run.id}{" "}
      <Result run={run} /> at {time(run.finished_at ?? run.started_at)}. Read {count(run, "members_rows")} member
      records and {count(run, "claims_rows")} claims; {count(run, "members_new_rows")} members were new or changed.
    </p>
  );
}

export function AdminStatus({ status }: { status: Status | null }) {
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {CARDS.map(([key, label, card, number]) => (
          <Card key={key} className={`gap-1 p-4 ${card}`}>
            <span className={`text-sm ${number}`}>{label}</span>
            <span className={`text-2xl font-semibold ${number}`}>{status?.[key] ?? "…"}</span>
          </Card>
        ))}
      </div>
      <Card className="gap-2 p-4 text-sm">
        <h3 className="font-medium">Data ingestion job runs</h3>
        <p className="text-muted-foreground">
          A background job loads the vendor data by itself: once when it starts
          {status?.load_every_minutes ? `, then every ${status.load_every_minutes} minutes` : ""}. It reads recent
          claims first, then the member pages. If it stops midway, the next run continues from the last saved page.
          Loading the same data again creates no duplicates.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="text-muted-foreground">
              <tr><th>Job run</th><th>Result</th><th>Finished</th><th>Data of</th><th>Members read</th>
                <th>New or changed</th><th>Claims read</th><th>Rejected</th></tr>
            </thead>
            <tbody>
              {status?.recent_runs.map((r) => (
                <tr key={r.id} className="border-t">
                  <td className="py-1">{r.id}</td>
                  <td><Result run={r} />{r.error_type && ` ${r.error_type}`}</td>
                  <td>{time(r.finished_at)}</td><td>{r.snapshot_date ?? "–"}</td>
                  <td>{count(r, "members_rows")}</td><td>{count(r, "members_new_rows")}</td>
                  <td>{count(r, "claims_rows")}</td>
                  <td>{count(r, "members_rejected") + count(r, "claims_rejected")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
