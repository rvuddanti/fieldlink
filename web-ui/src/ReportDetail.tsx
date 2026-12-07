import { safeUrl, type Report } from "./api";
import { SeverityBadge, StatusBadge } from "./badges";

export default function ReportDetail({ report, onClose }: { report: Report; onClose: () => void }) {
  const ticketUrl = safeUrl(report.ticket_url);
  const attributes = Object.entries(report.attributes).sort(([a], [b]) => a.localeCompare(b));

  return (
    <aside className="panel detail" aria-label="Report details">
      <div className="detail-head">
        <h2>{report.summary}</h2>
        <button onClick={onClose} aria-label="Close details">
          ×
        </button>
      </div>
      <dl>
        <dt>Status</dt>
        <dd>
          <StatusBadge status={report.status} />
        </dd>
        <dt>Severity</dt>
        <dd>
          <SeverityBadge severity={report.severity} />
        </dd>
        <dt>Device</dt>
        <dd className="mono">{report.device_id}</dd>
        <dt>Firmware</dt>
        <dd className="mono">{report.firmware_version}</dd>
        <dt>Category</dt>
        <dd>{report.category}</dd>
        <dt>Occurred</dt>
        <dd>{new Date(report.occurred_at).toLocaleString()}</dd>
        <dt>Submitted by</dt>
        <dd className="mono">{report.submitted_by}</dd>
        <dt>Ticket</dt>
        <dd>
          {ticketUrl ? (
            <a href={ticketUrl} target="_blank" rel="noreferrer">
              Issue #{report.ticket_number}
            </a>
          ) : (
            "Not created yet"
          )}
        </dd>
        {report.last_error && (
          <>
            <dt>Last error</dt>
            <dd className="error-text">{report.last_error}</dd>
          </>
        )}
        <dt>Report ID</dt>
        <dd className="mono small">{report.id}</dd>
      </dl>
      {report.details && <p className="details">{report.details}</p>}
      {attributes.length > 0 && (
        <table className="attributes" aria-label="Attributes">
          <tbody>
            {attributes.map(([key, value]) => (
              <tr key={key}>
                <th scope="row">{key}</th>
                <td className="mono">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </aside>
  );
}
