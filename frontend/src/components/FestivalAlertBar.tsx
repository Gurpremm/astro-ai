import React, { useState } from 'react';
import { Bell, Check } from 'lucide-react';
import { joinBillingWaitlist } from '../lib/api';

const ALERT_STORAGE_KEY = 'vt_festival_alert_v1';

interface FestivalAlertBarProps {
  citySlug: string;
  cityShortName: string;
  country?: string;
  userEmail?: string;
  embedded?: boolean;
  sourceRoute?: string;
}

function readSavedCities(): string[] {
  try {
    const raw = window.localStorage.getItem(ALERT_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

function markCitySaved(slug: string): void {
  try {
    const next = Array.from(new Set([...readSavedCities(), slug]));
    window.localStorage.setItem(ALERT_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // ignore storage errors
  }
}

export const FestivalAlertBar: React.FC<FestivalAlertBarProps> = ({
  citySlug,
  cityShortName,
  country = 'US',
  userEmail = '',
  embedded = false,
  sourceRoute,
}) => {
  const [emailDraft, setEmailDraft] = useState<string | null>(null);
  const [pendingSlugs, setPendingSlugs] = useState<string[]>([]);
  const [errorState, setErrorState] = useState<{ slug: string; message: string } | null>(null);
  const [joinedSlugs, setJoinedSlugs] = useState<string[]>(() => readSavedCities());

  const alreadyJoined = joinedSlugs.includes(citySlug);
  const submitting = pendingSlugs.includes(citySlug);
  const error = errorState?.slug === citySlug ? errorState.message : '';
  const emailValue = emailDraft ?? userEmail;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const targetSlug = citySlug;
    const clean = emailValue.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(clean)) {
      setErrorState({ slug: targetSlug, message: 'Enter a valid email address.' });
      return;
    }
    setErrorState((prev) => (prev?.slug === targetSlug ? null : prev));
    setPendingSlugs((prev) => (prev.includes(targetSlug) ? prev : [...prev, targetSlug]));
    joinBillingWaitlist({
      product_code: 'festival_alerts',
      email: clean,
      billing_country: country || 'US',
      source_route: sourceRoute || `/panchang/${targetSlug}`,
    })
      .then(() => {
        markCitySaved(targetSlug);
        setJoinedSlugs((prev) => (prev.includes(targetSlug) ? prev : [...prev, targetSlug]));
      })
      .catch((err) => {
        setErrorState({
          slug: targetSlug,
          message: err instanceof Error ? err.message : 'Unable to save alert right now.',
        });
      })
      .finally(() => {
        setPendingSlugs((prev) => prev.filter((s) => s !== targetSlug));
      });
  };

  if (alreadyJoined) {
    return (
      <div
        className={`festival-alert-bar festival-alert-bar--done${embedded ? ' festival-alert-bar--embedded' : ''}`}
        role="status"
      >
        <Check size={15} style={{ color: 'var(--positive-ink)', flexShrink: 0 }} />
        <span>
          Festival alerts saved for <strong>{cityShortName}</strong> — we&apos;ll send a brief heads-up before Ekadashi &amp; India date splits.
        </span>
      </div>
    );
  }

  return (
    <form
      noValidate
      className={`festival-alert-bar${embedded ? ' festival-alert-bar--embedded' : ''}`}
      onSubmit={handleSubmit}
      aria-label="Free festival date alerts"
    >
      <div className="festival-alert-copy">
        <Bell size={15} style={{ color: 'var(--accent-brass)', flexShrink: 0 }} />
        <div>
          <div>
            Free 48-hour heads-up before <strong>{cityShortName}</strong> Ekadashi &amp; festival date splits.
          </div>
          <div className="festival-alert-meta">
            ~2 emails/month · Zero spam · Unsubscribe anytime.
          </div>
        </div>
      </div>
      <div className="festival-alert-controls">
        <input
          id="input-festival-alert-email"
          type="email"
          className="text-input festival-alert-input"
          placeholder="Email address"
          autoComplete="email"
          aria-label="Email for festival date alerts"
          aria-invalid={Boolean(error)}
          value={emailValue}
          onChange={(e) => {
            setEmailDraft(e.target.value);
            if (error) setErrorState(null);
          }}
        />
        <button
          id="btn-festival-alert-submit"
          type="submit"
          className="btn-secondary festival-alert-btn"
          disabled={submitting}
        >
          {submitting ? 'Saving…' : `Send ${cityShortName} alerts`}
        </button>
      </div>
      {error && (
        <div className="festival-alert-error" role="alert">
          {error}
        </div>
      )}
    </form>
  );
};
