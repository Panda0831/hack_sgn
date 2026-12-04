import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AnalyticsAnomaly,
  AnalyticsHeatmap,
  AnalyticsHeatmapSource,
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

  getHeatmap(
    period: AnalyticsPeriod,
    source: AnalyticsHeatmapSource,
  ): Observable<AnalyticsHeatmap> {
    return this.http.get<AnalyticsHeatmap>(`${ANALYTICS_API}/heatmap/`, {
      params: this.periodParams(period).set('source', source),
    });
  }

  simulateQuota(proposedQuota: number): Observable<AnalyticsQuotaSimulation> {
    return this.http.post<AnalyticsQuotaSimulation>(`${ANALYTICS_API}/simulation/`, {
      proposed_quota: proposedQuota,
    });
  }

  private periodParams(period: AnalyticsPeriod, zone?: string): HttpParams {
    const params = new HttpParams().set('from', period.from).set('to', period.to);
    const normalizedZone = zone?.trim();
    return normalizedZone ? params.set('zone', normalizedZone) : params;
  }
}
