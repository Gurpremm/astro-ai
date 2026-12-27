import type {
  AuthUser,
  BillingConfig,
  BillingStatusResponse,
  DailyMemberInput,
  FamilyTimingResponse,
  FestivalDetailResponse,
  FlagshipCity,
  ManglikCheckResponse,
  ManglikMatchResponse,
  ManglikPersonInput,
  PanchangResponse,
  PlaceHit,
  SavedFamilyProfile,
  UpdatePreferencesInput,
  UserPurchase,
} from '../types/astro';

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function apiFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const resp = await fetch(url, {
    ...init,
    headers,
    credentials: 'include',
  });
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    let code: string | undefined;
    try {
      const errBody = await resp.json();
      if (typeof errBody?.detail === 'string') {
        msg = errBody.detail;
      } else if (errBody?.detail && typeof errBody.detail === 'object') {
        msg = errBody.detail.message || msg;
        code = errBody.detail.code;
      }
    } catch {
      // ignore non-JSON errors
    }
    throw new ApiError(msg, resp.status, code);
  }
  return (await resp.json()) as T;
}

export async function fetchCities(): Promise<{ cities: FlagshipCity[]; ephemeris_credit: string }> {
  return apiFetch('/api/cities');
}

export async function searchPlaces(query: string, limit = 8): Promise<PlaceHit[]> {
  const data = await apiFetch<{ results: PlaceHit[] }>(
    `/api/places/search?q=${encodeURIComponent(query)}&limit=${limit}`
  );
  return data.results;
}

export async function fetchCityPanchang(citySlug: string, dateStr?: string): Promise<PanchangResponse> {
  const qs = dateStr ? `?date=${encodeURIComponent(dateStr)}` : '';
  return apiFetch(`/api/panchang/${encodeURIComponent(citySlug)}${qs}`);
}

export async function fetchCityPanchangWeek(
  citySlug: string,
  dateStr?: string,
  days = 7
): Promise<{ city: FlagshipCity; start_date: string; days: PanchangResponse[] }> {
  const sp = new URLSearchParams({ days: String(days) });
  if (dateStr) sp.set('date', dateStr);
  return apiFetch(`/api/panchang/${encodeURIComponent(citySlug)}/week?${sp.toString()}`);
}

export async function fetchCoordsPanchang(params: {
  lat: number;
  lon: number;
  timezone?: string;
  city_label: string;
  date?: string;
}): Promise<PanchangResponse> {
  const sp = new URLSearchParams({
    lat: String(params.lat),
    lon: String(params.lon),
    city_label: params.city_label,
  });
  if (params.timezone) sp.set('timezone', params.timezone);
  if (params.date) sp.set('date', params.date);
  return apiFetch(`/api/panchang/by-coords?${sp.toString()}`);
}

export async function fetchFestivalDetail(
  year: number,
  citySlug: string,
  festivalSlug: string
): Promise<FestivalDetailResponse> {
  return apiFetch(
    `/api/festivals/${year}/${encodeURIComponent(citySlug)}/${encodeURIComponent(festivalSlug)}`
  );
}

export async function fetchSampleFamily(
  citySlug: string,
  dateStr?: string
): Promise<{ sample_profiles: SavedFamilyProfile[]; timing: FamilyTimingResponse }> {
  const sp = new URLSearchParams({ city: citySlug });
  if (dateStr) sp.set('date', dateStr);
  return apiFetch(`/api/daily/sample?${sp.toString()}`);
}

