export interface FlagshipCity {
  slug: string;
  name: string;
  short_name: string;
  lat: number;
  lon: number;
  timezone: string;
  country: string;
  region_label: string;
}

export interface PlaceHit {
  name: string;
  display_name?: string;
  state: string;
  country_code: string;
  lat: number;
  lon: number;
  timezone?: string;
}

export interface TimeSegment {
  index: number;
  name: string;
  start_iso: string;
  end_iso: string | null;
  end_time: string;
  ends_next_day: boolean;
  number?: number;
  paksha?: string;
  full_name?: string;
  lord?: string;
  deity?: string;
  gana?: string;
  sanskrit?: string;
  english?: string;
  display?: string;
}

export interface DayWindow {
  start_iso: string;
  end_iso: string;
  display: string;
  wednesday_caution?: boolean;
}

export interface HoraItem extends DayWindow {
  index: number;
  lord: string;
  period: 'Day' | 'Night';
  quality: string;
}

export interface FestivalItem {
  cycle_uid: string;
  slug: string;
  name: string;
  category: string;
  lunar_month: string;
  date: string;
  date_display: string;
  start_local?: string;
  end_local?: string;
  extra: {
    smartha_date?: string;
    vaishnava_date?: string;
    parana_window?: string;
    smartha_parana_window?: string;
    puja_window?: string;
    transition_instant?: string;
    before_sunset?: boolean;
    punya_kala?: string;
    maha_punya_kala?: string;
    description?: string;
  };
  india_date: string;
  india_date_display: string;
  india_start_local?: string;
  india_end_local?: string;
  india_before_sunset?: boolean;
  differs_from_india: boolean;
  has_tradition_split: boolean;
  split_note: string;
}

export interface PanchangResponse {
  date: string;
  date_display: string;
  city_label: string;
  lat: number;
  lon: number;
  timezone: string;
  utc_offset: string;
  tz_abbr: string;
  ayanamsha: string;
  sunrise: string;
  sunset: string;
  next_sunrise: string;
  day_length: string;
  vara: {
    sanskrit: string;
    english: string;
    lord: string;
    weekday_sun0: number;
    color_bonus: string;
  };
  lunar_month: {
    index: number;
    amanta: string;
    purnimanta: string;
  };
  sun_sign: {
    index: number;
    sanskrit: string;
    english: string;
    display: string;
  };
  tithis: TimeSegment[];
  nakshatras: TimeSegment[];
  yogas: TimeSegment[];
  karanas: TimeSegment[];
  moon_rashis: TimeSegment[];
  windows: {
    brahma_muhurta: DayWindow;
    abhijit_muhurta: DayWindow;
    rahu_kaal: DayWindow;
    yamaganda: DayWindow;
    gulika_kaal: DayWindow;
  };
  horas: HoraItem[];
  upcoming_festivals: FestivalItem[];
  ephemeris_credit: string;
  city?: FlagshipCity;
}

export interface FestivalDetailResponse {
  year: number;
  city: FlagshipCity;
  festival: FestivalItem;
  matches: FestivalItem[];
  ephemeris_credit: string;
}

export interface DailyMemberInput {
  id?: string;
  name: string;
  relationship_label?: string;
  birth_date?: string;
  birth_time?: string;
  place_name?: string;
  lat?: number;
  lon?: number;
  timezone?: string;
  natal_moon_rashi?: number;
  natal_nakshatra_index?: number;
}

export interface DailyMemberTiming {
  member_id: string;
  name: string;
  natal_moon_sign: string;
  natal_nakshatra: string;
  status: 'GREEN' | 'AMBER' | 'RED';
  score: number;
  headline: string;
  chandrabala: {
    house_from_moon: number;
    description: string;
    score: number;
  };
  tarabala: {
    number: number;
    name: string;
    quality: string;
    score: number;
  };
  chandrashtama: {
    active_today: boolean;
    starts_later: boolean;
    note: string;
  };
  golden_windows: Array<{ label: string; display: string }>;
  avoid_windows: Array<{ label: string; display: string }>;
  day_color_bonus: string;
  lunar_birthday_today: boolean;
  birth_tithi_label: string | null;
  default_explanation: string;
  facts_for_explainer: Record<string, string | number | boolean>;
}

