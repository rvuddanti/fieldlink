export const STATUSES = ["received", "queued", "ticketed", "resolved", "failed"] as const;
export type ReportStatus = (typeof STATUSES)[number];
export type Severity = "low" | "medium" | "high" | "critical";

/** GET /v1/reports item (ingest-api ReportOut). */
export interface Report {
  id: string;
  device_id: string;
  firmware_version: string;
  category: string;
  severity: Severity;
  summary: string;
  details: string;
  attributes: Record<string, string>;
  occurred_at: string;
  status: ReportStatus;
  ticket_number: number | null;
  ticket_url: string | null;
  last_error: string | null;
  submitted_by: string;
  created_at: string;
  updated_at: string;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function listReports(token: string, signal?: AbortSignal): Promise<Report[]> {
  const response = await fetch("/v1/reports?limit=100", {
    headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new ApiError(response.status, `GET /v1/reports returned ${response.status}`);
  }
  return (await response.json()) as Report[];
}

/** Only http(s) links from the API are rendered as links. */
export function safeUrl(url: string | null): string | null {
  return url && /^https?:\/\//.test(url) ? url : null;
}
