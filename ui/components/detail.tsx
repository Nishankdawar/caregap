"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Consent, Gap, selectClass, when, words } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, Detail } from "@/lib/api";

const OUTCOMES = ["reached", "voicemail", "no_answer", "wrong_number", "asked_not_to_call"];

export function MemberDetail({ id, canRecord, onBack, onChange }:
  { id: string; canRecord: boolean; onBack: () => void; onChange: () => void }) {
  const [member, setMember] = useState<Detail | null>(null);
  const [outcome, setOutcome] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  // One key per intended save, so a retry after a network error does not record twice.
  const attempt = useRef("");

  const load = useCallback(() => {
    api<Detail>(`/members/${id}`).then(setMember).catch((e) => setMessage(e.message));
  }, [id]);
  useEffect(load, [load]);

  async function save() {
    if (outcome === "asked_not_to_call" && !confirm("Remove this member from the call list for good?")) return;
    setSaving(true);
    attempt.current ||= crypto.randomUUID();
    try {
      await api(`/members/${id}/outcomes`, { outcome }, "POST", { "Idempotency-Key": `${attempt.current}-${outcome}` });
      attempt.current = "";
      setMessage("Saved.");
      load(); onChange();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  if (!member) return <Card className="p-4 text-sm">{message || "Loading…"}</Card>;
  const facts: [string, string][] = [
    ["Member ID", member.mbr_id], ["Birth year", String(member.birth_year ?? "–")], ["Sex", member.sex ?? "–"],
    ["Language", member.preferred_language ?? "–"], ["Phone", member.phone ?? "–"],
    ["Care manager", member.care_manager ?? "–"], ["Risk tier", String(member.risk_tier)],
    ["Vendor data as of", when(member.snapshot_date)],
  ];
  const source = (s: string | null) => (s ? <span className="text-xs text-muted-foreground"> from {s}</span> : null);

  return (
    <div className="grid gap-4">
      <Button variant="outline" className="w-fit" onClick={onBack}>Back to list</Button>
      {canRecord && (
        <Card className="gap-3 p-4">
          <h3 className="font-medium">Update this record: what happened on the call?</h3>
          <p className="text-sm text-muted-foreground">
            Vendor details below cannot be edited here. Your call result is saved and updates this member.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <select className={selectClass} aria-label="Call result" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
              <option value="">Choose a result…</option>
              {OUTCOMES.map((o) => <option key={o} value={o}>{words(o)}</option>)}
            </select>
            <Button onClick={save} disabled={saving || !outcome}>Save</Button>
            <span className="text-sm text-muted-foreground" role="status">{message}</span>
          </div>
        </Card>
      )}
      <Card className="gap-4 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">{member.first_name} {member.last_name}</h2>
          <Consent consent={member.consent} reason={member.consent_reason} />
        </div>
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          {facts.map(([k, v]) => <div key={k}><dt className="text-muted-foreground">{k}</dt><dd>{v}</dd></div>)}
        </dl>
        <div className="flex flex-wrap gap-6 text-sm">
          <div>COL-E (colon screening) <Gap status={member.col_e_status} />{source(member.col_e_source)}</div>
          <div>CBP (blood pressure) <Gap status={member.cbp_status} />{source(member.cbp_source)}</div>
        </div>
      </Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="gap-2 p-4 text-sm">
          <h3 className="font-medium">Claims</h3>
          {member.claims.map((c, i) => (
            <p key={i}>{when(c.service_date)} · {c.code} · {words(c.note)}</p>
          ))}
          {!member.claims.length && <p className="text-muted-foreground">No recent claims.</p>}
        </Card>
        <Card className="gap-2 p-4 text-sm">
          <h3 className="font-medium">Call results recorded here</h3>
          {member.outcomes.map((o, i) => (
            <p key={i}>{when(o.contacted_at)} · {words(o.outcome)} · {o.recorded_by}</p>
          ))}
          {!member.outcomes.length && <p className="text-muted-foreground">None yet.</p>}
        </Card>
      </div>
    </div>
  );
}
