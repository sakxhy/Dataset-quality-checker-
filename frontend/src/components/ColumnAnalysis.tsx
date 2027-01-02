import type { ColumnProfile, ColumnSummary, Finding } from "../types";

interface ColumnAnalysisProps {
  columnSummaries: ColumnSummary[];
  profiles: Record<string, ColumnProfile>;
  anomalies: Finding[];
}

function fmtPct(value: number | null): string {
  return value === null ? "N/A" : `${value.toFixed(2)}%`;
}

function fmtVal(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  return String(value);
}

function getObservedValue(item: Finding): unknown {
  return item.value !== undefined ? item.value : item.observed_value;
}

export default function ColumnAnalysis({
  columnSummaries,
  profiles,
  anomalies,
}: ColumnAnalysisProps) {
  return (
    <section className="card">
      <h2>Column-Wise Analysis &amp; Anomalies</h2>
      <p className="card-subtitle">
        Quality metrics and statistical profile for each column. Outliers are shown as warnings, not invalid values.
      </p>

      {columnSummaries.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Column</th>
                <th>Type</th>
                <th>Valid</th>
                <th>Invalid</th>
                <th>Missing</th>
                <th>Completeness</th>
                <th>Validity</th>
                <th>Coverage</th>
                <th>Unique</th>
                <th>Mean / Median</th>
                <th>Min / Max</th>
                <th>Anomalies</th>
              </tr>
            </thead>
            <tbody>
              {columnSummaries.map((col) => {
                const prof = profiles[col.column] || {};
                return (
                  <tr key={col.column}>
                    <td>
                      <strong>{col.column}</strong>
                    </td>
                    <td>{prof.dtype || "-"}</td>
                    <td>{col.valid_cells}</td>
                    <td>{col.invalid_cells}</td>
                    <td>{col.missing_cells}</td>
                    <td>{fmtPct(col.completeness)}</td>
                    <td>{fmtPct(col.validity)}</td>
                    <td>{fmtPct(col.validation_coverage)}</td>
                    <td>{prof.unique_count ?? "-"}</td>
                    <td
                      title={
                        prof.std !== undefined && prof.std !== null
                          ? `Std dev: ${fmtVal(prof.std)}`
                          : undefined
                      }
                    >
                      {prof.mean !== undefined || prof.median !== undefined
                        ? `${fmtVal(prof.mean)} / ${fmtVal(prof.median)}`
                        : "-"}
                    </td>
                    <td>
                      {prof.min !== undefined || prof.max !== undefined
                        ? `${fmtVal(prof.min)} / ${fmtVal(prof.max)}`
                        : "-"}
                    </td>
                    <td>
                      {col.anomaly_count > 0 ? (
                        <span className="badge warning">{col.anomaly_count}</span>
                      ) : (
                        0
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty-state">No column-wise quality breakdown available.</p>
      )}

      <div style={{ marginTop: "1.1rem" }}>
        <h3 style={{ fontSize: "0.95rem", margin: "0 0 0.5rem", color: "#1e3a5f" }}>
          Statistical Anomaly Findings ({anomalies.length})
        </h3>
        {anomalies.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>Status</th>
                  <th>Column</th>
                  <th>Row</th>
                  <th>Observed Value</th>
                  <th>Explanation</th>
                </tr>
              </thead>
              <tbody>
                {anomalies.map((item, idx) => (
                  <tr key={`${item.rule_id}-${idx}`}>
                    <td>
                      <code>{item.rule_id}</code>
                    </td>
                    <td>
                      <span className="badge warning">{item.status || "warning"}</span>
                    </td>
                    <td>{item.column || "-"}</td>
                    <td>{item.row ?? "-"}</td>
                    <td>{fmtVal(getObservedValue(item))}</td>
                    <td>{item.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty-state">No statistical anomalies flagged.</p>
        )}
      </div>
    </section>
  );
}
