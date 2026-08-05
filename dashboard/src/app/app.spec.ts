import { TestBed } from '@angular/core/testing';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { provideHttpClient } from '@angular/common/http';
import { App } from './app';
import { SimulationState, StatusResponse } from './api.types';

describe('App', () => {
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    expect(app).toBeTruthy();
    flushInitialRequests();
  });

  it('should render dashboard data from the API', async () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    flushInitialRequests();
    await fixture.whenStable();
    fixture.detectChanges();

    const compiled = fixture.nativeElement as HTMLElement;
    expect(compiled.querySelector('h1')?.textContent).toContain('Engineering dashboard');
    expect(compiled.textContent).toContain('HOLD');
    expect(compiled.textContent).toContain('HEALTHY');
  });

  it('should start simulation through the API without local grade calculations', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    flushInitialRequests({ latest_state: null });

    fixture.componentInstance.start();
    http.expectOne('/api/simulation/start').flush({
      status: statusResponse(),
      state: stateResponse(),
    });
    http.expectOne('/api/diagnostics').flush({ events: [] });

    expect(fixture.componentInstance.latestState()?.evaluation.guidance).toBe('HOLD');
  });

  function flushInitialRequests(overrides: Partial<StatusResponse> = {}) {
    http.expectOne('/api/status').flush(statusResponse(overrides));
    http.expectOne('/api/terrain').flush({
      points: [
        { position: 0, elevation: 100 },
        { position: 10, elevation: 110 },
      ],
    });
    http.expectOne('/api/diagnostics').flush({ events: [] });
  }

  function statusResponse(overrides: Partial<StatusResponse> = {}): StatusResponse {
    return {
      running: false,
      mode: 'manual',
      fault: 'none',
      step_index: 0,
      latest_state: stateResponse(),
      ...overrides,
    };
  }

  function stateResponse(): SimulationState {
    return {
      reading: {
        position: 5,
        blade_elevation: 105,
        tolerance: 0.25,
        timestamp_seconds: 1,
        sensor_status: 'HEALTHY',
      },
      evaluation: {
        target_elevation: 105,
        signed_grade_error: 0,
        absolute_grade_error: 0,
        grade_status: 'ON_GRADE',
        guidance: 'HOLD',
        reason: 'within tolerance',
      },
      diagnostics: [],
    };
  }
});
