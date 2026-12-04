export interface AnalyticsPeriod {
  from: string;
  to: string;
}

export interface AnalyticsOverview {
  period: AnalyticsPeriod;
  limitations: string[];
  // The backend count represents active vehicles created within the period.
  active_vehicles: number;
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
  tuk_count: number;
  cyclo_count: number;
  observed_minutes: number;
}
