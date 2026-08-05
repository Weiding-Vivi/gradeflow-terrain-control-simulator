import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import {
  DiagnosticsResponse,
  StartResponse,
  StatusResponse,
  TerrainResponse,
} from './api.types';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);

  getStatus(): Observable<StatusResponse> {
    return this.http.get<StatusResponse>('/api/status');
  }

  getTerrain(): Observable<TerrainResponse> {
    return this.http.get<TerrainResponse>('/api/terrain');
  }

  getDiagnostics(): Observable<DiagnosticsResponse> {
    return this.http.get<DiagnosticsResponse>('/api/diagnostics');
  }

  startSimulation(): Observable<StartResponse> {
    return this.http.post<StartResponse>('/api/simulation/start', {});
  }

  stopSimulation(): Observable<StatusResponse> {
    return this.http.post<StatusResponse>('/api/simulation/stop', {});
  }

  resetSimulation(): Observable<StatusResponse> {
    return this.http.post<StatusResponse>('/api/simulation/reset', {});
  }

  setFault(faultType: string): Observable<StatusResponse> {
    return this.http.post<StatusResponse>(`/api/faults/${faultType}`, {});
  }

  setMode(mode: 'manual' | 'automatic'): Observable<StatusResponse> {
    return this.http.post<StatusResponse>('/api/mode', { mode });
  }
}
