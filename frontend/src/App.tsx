import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  analyzeDatasetFile,
  confirmSemantics,
  fetchHealth,
} from "./services/api";
import type { AnalysisResponse, Finding, HealthResponse } from "./types";
import FileUpload from "./components/FileUpload";
import DatasetSummary from "./components/DatasetSummary";
import QualityMetrics from "./components/QualityMetrics";
import ColumnAnalysis from "./components/ColumnAnalysis";
import IssuesTable from "./components/IssuesTable";
import SemanticSuggestions from "./components/SemanticSuggestions";
import ReportDownloads from "./components/ReportDownloads";

function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (err.message) return err.message;
  }
  return "Something went wrong while communicating with the backend API.";
}

function mergeAnomalies(
  profileAnomalies: Finding[],
  universalFindings: Finding[]
): Finding[] {
  const merged: Finding[] = [];
  const seen = new Set<string>();
  const addUnique = (item: Finding) => {
    const key = `${item.rule_id}|${item.column ?? ""}|${item.row ?? ""}|${item.explanation}`;
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(item);
    }
  };
  for (const item of profileAnomalies) addUnique(item);
  for (const item of universalFindings) {
    const status = String(item.status || "").toLowerCase();
    const category = String(item.category || "").toLowerCase();
    if (status === "warning" || category === "anomaly" || category === "outlier") {
      addUnique(item);
    }
  }
  return merged;
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string>("");
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [savingSemantics, setSavingSemantics] = useState<boolean>(false);
  const [error, setError] = useState<string>("");

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError("");
      })
      .catch(() => {
        setHealthError("Backend API is not reachable at /api.");
      });
  }, []);

  async function handleUpload(file: File, domain: string) {
    setLoading(true);
    setError("");
    try {
      const result = await analyzeDatasetFile(file, domain);
      setAnalysis(result);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmSemantics(
    confirmed: Record<string, string>,
    domain: string | null
  ) {
    if (!analysis) return;
    setSavingSemantics(true);
    setError("");
    try {
      const updated = await confirmSemantics(analysis.analysis_id, confirmed, domain);
      setAnalysis(updated);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSavingSemantics(false);
    }
  }

  const allModulesReady = health && health.missing_modules.length === 0;
  const combinedAnomalies = useMemo(() => {
    if (!analysis) return [];
    return mergeAnomalies(
      analysis.profile.anomalies || [],
      analysis.universal_checks.findings || []
    );
  }, [analysis]);
  const moduleErrors = useMemo(() => {
    if (!health) return [];
    return Object.values(health.modules).filter((mod) => !mod.available && mod.error);
  }, [health]);

  return (
    <div className="app-container">
      <header className="app-header">
        <div>
          <h1>Universal Dataset Quality Analyzer</h1>
          <p className="app-subtitle">
            Quality metrics, semantic review, anomaly warnings, and downloadable reports
          </p>
        </div>

        <div>
          {healthError ? (
            <span className="status-pill error">API Offline</span>
          ) : health ? (
            <span className={`status-pill ${allModulesReady ? "ok" : "partial"}`}>
              {allModulesReady
                ? "All Backend Modules Ready"
                : `${health.missing_modules.length} Module(s) Pending Integration`}
            </span>
          ) : (
            <span className="status-pill partial">Checking API...</span>
          )}
        </div>
      </header>

      {health && health.missing_modules.length > 0 && (
        <div className="alert warning">
          <strong>Integration Status:</strong> The following teammate modules are not available:
          <div className="module-list">
            {health.missing_modules.map((mod) => (
              <code key={mod} style={{ background: "#fff", padding: "0.15rem 0.45rem", borderRadius: 4 }}>
                {mod}
              </code>
            ))}
          </div>
          {moduleErrors.map((mod) => (
            <div key={mod.module} style={{ marginTop: "0.35rem", fontSize: "0.85rem" }}>
              <code>{mod.module}</code>: {mod.error}
            </div>
          ))}
        </div>
      )}

      {error && <div className="alert error">{error}</div>}

      <FileUpload loading={loading} onUpload={handleUpload} />

      {analysis && (
        <>
          {analysis.integration_warnings.map((warn, idx) => (
            <div key={idx} className="alert warning">
              {warn}
            </div>
          ))}

          <DatasetSummary
            metadata={analysis.metadata}
            analyzedAt={analysis.analyzed_at}
            previewRows={analysis.preview_rows}
          />

          <QualityMetrics metricsBlock={analysis.metrics} />

          <SemanticSuggestions
            suggestions={analysis.semantics.suggestions}
            confirmedSemantics={analysis.confirmed_semantics}
            activeDomain={analysis.domain_results?.domain || null}
            saving={savingSemantics}
            onConfirm={handleConfirmSemantics}
          />

          <ColumnAnalysis
            columnSummaries={analysis.metrics.column_summaries}
            profiles={analysis.profile.columns}
            anomalies={combinedAnomalies}
          />

          <IssuesTable
            universalFindings={analysis.universal_checks.findings}
            domainFindings={analysis.domain_results?.findings || []}
            domainName={analysis.domain_results?.domain}
          />

          <ReportDownloads
            analysisId={analysis.analysis_id}
            filename={analysis.metadata.filename}
            onError={setError}
          />
        </>
      )}

      <footer className="app-footer">
        Universal Dataset Quality Analyzer — Original datasets are never silently modified.
      </footer>
    </div>
  );
}
