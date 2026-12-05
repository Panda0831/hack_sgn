export interface AnalyticsPeriod {
  from: string;
  to: string;
}

export type AnalyticsHeatmapSource = 'inspections' | 'traffic_counts';

export interface AnalyticsOverview {
  period: AnalyticsPeriod;
  limitations: string[];
  // The backend count represents active vehicles created within the period.
  active_vehicles: number;
  compliant: number;
  non_compliant: number;
  unknown: number;
}

export interface DashboardTrends {
  fleet: Array<{
    month: string;
    tuk_tuk: number;
    cyclo_pousse: number;
  }>;
  inspections: Array<{
    month: string;
    compliant: number;
    non_compliant: number;
    unknown: number;
  }>;
}

export interface MobilityPulseCategory {
  category: 'TUK_TUK' | 'CYCLO_POUSSE' | 'UNKNOWN';
  label: string;
  count: number;
}

export interface MobilityPulse {
  period: AnalyticsPeriod;
  last_updated_at: string;
  filters: {
    granularity: 'day' | 'week' | 'month';
    category: string | null;
    zone: string | null;
    result: string | null;
  };
  summary: {
    total_controls: number;
    tuk_tuk_controls: number;
    cyclo_pousse_controls: number;
    unknown_category_controls: number;
    unique_vehicles: number;
    top_zone: string | null;
    top_road_axis: string | null;
    peak_observed_hour: number | null;
  };
  category_distribution: MobilityPulseCategory[];
  trend: Array<{
    period: string;
    tuk_tuk: number;
    cyclo_pousse: number;
    unknown: number;
  }>;
  hourly_activity: Array<{
    hour: number;
    tuk_tuk: number;
    cyclo_pousse: number;
    unknown: number;
  }>;
  zone_concentration: Array<{
    zone: string;
    total: number;
    tuk_tuk: number;
    cyclo_pousse: number;
  }>;
  road_axes: Array<{ axis: string; total: number }>;
  compliance_by_category: Array<{
    category: string;
    label: string;
    compliant: number;
    non_compliant: number;
    unknown: number;
    determined: number;
    compliance_rate: number | null;
  }>;
  non_compliance_reasons: Array<{ code: string; count: number }>;
  weekday_hour_heatmap: {
    period: AnalyticsPeriod;
    observed_days: number;
    data_available: boolean;
    cells: Array<{
      weekday: number;
      hour: number;
      tuk_tuk: number;
      cyclo_pousse: number;
      unknown: number;
    }>;
  };
  fleet_coverage: Array<{
    category: string;
    label: string;
    controlled_unique: number;
    active_fleet: number;
    reference_date: string;
    coverage_rate: number | null;
  }>;
  controls_vs_unique_vehicles: Array<{
    category: string;
    label: string;
    controls: number;
    unique_vehicles: number;
  }>;
  non_compliance_by_zone: Array<{
    zone: string;
    non_compliant: number;
    determined: number;
    unknown: number;
    rate: number | null;
    small_sample: boolean;
  }>;
  compliance_trend: Array<{
    period: string;
    category: string;
    compliant: number;
    non_compliant: number;
    determined: number;
    rate: number | null;
  }>;
  limitations: string[];
}

export interface AnalyticsDrivers {
  period: AnalyticsPeriod;
  limitations: string[];
  active_drivers: number;
  assigned_drivers: number;
  compliant: number;
  non_compliant: number;
  unknown: number;
}

export interface AnalyticsAnomaly {
  id: string;
  type: string;
  reference_id: string;
  status: 'SUSPECTED';
}

export interface PaginatedAnalyticsAnomalies {
  count: number;
  next: string | null;
  previous: string | null;
  results: AnalyticsAnomaly[];
}

export interface AnalyticsTraffic {
  period: AnalyticsPeriod;
  limitations: string[];
  observations: number;
  legacy_observations?: number;
  tuk_count: number;
  cyclo_count: number;
  observed_minutes: number;
  traffic_levels?: Partial<Record<'FLUID' | 'NORMAL' | 'DENSE' | 'BLOCKED', number>>;
}

export interface AnalyticsInspectionFrequencyZone {
  zone: string;
  tuk_tuk_count: number;
  cyclo_count: number;
  unidentified_count: number;
  total: number;
}

export interface AnalyticsInspectionFrequency {
  period: AnalyticsPeriod;
  limitations: string[];
  zones: AnalyticsInspectionFrequencyZone[];
}

export interface AnalyticsHeatmapFeature {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [longitude: number, latitude: number];
  };
  properties: {
    count: number;
    tuk_tuk: number;
    cyclo_pousse: number;
    unknown: number;
  };
}

export interface AnalyticsHeatmap {
  period: AnalyticsPeriod;
  limitations: string[];
  source: AnalyticsHeatmapSource;
  features: {
    type: 'FeatureCollection';
    features: AnalyticsHeatmapFeature[];
  };
}

export interface AnalyticsQuotaSimulation {
  zone?: string | null;
  current_active: number;
  proposed_quota: number;
  difference: number;
  limitations: string[];
}

export interface AiAgentRun {
  id: string;
  agent: string;
  status: string;
  answer: string;
  sources: string[];
  limitations: string[];
  created_at: string;
}
