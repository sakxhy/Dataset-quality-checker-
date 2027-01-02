import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { QualityMetricsBlock } from "../types";

interface QualityMetricsProps {
  metricsBlock: QualityMetricsBlock;
}

function fmtPct(value: number | null): string {
  return value === null ? "N/A" : `${value.toFixed(2)}%`;
}

export default function QualityMetrics({ metricsBlock }: QualityMetricsProps) {
  const { cell_distribution: dist, metrics, domain_summary: domainSummary } = metricsBlock;

  const pieData = [
    { name: "Valid", value: dist.valid_cells, color: "#16a34a" },
    { name: "Invalid", value: dist.invalid_cells, color: "#dc2626" },
    { name: "Missing", value: dist.missing_cells, color: "#d97706" },
  ].filter((item) => item.value > 0);

  const metricEntries = [
    { key: "Completeness", data: metrics.completeness },
    { key: "Validity", data: metrics.validity },
    { key: "Uniqueness", data: metrics.uniqueness },
    { key: "Consistency", data: metrics.consistency },
    { key: "Coverage", data: metrics.validation_coverage },
    { key: "Anomaly Rate", data: metrics.anomaly_rate },
  ];

  const barData = metricEntries.map((entry) => ({
    name: entry.key,
    value: entry.data.percentage ?? 0,
    isApplicable: entry.data.percentage !== null,
  }));
  const hasNaMetrics = barData.some((entry) => !entry.isApplicable);

  return (
    <section className="card">
      <h2>Quality Metrics</h2>
      <p className="card-subtitle">
        Reported independently with no arbitrary weighted score. Non-applicable and unevaluated checks are excluded from denominators.
      </p>

      <div className="stats-grid">
        {metricEntries.map((entry) => (
          <div key={entry.key} className="stat-box">
            <div className="stat-label">{entry.key}</div>
            <div className="stat-value">{fmtPct(entry.data.percentage)}</div>
            <div className="stat-meta">
              {entry.data.denominator > 0
                ? `${entry.data.numerator} / ${entry.data.denominator}`
                : "Not applicable"}
            </div>
          </div>
        ))}
      </div>

      <div className="charts-grid">
        <div className="chart-panel">
          <h3>Cell Classification (Eligible Cells: {dist.eligible_cells})</h3>
          {pieData.length > 0 ? (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie
                  data={pieData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={2}
                >
                  {pieData.map((item) => (
                    <Cell key={item.name} fill={item.color} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <p className="empty-state">No eligible cell counts reported.</p>
          )}
          <div className="stat-meta" style={{ marginTop: "0.35rem" }}>
            Valid: {fmtPct(dist.valid_percentage)} | Invalid: {fmtPct(dist.invalid_percentage)} | Missing:{" "}
            {fmtPct(dist.missing_percentage)}
            {(dist.not_applicable_cells > 0 || dist.unevaluated_cells > 0) &&
              ` (Excluded — N/A: ${dist.not_applicable_cells}, Unevaluated: ${dist.unevaluated_cells})`}
          </div>
        </div>

        <div className="chart-panel">
          <h3>Independent Metric Percentages</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={barData} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
              <Tooltip
                formatter={(val, _name, item) => {
                  const isApplicable = item?.payload?.isApplicable;
                  const numericVal = typeof val === "number" ? val : Number(val);
                  return isApplicable && Number.isFinite(numericVal)
                    ? `${numericVal.toFixed(2)}%`
                    : "N/A (not evaluated)";
                }}
              />
              <Bar dataKey="value" fill="#1e3a5f" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          {hasNaMetrics && (
            <div className="stat-meta" style={{ marginTop: "0.35rem" }}>
              Metrics marked N/A were not applicable or evaluated and are shown without a bar.
            </div>
          )}
        </div>
      </div>

      {domainSummary && (
        <div className="alert info" style={{ marginTop: "1rem", marginBottom: 0 }}>
          <strong>{domainSummary.domain.toUpperCase()} Domain Summary (Separate):</strong>{" "}
          {domainSummary.violation_count} violation(s), {domainSummary.warning_count} warning(s).{" "}
          {domainSummary.note}
        </div>
      )}
    </section>
  );
}
