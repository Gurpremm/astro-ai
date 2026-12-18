export type FunnelEventName =
  | 'page_view'
  | 'city_switch'
  | 'card_share'
  | 'whatsapp_share_click'
  | 'sample_family_load'
  | 'daily_explain_click'
  | 'manglik_check'
  | 'manglik_match'
  | 'checkout_start'
  | 'checkout_blocked_geo';

export function trackEvent(
  eventName: FunnelEventName,
  route: string,
  citySlug = '',
  meta: Record<string, string | number | boolean> = {}
): void {
  try {
    void fetch('/api/analytics/event', {
      method: 'POST',
      credentials: 'include',
      keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event_name: eventName,
        route,
        city_slug: citySlug,
        meta,
      }),
    }).catch(() => undefined);
  } catch {
    // Non-blocking analytics
  }
}
