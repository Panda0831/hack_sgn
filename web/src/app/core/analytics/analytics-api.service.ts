import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AiAgentRun,
  AnalyticsAnomaly,
  DashboardTrends,
  AnalyticsDrivers,
  AnalyticsHeatmap,
  AnalyticsHeatmapSource,
  AnalyticsInspectionFrequency,
  MobilityPulse,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsQuotaSimulation,
  AnalyticsTraffic,
  PaginatedAnalyticsAnomalies,
} from './analytics.models';

const ANALYTICS_API = '/api/v1/analytics';

@Injectable({ providedIn: 'root' })
export class AnalyticsApiService {
  private readonly http = inject(HttpClient);

  getOverview(period: AnalyticsPeriod, zone?: string): Observable<AnalyticsOverview> {
    return this.http.get<AnalyticsOverview>(`${ANALYTICS_API}/overview/`, {
      params: this.periodParams(period, zone),
    });
  }

  getDashboardTrends(period: AnalyticsPeriod, zone?: string): Observable<DashboardTrends> {
    return this.http.get<DashboardTrends>(`${ANALYTICS_API}/dashboard-trends/`, {
      params: this.periodParams(period, zone),
    });
  }

  getMobilityPulse(
    period: AnalyticsPeriod,
    options: {
      granularity?: 'day' | 'week' | 'month';
      category?: 'TUK_TUK' | 'CYCLO_POUSSE' | 'UNKNOWN';
      zone?: string;
      result?: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';
    } = {},
  ): Observable<MobilityPulse> {
    let params = this.periodParams(period);
    if (options.granularity) params = params.set('granularity', options.granularity);
    if (options.category) params = params.set('category', options.category);
    if (options.result) params = params.set('result', options.result);
    const zone = options.zone?.trim();
    if (zone) params = params.set('zone', zone);
    return this.http.get<MobilityPulse>(`${ANALYTICS_API}/mobility-pulse/`, { params });
  }

  getDrivers(period: AnalyticsPeriod, zone?: string): Observable<AnalyticsDrivers> {
    return this.http.get<AnalyticsDrivers>(`${ANALYTICS_API}/drivers/`, {
      params: this.periodParams(period, zone),
    });
  }

  getAnomalies(period: AnalyticsPeriod): Observable<PaginatedAnalyticsAnomalies> {
    return this.http.get<PaginatedAnalyticsAnomalies>(`${ANALYTICS_API}/anomalies/`, {
      params: this.periodParams(period).set('page', '1'),
    });
  }

  getTraffic(period: AnalyticsPeriod, zone?: string): Observable<AnalyticsTraffic> {
    return this.http.get<AnalyticsTraffic>(`${ANALYTICS_API}/traffic/`, {
      params: this.periodParams(period, zone),
    });
  }

  getInspectionFrequency(
    period: AnalyticsPeriod,
    zone?: string,
  ): Observable<AnalyticsInspectionFrequency> {
    return this.http.get<AnalyticsInspectionFrequency>(`${ANALYTICS_API}/inspection-frequency/`, {
      params: this.periodParams(period, zone),
    });
  }

  getHeatmap(
    period: AnalyticsPeriod,
    source: AnalyticsHeatmapSource,
    zone?: string,
  ): Observable<AnalyticsHeatmap> {
    return this.http.get<AnalyticsHeatmap>(`${ANALYTICS_API}/heatmap/`, {
      params: this.periodParams(period, zone).set('source', source),
    });
  }

  simulateQuota(proposedQuota: number, zone?: string): Observable<AnalyticsQuotaSimulation> {
    const normalizedZone = zone?.trim();
    const payload = normalizedZone
      ? { proposed_quota: proposedQuota, zone: normalizedZone }
      : { proposed_quota: proposedQuota };
    return this.http.post<AnalyticsQuotaSimulation>(`${ANALYTICS_API}/simulation/`, payload);
  }

  interpretMobility(period: AnalyticsPeriod, zone?: string): Observable<AiAgentRun> {
    const normalizedZone = zone?.trim();
    const payload = normalizedZone
      ? { from: period.from, to: period.to, zone: normalizedZone }
      : { from: period.from, to: period.to };
    return this.http.post<AiAgentRun>('/api/v1/ai/mobility/', payload);
  }

  interpretQuota(
    proposedQuota: number,
    zone?: string,
    period?: AnalyticsPeriod,
  ): Observable<AiAgentRun> {
    const normalizedZone = zone?.trim();
    const payload: {
      proposed_quota: number;
      zone?: string;
      from?: string;
      to?: string;
    } = { proposed_quota: proposedQuota };
    if (normalizedZone) payload.zone = normalizedZone;
    if (period) {
      payload.from = period.from;
      payload.to = period.to;
    }
    return this.http.post<AiAgentRun>('/api/v1/ai/advice/', payload);
  }

  private periodParams(period: AnalyticsPeriod, zone?: string): HttpParams {
    const params = new HttpParams().set('from', period.from).set('to', period.to);
    const normalizedZone = zone?.trim();
    return normalizedZone ? params.set('zone', normalizedZone) : params;
  }
}
