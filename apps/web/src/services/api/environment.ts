import { apiFetch } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";

export type RiskCategory = "LOW" | "MODERATE" | "HIGH" | "CRITICAL";
export type RainfallProfile = "none" | "heavy_rain" | "extreme_rain";

export interface LocationCoordinates {
  city: CityId;
  label: string;
  lat: number;
  lng: number;
  timezone: string;
}

export interface CurrentWeatherObservation {
  temperature_c: number | null;
  rainfall_mm_hr: number | null;
  precipitation_mm_hr: number | null;
  wind_speed_kmh: number | null;
  weather_code: number | null;
  weather_label: string;
  observation_time: string | null;
}

export interface HourlyWeatherPoint {
  time_iso: string;
  hour_label: string;
  precipitation_mm: number;
  rain_mm: number;
  wind_speed_kmh: number | null;
  weather_code: number | null;
  weather_label: string;
}

export interface WeatherSnapshot {
  status: "live" | "unavailable";
  source: string;
  cache_hit: boolean;
  fetched_at: string;
  coordinates: LocationCoordinates;
  current: CurrentWeatherObservation | null;
  hourly_next_3h: HourlyWeatherPoint[];
  warnings: string[];
  error_detail: string | null;
}

export interface TidalObservation {
  provider_name: string;
  available: boolean;
  verified: boolean;
  simulated: boolean;
  state: string;
  tide_height_m: number | null;
  tidal_stress_score: number | null;
  next_high_tide_note: string | null;
  note: string;
}

export interface MumbaiEnvironmentalStatus {
  city: "mumbai";
  region_type: "coastal";
  rainfall_intensity_mm_hr: number | null;
  forecast_3h_total_mm: number | null;
  boom_fill_pct: number | null;
  boom_fill_source: string;
  coastal_tidal_risk: string;
  overflow_backflush_risk: string;
  tidal: TidalObservation;
}

export interface JaipurEnvironmentalStatus {
  city: "jaipur";
  region_type: "inland";
  rainfall_intensity_mm_hr: number | null;
  forecast_3h_total_mm: number | null;
  waterway_runoff_risk: string;
  drainage_overflow_potential: string;
  boom_stress_indicator: string;
  boom_fill_pct: number | null;
  boom_fill_source: string;
}

export interface RiskFactor {
  key: string;
  label: string;
  available: boolean;
  raw_value: string;
  normalized_score: number | null;
  configured_weight: number;
  effective_weight: number;
  weighted_contribution: number;
  source_type: "live" | "vision_estimate" | "simulated" | "unavailable";
}

export interface DataFreshnessInfo {
  weather_status: "live" | "unavailable";
  weather_source: string;
  weather_fetched_at: string;
  boom_fill_source: string;
  tide_source: string | null;
  simulation_active: boolean;
}

export interface EnvironmentalRiskAssessment {
  city: CityId;
  overall_score: number;
  category: RiskCategory;
  factors: RiskFactor[];
  missing_inputs: string[];
  explanation: string;
  simulation_active: boolean;
  freshness: DataFreshnessInfo;
}

export interface RiskForecastPoint {
  horizon: string;
  hour_label: string;
  predicted_rainfall_mm_hr: number | null;
  expected_stress_score: number;
  predicted_category: RiskCategory;
  boom_overflow_warning: boolean;
  warning_detail: string | null;
  observation_type: "weather_forecast" | "simulated_projection" | "unavailable";
}

export interface ThreeHourRiskForecast {
  city: CityId;
  simulation_active: boolean;
  distinction_note: string;
  weather_source: string;
  fetched_at: string;
  points: RiskForecastPoint[];
}

export interface SimulationConfig {
  city: CityId;
  enabled: boolean;
  rainfall_profile: RainfallProfile;
  mumbai_high_tide: boolean;
  simulated_boom_fill_pct: number | null;
  jaipur_heavy_runoff: boolean;
  updated_at: string | null;
}

export interface SimulationUpdatePayload {
  city: CityId;
  enabled: boolean;
  rainfall_profile: RainfallProfile;
  mumbai_high_tide: boolean;
  simulated_boom_fill_pct: number | null;
  jaipur_heavy_runoff: boolean;
}

export interface EnvironmentalAlertView {
  id: string;
  city: CityId;
  severity: "info" | "warning" | "critical";
  category: string;
  title: string;
  detail: string;
  risk_score: number;
  is_simulated: boolean;
  source: string;
  created_at: string;
}

export interface EnvironmentalOverviewResponse {
  city: CityId;
  weather: WeatherSnapshot;
  mumbai: MumbaiEnvironmentalStatus | null;
  jaipur: JaipurEnvironmentalStatus | null;
  risk: EnvironmentalRiskAssessment;
  risk_forecast: ThreeHourRiskForecast;
  simulation: SimulationConfig;
  alerts: EnvironmentalAlertView[];
}

export async function fetchEnvironmentOverview(
  city: CityId,
  refresh = false,
): Promise<EnvironmentalOverviewResponse> {
  const { data } = await apiFetch<EnvironmentalOverviewResponse>(
    `/api/v1/environment/overview?city=${encodeURIComponent(city)}&refresh=${refresh ? "true" : "false"}`,
    { timeoutMs: 12000 },
  );
  return data;
}

export async function updateEnvironmentSimulation(
  payload: SimulationUpdatePayload,
): Promise<EnvironmentalOverviewResponse> {
  const { data } = await apiFetch<EnvironmentalOverviewResponse>(
    "/api/v1/environment/simulation",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      timeoutMs: 12000,
    },
  );
  return data;
}
