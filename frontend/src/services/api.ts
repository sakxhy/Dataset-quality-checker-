import axios from "axios";
import type {
  AnalysisResponse,
  HealthResponse,
  ReportFormat,
} from "../types";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
});

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>("/health");
  return response.data;
}

export async function analyzeDatasetFile(
  file: File,
  domain: string
): Promise<AnalysisResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (domain) {
    formData.append("domain", domain);
  }

  const response = await api.post<AnalysisResponse>("/analyze", formData);
  return response.data;
}

export async function confirmSemantics(
  analysisId: string,
  confirmedSemantics: Record<string, string>,
  domain: string | null
): Promise<AnalysisResponse> {
  const response = await api.post<AnalysisResponse>(
    `/analysis/${analysisId}/confirm-semantics`,
    {
      confirmed_semantics: confirmedSemantics,
      domain,
    }
  );
  return response.data;
}

export async function downloadReport(
  analysisId: string,
  format: ReportFormat,
  filenameStem: string
): Promise<void> {
  const response = await api.get(`/analysis/${analysisId}/report`, {
    params: { format },
    responseType: "blob",
  });

  const ext = format === "excel" ? "xlsx" : format;
  const blob = new Blob([response.data]);
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `${filenameStem}_quality_report.${ext}`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
