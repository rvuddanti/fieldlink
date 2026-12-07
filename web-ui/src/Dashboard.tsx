import { useEffect, useMemo, useState } from "react";
import { ApiError, STATUSES, safeUrl, type Report, type ReportStatus } from "./api";
import ReportDetail from "./ReportDetail";
import { SeverityBadge, StatusBadge } from "./badges";
import { useReports } from "./useReports";

type Filter = ReportStatus | "all";

interface Props {
  token: string;
  onUnauthorized: () => void;
}

export default function Dashboard({ token, onUnauthorized }: Props) {
  const { reports, error, loaded, updatedAt } = useReports(token);
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) onUnauthorized();
  }, [error, onUnauthorized]);

  const counts = useMemo(() => {
    const result: Record<Filter, number> = { all: reports.length, received: 0, queued: 0, ticketed: 0, resolved: 0, failed: 0 };
    for (const report of reports) result[report.status] += 1;
    return result;
  }, [reports]);

  const visible = filter === "all" ? reports : reports.filter((report) => report.status === filter);
  const selected = reports.find((report) => report.id === selectedId) ?? null;

  return (
    <>
      <nav className="filters" aria-label="Filter by status">
        {(["all", ...STATUSES] as Filter[]).map((value) => (
          <button
            key={value}
            className={`filter ${value}`}
            aria-pressed={filter === value}
            onClick={() => setFilter(value)}
          >
            {value === "all" ? "All" : value} <span className="count">{counts[value]}</span>
          </button>
        ))}
        <span className="muted updated" role="status">
          {updatedAt ? `Updated ${updatedAt.toLocaleTimeString()}` : "Loading…"}
        </span>
      </nav>

      {error && (
        <p className="banner error" role="alert">
          {error instanceof ApiError && error.status === 403
            ? "Your account is signed in but lacks the reports:read scope."
            : `Could not load reports: ${error.message}`}
        </p>
      )}

      <div className={selected ? "layout with-detail" : "layout"}>
        <table className="reports" aria-label="Reports">
          <thead>
            <tr>
              <th scope="col">Received</th>
              <th scope="col">Device</th>
              <th scope="col">Severity</th>
              <th scope="col">Summary</th>
              <th scope="col">Status</th>
              <th scope="col">Ticket</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((report) => (
              <ReportRow
                key={report.id}
                report={report}
                selected={report.id === selectedId}
                onSelect={() => setSelectedId(report.id === selectedId ? null : report.id)}
              />
            ))}
            {loaded && visible.length === 0 && (
              <tr>
                <td colSpan={6} className="empty">
                  {filter === "all" ? "No reports yet. Run scripts/demo.sh to send some." : `No ${filter} reports.`}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        {selected && <ReportDetail report={selected} onClose={() => setSelectedId(null)} />}
      </div>
    </>
  );
}

function ReportRow({ report, selected, onSelect }: { report: Report; selected: boolean; onSelect: () => void }) {
  const ticketUrl = safeUrl(report.ticket_url);
  return (
    <tr className={selected ? "selected" : undefined}>
      <td>{new Date(report.created_at).toLocaleTimeString()}</td>
      <td className="mono">{report.device_id}</td>
      <td>
        <SeverityBadge severity={report.severity} />
      </td>
      <td>
        <button className="link" onClick={onSelect} aria-expanded={selected}>
          {report.summary}
        </button>
      </td>
      <td>
        <StatusBadge status={report.status} />
      </td>
      <td>
        {ticketUrl ? (
          <a href={ticketUrl} target="_blank" rel="noreferrer">
            #{report.ticket_number}
          </a>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
    </tr>
  );
}
