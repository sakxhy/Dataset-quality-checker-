import { useMemo, useState } from "react";
import type { Finding } from "../types";

interface IssuesTableProps {
  universalFindings: Finding[];
  domainFindings: Finding[];
  domainName?: string;
}

function getObservedValue(item: Finding): unknown {
  return item.value !== undefined ? item.value : item.observed_value;
}

export default function IssuesTable({
  universalFindings,
  domainFindings,
  domainName,
}: IssuesTableProps) {
  const [activeTab, setActiveTab] = useState<"universal" | "domain">("universal");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [columnFilter, setColumnFilter] = useState<string>("all");
  const [search, setSearch] = useState<string>("");

  const activeList = activeTab === "universal" ? universalFindings : domainFindings;

  const columns = useMemo(() => {
    const unique = new Set<string>();
    for (const item of activeList) {
      if (item.column) unique.add(item.column);
    }
    return Array.from(unique).sort();
  }, [activeList]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    return activeList.filter((item) => {
      if (statusFilter !== "all" && item.status.toLowerCase() !== statusFilter) {
        return false;
      }
      if (columnFilter !== "all" && (item.column || "") !== columnFilter) {
        return false;
      }
      if (query) {
        const haystack = [
          item.rule_id,
          item.column || "",
          item.explanation,
          String(getObservedValue(item) ?? ""),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });
  }, [activeList, statusFilter, columnFilter, search]);

  function switchTab(tab: "universal" | "domain") {
    setActiveTab(tab);
    setStatusFilter("all");
    setColumnFilter("all");
  }

  return (
    <section className="card">
      <h2>Detected Issues &amp; Explanations</h2>
      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${activeTab === "universal" ? "active" : ""}`}
          onClick={() => switchTab("universal")}
        >
          Universal Issues ({universalFindings.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === "domain" ? "active" : ""}`}
          onClick={() => switchTab("domain")}
        >
          {domainName ? `${domainName.toUpperCase()} ` : "Domain "}Violations ({domainFindings.length})
        </button>
      </div>

      {activeTab === "domain" && (
        <p className="card-subtitle" style={{ marginTop: 0 }}>
          Domain violations are tracked separately and do not affect universal quality percentages.
        </p>
      )}

      <div className="filter-bar">
        <input
          type="text"
          placeholder="Search rule ID, column, or explanation..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ minWidth: 240 }}
        />

        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">All statuses</option>
          <option value="invalid">Invalid</option>
          <option value="missing">Missing</option>
          <option value="warning">Warning</option>
        </select>

        <select value={columnFilter} onChange={(e) => setColumnFilter(e.target.value)}>
          <option value="all">All columns</option>
          {columns.map((col) => (
            <option key={col} value={col}>
              {col}
            </option>
          ))}
        </select>
      </div>

      {filtered.length > 0 ? (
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
              {filtered.map((item, idx) => (
                <tr key={`${item.rule_id}-${item.row ?? "ds"}-${idx}`}>
                  <td>
                    <code>{item.rule_id}</code>
                  </td>
                  <td>
                    <span className={`badge ${item.status.toLowerCase()}`}>{item.status}</span>
                  </td>
                  <td>{item.column || "dataset"}</td>
                  <td>{item.row ?? "-"}</td>
                  <td>
                    {(() => {
                      const val = getObservedValue(item);
                      return val === null || val === undefined || val === "" ? "-" : String(val);
                    })()}
                  </td>
                  <td>{item.explanation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty-state">No matching issues for the current filters.</p>
      )}
    </section>
  );
}
