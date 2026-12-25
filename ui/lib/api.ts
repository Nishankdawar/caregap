export type Member = {
  id: string; mbr_id: string; first_name: string | null; last_name: string | null; sex: string | null;
  birth_year: number | null; preferred_language: string | null; phone: string | null;
  care_manager: string | null; risk_tier: number; col_e_status: string | null; col_e_source: string | null;
  cbp_status: string | null; cbp_source: string | null; consent: string; consent_reason: string | null;
  last_contact_at: string | null; last_contact_outcome: string | null; phone_warning: boolean;
  in_worklist: boolean; recently_called: boolean; urgent_gaps?: string[]; snapshot_date: string;
};
export type Detail = Member & {
  claims: { code: string; service_date: string; received_date: string; note: string }[];
  outcomes: { outcome: string; contacted_at: string; recorded_by: string }[];
};
export type List = { total: number; items: Member[] };
export type Me = { name: string; role: string; demo: boolean };
export type Run = {
  id: number; status: string; snapshot_date: string | null; started_at: string;
  finished_at: string | null; stats: Record<string, number>; error_type: string | null;
};
export type Status = Record<string, number> & { load_every_minutes: number | null; recent_runs: Run[] };

// The key lives only for this browser tab. It is never put in a URL.
export const getKey = () => sessionStorage.getItem("key") ?? "";
export const setKey = (key: string) =>
  key ? sessionStorage.setItem("key", key) : sessionStorage.removeItem("key");

export async function api<T>(path: string, body?: unknown, method?: string, extra?: HeadersInit): Promise<T> {
  const headers: Record<string, string> = { ...(extra as Record<string, string>) };
  if (getKey()) headers["X-API-Key"] = getKey();
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const request = () => fetch(path, {
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  // The service is briefly unreachable while it restarts, so reads wait and try again.
  // Saving a call result is left alone: the person presses Save again.
  const isRead = !path.endsWith("/outcomes");
  let response = await request();
  for (let i = 0; isRead && i < 8 && [502, 503, 504].includes(response.status); i++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    response = await request();
  }
  if ([502, 503, 504].includes(response.status))
    throw new Error("The service is restarting. Please try again in a few seconds.");
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
  return data as T;
}