export interface FamilyTimingResponse {
  date: string;
  date_display: string;
  city_label: string;
  timezone: string;
  day_panchang_summary: {
    sunrise: string;
    sunset: string;
    tithi: string;
    nakshatra: string;
    rahu_kaal: string;
    abhijit_muhurta: string;
    day_color_bonus: string;
  };
  summary_counts: {
    GREEN: number;
    AMBER: number;
    RED: number;
  };
  members: DailyMemberTiming[];
  upcoming_festivals: FestivalItem[];
  ephemeris_credit: string;
}

export interface SavedFamilyProfile {
  id: string;
  name: string;
  relationship_label: string;
  birth_date: string;
  birth_time: string;
  place_name: string;
  lat: number;
  lon: number;
  timezone: string;
  natal_moon_rashi: number;
  natal_nakshatra_index: number;
}

export interface VargaChart {
  code: string;
  name: string;
  lagna_sign: number;
  lagna_rashi: string;
  houses: Record<string, string[]>;
  signs: Record<string, string[]>;
}

export interface ManglikRule {
  rule_id: string;
  triggered: boolean;
  title: string;
  citation: string;
  explanation: string;
}

export interface ManglikAnalysis {
  name: string;
  present: boolean;
  severity: string;
  verdict_headline: string;
  details: string;
  cancellations: string[];
  cancellation_rules: ManglikRule[];
  guidance: string;
  regional_note: string;
  placements: {
    lagna_sign?: string;
    mars_sign: string;
    mars_house_from_lagna: number;
    mars_house_from_moon: number;
    mars_house_from_venus: number;
    from_lagna_dosha: boolean;
    from_moon_dosha: boolean;
    from_venus_dosha: boolean;
    mars_dignity: string;
    mars_relationship: string;
    jupiter_aspects_mars: boolean;
  };
  d9_context: {
    mars_sign: string;
    mars_dignity: string;
    mars_vargottama: boolean;
    venus_sign: string;
    venus_dignity: string;
    seventh_lord: string;
    seventh_lord_house?: number;
    seventh_lord_dignity: string;
    d1_venus_dignity: string;
  };
  dasha_context: {
    mahadasha: string;
    antardasha: string;
    summary: string;
  };
  ethics_note: string;
}

export interface ManglikPersonInput {
  name: string;
  gender: string;
  birth_date: string;
  birth_time: string;
  place_name: string;
  lat: number;
  lon: number;
  timezone?: string;
  ayanamsha?: string;
  rahu_mode?: string;
}

export interface ManglikPersonResult {
  meta: Record<string, string | number>;
  vargas: {
    D1: VargaChart;
    D9: VargaChart;
  };
  d1_tables?: {
    grahas: Array<{ graha: string; dms?: string; retrograde?: boolean }>;
  };
  manglik: ManglikAnalysis;
}

export interface ManglikCheckResponse extends ManglikPersonResult {
  summary: Record<string, string>;
  dasha: Record<string, unknown>;
  ephemeris_credit: string;
}

export interface ManglikMatchResponse {
  primary: ManglikPersonResult;
  partner: ManglikPersonResult | null;
  comparison: {
    status: string;
    balanced: boolean;
    summary: string;
    primary_severity: string;
    partner_severity: string;
  } | null;
  ephemeris_credit: string;
}

export interface AuthUser {
  id: string;
  email: string;
  home_city_slug: string;
  home_timezone: string;
  email_brief_enabled: boolean;
  brief_hour_local: number;
  founding_member_active: boolean;
  subscription_expires_at: string | null;
}

export interface BillingConfig {
  brand_name: string;
  domain: string;
  support_email: string;
  manglik_price_usd: number;
  daily_founding_price_usd: number;
  daily_renewal_price_usd: number;
  allowed_countries: string[];
  stripe_configured: boolean;
  paypal_fallback_enabled: boolean;
  paypal_founding_url: string;
  paypal_manglik_url: string;
}

export interface BillingStatusResponse {
  purchase_id: string;
  product_code: 'founding_annual' | 'manglik_pdf';
  status: string;
  amount_cents: number;
  currency: string;
  fulfilled_at: string | null;
  pdf_download_url: string | null;
}

export interface UserPurchase {
  id: string;
  product_code: 'founding_annual' | 'manglik_pdf';
  amount_cents: number;
  currency: string;
  status: string;
  created_at: string | null;
  fulfilled_at: string | null;
  pdf_download_url: string | null;
}

export interface UpdatePreferencesInput {
  home_city_slug?: string;
  email_brief_enabled?: boolean;
  brief_hour_local?: number;
}