export async function computeFamilyTiming(payload: {
  city_slug: string;
  date?: string;
  members: DailyMemberInput[];
}): Promise<FamilyTimingResponse> {
  return apiFetch('/api/daily/family', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchMyFamily(
  citySlug?: string,
  dateStr?: string
): Promise<{ profiles: SavedFamilyProfile[]; timing: FamilyTimingResponse | null }> {
  const sp = new URLSearchParams();
  if (citySlug) sp.set('city', citySlug);
  if (dateStr) sp.set('date', dateStr);
  const q = sp.toString() ? `?${sp.toString()}` : '';
  return apiFetch(`/api/daily/my-family${q}`);
}

export async function saveFamilyProfile(payload: {
  name: string;
  relationship_label: string;
  birth_date: string;
  birth_time: string;
  place_name: string;
  lat: number;
  lon: number;
  timezone?: string;
}): Promise<{ profile: SavedFamilyProfile }> {
  return apiFetch('/api/daily/profiles', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateFamilyProfile(
  profileId: string,
  payload: {
    name: string;
    relationship_label: string;
    birth_date: string;
    birth_time: string;
    place_name: string;
    lat: number;
    lon: number;
    timezone?: string;
  }
): Promise<{ profile: SavedFamilyProfile }> {
  return apiFetch(`/api/daily/profiles/${encodeURIComponent(profileId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function deleteFamilyProfile(profileId: string): Promise<{ deleted: boolean }> {
  return apiFetch(`/api/daily/profiles/${encodeURIComponent(profileId)}`, {
    method: 'DELETE',
  });
}

export async function explainDailyTiming(payload: {
  facts: Record<string, string | number | boolean>;
  default_explanation: string;
  language?: 'english' | 'hindi' | 'punjabi';
}): Promise<{ explanation: string; source: string; cached: boolean }> {
  return apiFetch('/api/daily/explain', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function checkManglik(payload: ManglikPersonInput): Promise<ManglikCheckResponse> {
  return apiFetch('/api/manglik/check', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function matchManglik(payload: {
  primary: ManglikPersonInput;
  partner?: ManglikPersonInput | null;
}): Promise<ManglikMatchResponse> {
  return apiFetch('/api/manglik/match', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchAuthMe(): Promise<{ authenticated: boolean; user: AuthUser | null }> {
  return apiFetch('/api/auth/me');
}

export async function requestMagicLink(
  email: string,
  nextPath: string
): Promise<{ sent: boolean; expires_in_minutes: number; dev_verify_url?: string; dev_otp_code?: string }> {
  return apiFetch('/api/auth/magic-link', {
    method: 'POST',
    body: JSON.stringify({ email, next_path: nextPath }),
  });
}

export async function verifyMagicOtp(
  email: string,
  code: string,
  nextPath: string
): Promise<{ authenticated: boolean; next_path: string; user: AuthUser }> {
  return apiFetch('/api/auth/verify-otp', {
    method: 'POST',
    body: JSON.stringify({ email, code, next_path: nextPath }),
  });
}

export async function updateUserPreferences(
  payload: UpdatePreferencesInput
): Promise<{ user: AuthUser }> {
  return apiFetch('/api/auth/preferences', {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function fetchUserPurchases(): Promise<{ purchases: UserPurchase[] }> {
  return apiFetch('/api/auth/purchases');
}

export async function joinBillingWaitlist(payload: {
  product_code: 'founding_annual' | 'manglik_pdf' | 'festival_alerts';
  email: string;
  billing_country: string;
  source_route: string;
}): Promise<{ joined: boolean; product_code: string }> {
  return apiFetch('/api/billing/waitlist', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function logoutSession(): Promise<void> {
  await apiFetch('/api/auth/logout', { method: 'POST' });
}

export async function fetchBillingConfig(): Promise<BillingConfig> {
  return apiFetch('/api/billing/config');
}

export async function startCheckout(payload: {
  product_code: 'founding_annual' | 'manglik_pdf';
  email: string;
  billing_country: string;
  terms_accepted: boolean;
  manglik_payload?: Record<string, unknown> | null;
}): Promise<{
  purchase_id: string;
  checkout_url: string;
  session_id: string;
  amount_cents: number;
  download_token: string;
}> {
  return apiFetch('/api/billing/checkout', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchBillingStatus(
  purchaseId: string,
  sessionId?: string,
  dlToken?: string
): Promise<BillingStatusResponse> {
  const sp = new URLSearchParams();
  if (sessionId) sp.set('session_id', sessionId);
  if (dlToken) sp.set('dl', dlToken);
  const q = sp.toString() ? `?${sp.toString()}` : '';
  return apiFetch(`/api/billing/status/${encodeURIComponent(purchaseId)}${q}`);
}
