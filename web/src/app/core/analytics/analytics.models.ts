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
