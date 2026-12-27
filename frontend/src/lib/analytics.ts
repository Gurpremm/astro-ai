export type FunnelEventName =
  | 'page_view'
  | 'city_switch'
  | 'date_change'
  | 'share_modal_open'
  | 'card_share'
  | 'whatsapp_share_click'
  | 'sample_family_load'
  | 'daily_dob_submit'
  | 'daily_explain_click'
  | 'cta_click'
  | 'paywall_open'
  | 'manglik_check'
  | 'manglik_match'
  | 'checkout_start'
  | 'checkout_blocked_geo'
  | 'waitlist_join'
  | 'brief_click';

const ATTR_STORAGE_KEY = 'vt_attr_v1';

interface SessionAttribution {
  ref_host: string;
  landing_path: string;
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
}

function sanitizeToken(raw: string | null): string | undefined {
  if (!raw) return undefined;
  const clean = raw.trim().replace(/[^a-zA-Z0-9._-]/g, '').slice(0, 40);
  return clean || undefined;
}

function getExternalReferrerHost(): string {
  try {
    if (!document.referrer) return 'direct';
    const refUrl = new URL(document.referrer);
    if (refUrl.hostname === window.location.hostname) return 'direct';
    return refUrl.hostname.toLowerCase().replace(/^www\./, '').slice(0, 64) || 'direct';
  } catch {
    return 'direct';
  }
}

function readSessionAttribution(): SessionAttribution {
  const fallback: SessionAttribution = {
    ref_host: 'direct',
    landing_path: '/',
  };
  if (typeof window === 'undefined') return fallback;

  try {
    const raw = window.sessionStorage.getItem(ATTR_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<SessionAttribution>;
      if (parsed && typeof parsed.ref_host === 'string' && typeof parsed.landing_path === 'string') {
        return {
          ref_host: parsed.ref_host,
          landing_path: parsed.landing_path,
          ...(parsed.utm_source ? { utm_source: parsed.utm_source } : {}),
          ...(parsed.utm_medium ? { utm_medium: parsed.utm_medium } : {}),
          ...(parsed.utm_campaign ? { utm_campaign: parsed.utm_campaign } : {}),
        };
      }
    }
  } catch {
    // ignore storage failures
  }

  const params = new URLSearchParams(window.location.search);
  const utm_source = sanitizeToken(params.get('utm_source'));
  const utm_medium = sanitizeToken(params.get('utm_medium'));
  const utm_campaign = sanitizeToken(params.get('utm_campaign'));
  const fresh: SessionAttribution = {
    ref_host: getExternalReferrerHost(),
    landing_path: (window.location.pathname || '/').slice(0, 120),
    ...(utm_source ? { utm_source } : {}),
    ...(utm_medium ? { utm_medium } : {}),
    ...(utm_campaign ? { utm_campaign } : {}),
  };

  try {
    window.sessionStorage.setItem(ATTR_STORAGE_KEY, JSON.stringify(fresh));
  } catch {
    // ignore storage failures (e.g. private browsing restrictions)
  }
  return fresh;
}

export function trackEvent(
  eventName: FunnelEventName,
  route: string,
  citySlug = '',
  meta: Record<string, string | number | boolean> = {}
): void {
  try {
    const attr = readSessionAttribution();
    const device = typeof window !== 'undefined' && window.innerWidth <= 720 ? 'mobile' : 'desktop';
    const enrichedMeta: Record<string, string | number | boolean> = {
      ref_host: attr.ref_host,
      device,
      landing_path: attr.landing_path,
      ...(attr.utm_source ? { utm_source: attr.utm_source } : {}),
      ...(attr.utm_medium ? { utm_medium: attr.utm_medium } : {}),
      ...(attr.utm_campaign ? { utm_campaign: attr.utm_campaign } : {}),
      ...meta,
    };

    void fetch('/api/analytics/event', {
      method: 'POST',
      credentials: 'include',
      keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event_name: eventName,
        route,
        city_slug: citySlug,
        meta: enrichedMeta,
      }),
    }).catch(() => undefined);
  } catch {
    // Non-blocking analytics
  }
}
