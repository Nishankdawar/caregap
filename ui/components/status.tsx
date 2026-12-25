"use client";
import { useCallback, useEffect, useState } from "react";
import { when } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, Status } from "@/lib/api";

const LABELS: [string, string][] = [
  ["members", "Members"], ["in_worklist", "On the call list"], ["consent_needs_review", "Consent needs review"],
  ["contact_blocked", "Do not call"], ["col_e_open", "COL-E pending"], ["cbp_open", "CBP pending"],
  ["claims", "Claims"], ["rejected_records", "Rejected records"],
];

export function AdminStatus({ canLoad }: { canLoad: boolean }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [message, setMessage] = useState("");
  const load = useCallback(() => {
    api<Status>("/admin/status").then(setStatus).catch((e) => setMessage(e.message));
  }, []);
  useEffect(load, [load]);

  async function ingest() {
    setMessage("Loading data…");
    try {
      await api("/admin/ingest", {}, "POST");
      setMessage("Data loaded.");
    } catch (e) {
      setMessage((e as Error).message);
    }
    load();
  }

  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {LABELS.map(([key, label]) => (
          <Card key={key} className="gap-1 p-4">
            <span className="text-sm text-muted-foreground">{label}</span>
            <span className="text-2xl font-semibold">{status?.[key] ?? "…"}</span>
          </Card>
        ))}
      </div>
      <Card className="gap-2 p-4 text-sm">
        <div className="flex items-center gap-3">
          <h3 className="font-medium">Recent data loads</h3>
          {canLoad && <Button onClick={ingest}>Load data now</Button>}
          <span role="status">{message}</span>
        </div>
        {status?.recent_runs.map((r) => (
          <p key={r.id}>Run {r.id} · {r.status} · data of {r.snapshot_date ?? "–"} · started {when(r.started_at)}</p>
        ))}
      </Card>
    </div>
  );
}
