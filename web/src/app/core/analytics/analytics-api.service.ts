import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AnalyticsAnomaly,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsTraffic,
  PaginatedAnalyticsAnomalies,
} from './analytics.models';

const ANALYTICS_API = '/api/v1/analytics';

@Injectable({ providedIn: 'root' })
export class AnalyticsApiService {
  private readonly http = inject(HttpClient);

  getOverview(period: AnalyticsPeriod): Observable<AnalyticsOverview> {
    return this.http.get<AnalyticsOverview>(
      `${ANALYTICS_API}/overview/`,
      { params: this.periodParams(period) },
    );
  }

  getAnomalies(period: AnalyticsPeriod): Observable<PaginatedAnalyticsAnomalies> {
    return this.http.get<PaginatedAnalyticsAnomalies>(
      `${ANALYTICS_API}/anomalies/`,
      { params: this.periodParams(period).set('page', '1') },
    );
  }

  getTraffic(period: AnalyticsPeriod): Observable<AnalyticsTraffic> {
    return this.http.get<AnalyticsTraffic>(
      `${ANALYTICS_API}/traffic/`,
      { params: this.periodParams(period) },
    );
  }

  private periodParams(period: AnalyticsPeriod): HttpParams {
    return new HttpParams()
      .set('from', period.from)
      .set('to', period.to);
  }
}
