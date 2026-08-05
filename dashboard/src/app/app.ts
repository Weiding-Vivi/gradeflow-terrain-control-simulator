import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { forkJoin, Observable } from 'rxjs';

import { ApiService } from './api.service';
import {
  DiagnosticEvent,
  SimulationState,
  StatusResponse,
  TerrainPoint,
} from './api.types';

@Component({
  selector: 'app-root',
  imports: [FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App implements OnInit {
  private readonly api = inject(ApiService);

  readonly loading = signal(true);
  readonly busy = signal(false);
  readonly disconnected = signal(false);
  readonly error = signal<string | null>(null);
  readonly status = signal<StatusResponse | null>(null);
  readonly terrain = signal<TerrainPoint[]>([]);
  readonly diagnostics = signal<DiagnosticEvent[]>([]);
  readonly selectedMode = signal<'manual' | 'automatic'>('manual');
  readonly selectedFault = signal('sensor_unavailable');

  readonly latestState = computed<SimulationState | null>(
    () => this.status()?.latest_state ?? null,
  );

  readonly guidanceClass = computed(() => {
    const guidance = this.latestState()?.evaluation.guidance ?? 'UNKNOWN';
    return guidance.toLowerCase().replaceAll('_', '-');
  });

  ngOnInit(): void {
    this.refreshInitialState();
  }

  start(): void {
    this.runCommand(() => this.api.startSimulation(), (response) => {
      this.status.set(response.status);
      this.refreshDiagnostics();
    });
  }

  stop(): void {
    this.runCommand(() => this.api.stopSimulation(), (response) => {
      this.status.set(response);
    });
  }

  reset(): void {
    this.runCommand(() => this.api.resetSimulation(), (response) => {
      this.status.set(response);
      this.diagnostics.set([]);
    });
  }

  changeMode(mode: 'manual' | 'automatic'): void {
    this.selectedMode.set(mode);
    this.runCommand(() => this.api.setMode(mode), (response) => {
      this.status.set(response);
    });
  }

  injectFault(): void {
    this.runCommand(() => this.api.setFault(this.selectedFault()), (response) => {
      this.status.set(response);
    });
  }

  formatNumber(value: number | null | undefined, digits = 2): string {
    if (value === null || value === undefined) {
      return 'n/a';
    }
    return value.toFixed(digits);
  }

  private refreshInitialState(): void {
    this.loading.set(true);
    forkJoin({
      status: this.api.getStatus(),
      terrain: this.api.getTerrain(),
      diagnostics: this.api.getDiagnostics(),
    }).subscribe({
      next: ({ status, terrain, diagnostics }) => {
        this.status.set(status);
        this.selectedMode.set(status.mode);
        this.terrain.set(terrain.points);
        this.diagnostics.set(diagnostics.events);
        this.loading.set(false);
        this.disconnected.set(false);
        this.error.set(null);
      },
      error: () => {
        this.loading.set(false);
        this.disconnected.set(true);
        this.error.set('Python API is unavailable. Start the local API server and retry.');
      },
    });
  }

  private refreshDiagnostics(): void {
    this.api.getDiagnostics().subscribe({
      next: (response) => this.diagnostics.set(response.events),
      error: () => this.disconnected.set(true),
    });
  }

  private runCommand<T>(request: () => Observable<T>, onNext: (value: T) => void): void {
    this.busy.set(true);
    this.error.set(null);
    request().subscribe({
      next: (response: T) => {
        onNext(response);
        this.busy.set(false);
        this.disconnected.set(false);
      },
      error: () => {
        this.busy.set(false);
        this.disconnected.set(true);
        this.error.set('Command failed. Check that the Python API and C++ adapter are running.');
      },
    });
  }
}
