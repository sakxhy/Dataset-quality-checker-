import type { DatasetMetadata } from "../types";

interface DatasetSummaryProps {
  metadata: DatasetMetadata;
  analyzedAt: string;
  previewRows: Record<string, unknown>[];
}

function formatFileSize(bytes?: number): string {
  if (!bytes) return "N/A";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function DatasetSummary({
  metadata,
  analyzedAt,
  previewRows,
}: DatasetSummaryProps) {
  const columns = metadata.columns || (previewRows[0] ? Object.keys(previewRows[0]) : []);

  return (
    <section className="card">
      <h2>Dataset Summary</h2>
      <p className="card-subtitle">Analyzed at {analyzedAt}</p>

      <div className="stats-grid">
        <div className="stat-box">
          <div className="stat-label">Filename</div>
          <div className="stat-value" style={{ fontSize: "1.05rem", wordBreak: "break-word" }}>
            {metadata.filename}
          </div>
          <div className="stat-meta">{formatFileSize(metadata.file_size_bytes)}</div>
        </div>

        <div className="stat-box">
          <div className="stat-label">Format</div>
          <div className="stat-value">{metadata.format.toUpperCase()}</div>
          <div className="stat-meta">Read-only snapshot</div>
        </div>

        <div className="stat-box">
          <div className="stat-label">Rows</div>
          <div className="stat-value">{metadata.row_count.toLocaleString()}</div>
          <div className="stat-meta">Records inspected</div>
        </div>

        <div className="stat-box">
          <div className="stat-label">Columns</div>
          <div className="stat-value">{metadata.column_count.toLocaleString()}</div>
          <div className="stat-meta">Total fields</div>
        </div>
      </div>

      {previewRows.length > 0 && columns.length > 0 && (
        <div style={{ marginTop: "1rem" }}>
          <h3 style={{ fontSize: "0.95rem", margin: "0 0 0.5rem", color: "#1e3a5f" }}>
            Sample Rows (Read-Only Preview)
          </h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {columns.map((col) => (
                    <th key={col}>{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {previewRows.map((row, idx) => (
                  <tr key={idx}>
                    {columns.map((col) => {
                      const val = row[col];
                      if (val === null || val === undefined || val === "") {
                        return <td key={col}>-</td>;
                      }
                      if (typeof val === "string" && val.trim() === "") {
                        return (
                          <td key={col} style={{ color: "#94a3b8", fontStyle: "italic" }}>
                            (whitespace)
                          </td>
                        );
                      }
                      return <td key={col}>{String(val)}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
