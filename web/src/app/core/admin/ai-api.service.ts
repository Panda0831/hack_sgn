import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

export interface AgentRun {
  id: string;
  agent: string;
  status: string;
  answer: string | null;
  sources: unknown[];
  limitations: string[];
  created_at: string;
}

export interface AgentRunPage {
  count: number;
  next: string | null;
  previous: string | null;
  results: AgentRun[];
}

@Injectable({ providedIn: 'root' })
export class AiApiService {
  private readonly http = inject(HttpClient);

  chat(question: string): Observable<AgentRun> {
    return this.http.post<AgentRun>('/api/v1/ai/chat/', { question });
  }

  mobility(from: string, to: string, zone = ''): Observable<AgentRun> {
    const body: Record<string, string> = { from, to };
    if (zone.trim()) body['zone'] = zone.trim();
    return this.http.post<AgentRun>('/api/v1/ai/mobility/', body);
  }

  advice(proposed_quota: number): Observable<AgentRun> {
    return this.http.post<AgentRun>('/api/v1/ai/advice/', { proposed_quota });
  }

  verifyDossier(entityType: 'DRIVER' | 'VEHICLE', entityId: string): Observable<AgentRun> {
    return this.http.post<AgentRun>('/api/v1/ai/verify/', {
      entity_type: entityType,
      entity_id: entityId,
    });
  }

  history(): Observable<AgentRunPage> {
    const params = new HttpParams().set('page', '1').set('page_size', '100');
    return this.http.get<AgentRunPage>('/api/v1/ai/history/', { params });
  }
}
