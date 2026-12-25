"use client";
import { useCallback, useEffect, useState } from "react";
import { Consent, Gap, selectClass, when, words } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, List } from "@/lib/api";

const SIZE = 20;

export function Members({ mode, onOpen, version }:
  { mode: "today" | "worklist" | "search"; onOpen: (id: string) => void; version: number }) {
  const [managers, setManagers] = useState<string[]>([]);
  const [manager, setManager] = useState("");
  const [gap, setGap] = useState("");
  const [recent, setRecent] = useState("all");
  const [text, setText] = useState("");
  const [offset, setOffset] = useState(0);
  const [list, setList] = useState<List>({ total: 0, items: [] });
  const [error, setError] = useState("");

  useEffect(() => {
    api<string[]>("/care-managers").then((names) => {
      setManagers(names);
      // Today's 20 is always for one person, so start with the first.
      if (mode === "today") setManager((current) => current || names[0] || "");
    }).catch((e) => setError(e.message));
  }, [mode]);

  const load = useCallback(() => {
    if (mode === "today" && !manager) return;
    const common = { limit: SIZE, offset, care_manager: manager || null, gap: gap || null };
    const request = mode === "today"
      ? api<List>("/worklist/today", { care_manager: manager })
      : mode === "worklist"
      ? api<List>("/worklist", { ...common, text: text || null, recently_called: recent })
      : api<List>("/members/search", { ...common, text: text || null });
    request.then((data) => { setList(data); setError(""); }).catch((e) => setError(e.message));
  }, [mode, offset, manager, gap, recent, text]);

  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); }, [load, version]);

  const change = (set: (v: string) => void) => (e: { target: { value: string } }) => {
    set(e.target.value); setOffset(0);
  };

  return (
    <Card className="gap-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        {mode !== "today" && <Input className="w-64" type="search" aria-label="Search members" placeholder="🔍 Search name or member ID"
          value={text} onChange={change(setText)} />}
        <select className={selectClass} aria-label="Care manager" value={manager} onChange={change(setManager)}>
          {mode !== "today" && <option value="">All care managers</option>}
          {managers.map((name) => <option key={name}>{name}</option>)}
        </select>
        {mode !== "today" && <select className={selectClass} aria-label="Pending check" value={gap} onChange={change(setGap)}>
          <option value="">Any check</option>
          <option value="COL-E">COL-E pending</option>
          <option value="CBP">CBP pending</option>
        </select>}
        {mode === "worklist" && (
          <select className={selectClass} aria-label="Recently called" value={recent} onChange={change(setRecent)}>
            <option value="all">Everyone (recently called last)</option>
            <option value="exclude">Hide recently called</option>
            <option value="only">Only recently called</option>
          </select>
        )}
        <span className="ml-auto text-sm text-muted-foreground">{list.total} members</span>
      </div>
      {mode !== "search" ? (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900">
          <b>How this list is sorted (who to call first):</b>
          <ol className="ml-5 list-decimal">
            <li>Members reached by phone in the last 7 days go to the bottom.</li>
            <li>Then higher risk first (4 is highest).</li>
            <li>Same risk: more pending checks first.{mode === "today" && " A check that closes soon counts as 2."}</li>
            <li>Still equal: longest since last contact first (never contacted comes first).</li>
          </ol>
          {mode === "today" && "Shows up to 20 for one care manager, fewer if fewer qualify. "}
          Not on this list: people with nothing pending, and people we must not call (died, opted out, or no consent recorded).
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Sorted by last name, then first name. Includes everyone.</p>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Member</TableHead><TableHead>Phone</TableHead><TableHead>Care manager</TableHead>
            <TableHead>Risk</TableHead><TableHead>COL-E</TableHead><TableHead>CBP</TableHead>
            <TableHead>Last contact</TableHead>{mode === "search" && <TableHead>Contact</TableHead>}
            <TableHead className="text-right">Action</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {list.items.map((m) => (
            <TableRow key={m.id}>
              <TableCell>
                <button className="text-left font-medium underline-offset-4 hover:underline" onClick={() => onOpen(m.id)}>
                  {m.first_name} {m.last_name}
                </button>
                <div className="text-xs text-muted-foreground">{m.mbr_id}</div>
              </TableCell>
              <TableCell>
                {m.phone ?? "–"}
                {m.phone_warning && <div className="text-xs text-amber-700">check number</div>}
              </TableCell>
              <TableCell>{m.care_manager}</TableCell>
              <TableCell>{m.risk_tier}</TableCell>
              <TableCell>
                <Gap status={m.col_e_status} />
                {m.urgent_gaps?.includes("COL-E") && <div className="text-xs font-medium text-red-700">closing soon</div>}
              </TableCell>
              <TableCell>
                <Gap status={m.cbp_status} />
                {m.urgent_gaps?.includes("CBP") && <div className="text-xs font-medium text-red-700">closing soon</div>}
              </TableCell>
              <TableCell>
                {when(m.last_contact_at)}
                <div className="text-xs text-muted-foreground">
                  {words(m.last_contact_outcome)}{m.recently_called && " · recently called"}
                </div>
              </TableCell>
              {mode === "search" && <TableCell><Consent consent={m.consent} reason={m.consent_reason} /></TableCell>}
              <TableCell className="text-right">
                <Button size="sm" onClick={() => onOpen(m.id)}>Update</Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {!list.items.length && !error && <p className="text-sm text-muted-foreground">No members match.</p>}
      {mode !== "today" && <div className="flex justify-end gap-2">
        <Button variant="outline" disabled={!offset} onClick={() => setOffset(offset - SIZE)}>Previous</Button>
        <Button variant="outline" disabled={offset + SIZE >= list.total} onClick={() => setOffset(offset + SIZE)}>Next</Button>
      </div>}
    </Card>
  );
}
