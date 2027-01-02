export interface DatasetMetadata {
  filename: string;
  format: string;
  row_count: number;
  column_count: number;
  columns?: string[];
  file_size_bytes?: number;
}

export interface CellDistribution {
  eligible_cells: number;
  populated_eligible_cells: number;
  evaluated_populated_cells: number;
  evaluated_eligible_cells: number;
  valid_cells: number;
  invalid_cells: number;
  missing_cells: number;
  not_applicable_cells: number;
  unevaluated_cells: number;
  valid_percentage: number | null;
  invalid_percentage: number | null;
  missing_percentage: number | null;
}

export interface MetricDetail {
  percentage: number | null;
  numerator: number;
  denominator: number;
  formula: string;
  duplicate_records?: number;
  failed_records?: number;
}

export interface ColumnSummary {
  column: string;
  valid_cells: number;
  invalid_cells: number;
  missing_cells: number;
  not_applicable_cells: number;
  unevaluated_cells: number;
  eligible_cells: number;
  valid_percentage: number | null;
  invalid_percentage: number | null;
  missing_percentage: number | null;
  completeness: number | null;
  validity: number | null;
  validation_coverage: number | null;
  issue_count: number;
  anomaly_count: number;
}

export interface DomainSummary {
  domain: string;
  total_findings: number;
  violation_count: number;
  warning_count: number;
  by_rule: Record<string, number>;
  by_column: Record<string, number>;
  note: string;
}

export interface QualityMetricsBlock {
  cell_distribution: CellDistribution;
  metrics: {
    completeness: MetricDetail;
    validity: MetricDetail;
    uniqueness: MetricDetail;
    consistency: MetricDetail;
    anomaly_rate: MetricDetail;
    validation_coverage: MetricDetail;
  };
  column_summaries: ColumnSummary[];
  counts: {
    total_universal_findings: number;
    invalid_findings: number;
    missing_findings: number;
    anomaly_warnings: number;
    duplicate_row_count: number;
    domain_violation_count: number;
  };
  domain_summary: DomainSummary | null;
}

export interface Finding {
  rule_id: string;
  status: string;
  column?: string | null;
  row?: number | null;
  value?: unknown;
  observed_value?: unknown;
  explanation: string;
  category?: string;
}

export interface ColumnProfile {
  dtype?: string;
  row_count?: number;
  mean?: number | null;
  median?: number | null;
  std?: number | null;
  min?: number | string | null;
  max?: number | string | null;
  unique_count?: number;
  missing_count?: number;
  missing_ratio?: number;
  top_values?: Record<string, number>;
  patterns?: unknown;
  distribution?: unknown;
}

export interface SemanticSuggestion {
  column: string;
  suggested_type?: string | null;
  confirmed_type?: string;
  confidence?: number;
  status?: string;
  source?: string | null;
  candidates?: string[];
  needs_confirmation?: boolean;
  reason?: string;
}

export interface AnalysisResponse {
  analysis_id: string;
  analyzed_at: string;
  metadata: DatasetMetadata;
  preview_rows: Record<string, unknown>[];
  metrics: QualityMetricsBlock;
  universal_checks: {
    findings: Finding[];
    [key: string]: unknown;
  };
  profile: {
    columns: Record<string, ColumnProfile>;
    anomalies: Finding[];
    [key: string]: unknown;
  };
  semantics: {
    suggestions: SemanticSuggestion[];
    [key: string]: unknown;
  };
  domain_results: {
    domain: string;
    findings: Finding[];
    [key: string]: unknown;
  } | null;
  confirmed_semantics: Record<string, string>;
  integration_warnings: string[];
}

export interface ModuleStatusItem {
  owner: string;
  module: string;
  available: boolean;
  error?: string;
}

export interface HealthResponse {
  status: string;
  missing_modules: string[];
  modules: Record<string, ModuleStatusItem>;
}

export type ReportFormat = "csv" | "excel" | "pdf";
