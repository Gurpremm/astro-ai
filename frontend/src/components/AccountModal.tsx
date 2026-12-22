import React, { useEffect, useState } from 'react';
import { FileDown, LogOut, Save, X } from 'lucide-react';
import { fetchUserPurchases, updateUserPreferences } from '../lib/api';
import type { AuthUser, FlagshipCity, UserPurchase } from '../types/astro';

interface AccountModalProps {
  open: boolean;
  user: AuthUser | null;
  cities: FlagshipCity[];
  onUserUpdated: (user: AuthUser) => void;
  onLogout: () => void;
  onClose: () => void;
}

const BRIEF_HOURS = [4, 5, 6, 7, 8, 9, 10];

function formatHour(hour: number): string {
  const suffix = hour >= 12 ? 'PM' : 'AM';
  const h12 = hour % 12 === 0 ? 12 : hour % 12;
  return `${h12}:00 ${suffix} local`;
}

const AccountModalInner: React.FC<{
  user: AuthUser;
  cities: FlagshipCity[];
  onUserUpdated: (user: AuthUser) => void;
  onLogout: () => void;
  onClose: () => void;
}> = ({ user, cities, onUserUpdated, onLogout, onClose }) => {
  const [homeCity, setHomeCity] = useState(user.home_city_slug || 'bay-area');
  const [briefEnabled, setBriefEnabled] = useState(Boolean(user.email_brief_enabled));
  const [briefHour, setBriefHour] = useState(
    typeof user.brief_hour_local === 'number' ? user.brief_hour_local : 6
  );
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [error, setError] = useState('');
  const [purchases, setPurchases] = useState<UserPurchase[]>([]);
  const [loadingPurchases, setLoadingPurchases] = useState(true);

  useEffect(() => {
    let active = true;
    fetchUserPurchases()
      .then((res) => {
        if (active) setPurchases(res.purchases || []);
      })
      .catch(() => {
        if (active) setPurchases([]);
      })
      .finally(() => {
        if (active) setLoadingPurchases(false);
      });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      active = false;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [onClose]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    setError('');
    try {
      const res = await updateUserPreferences({
        home_city_slug: homeCity,
        email_brief_enabled: briefEnabled,
        brief_hour_local: briefHour,
      });
      onUserUpdated(res.user);
      setSavedMsg('Preferences saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save preferences.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="account-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-dialog">
        <div className="modal-head">
          <div>
            <h2 id="account-modal-title" className="section-title" style={{ margin: 0 }}>
              Account &amp; Preferences
            </h2>
            <div style={{ fontSize: 13, color: 'var(--ink-secondary)', marginTop: 2 }}>
              {user.email}
              {user.founding_member_active && (
                <span className="traffic-badge traffic-badge--green" style={{ marginLeft: 8 }}>
                  Founding Member
                </span>
              )}
            </div>
          </div>
          <button
            id="btn-close-account"
            type="button"
            className="btn-ghost"
            style={{ minHeight: 38, padding: '6px 10px' }}
            onClick={onClose}
            aria-label="Close account dialog"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSave} className="account-section">
          <div className="field-group">
            <label className="field-label" htmlFor="select-account-city">
              Default home city
            </label>
            <select
              id="select-account-city"
              className="text-input"
              value={homeCity}
              onChange={(e) => setHomeCity(e.target.value)}
            >
              {cities.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name} ({c.region_label})
                </option>
              ))}
            </select>
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="select-account-hour">
              Morning brief delivery time
            </label>
            <select
              id="select-account-hour"
              className="text-input"
              value={briefHour}
              onChange={(e) => setBriefHour(Number(e.target.value))}
            >
              {BRIEF_HOURS.map((hr) => (
                <option key={hr} value={hr}>
                  {formatHour(hr)}
                </option>
              ))}
            </select>
          </div>

          <label className="checkbox-row" htmlFor="chk-account-briefs">
            <input
              id="chk-account-briefs"
              type="checkbox"
              checked={briefEnabled}
              onChange={(e) => setBriefEnabled(e.target.checked)}
            />
            <span>
              Send daily family timing email briefs.
              {!user.founding_member_active && (
                <span style={{ display: 'block', color: 'var(--ink-muted)', marginTop: 2 }}>
                  Daily email delivery requires an active Founding Member Pass.
                </span>
              )}
            </span>
          </label>

          {error && <div className="error-banner" style={{ margin: 0 }}>{error}</div>}
          {savedMsg && <div className="info-banner" style={{ margin: 0 }}>{savedMsg}</div>}

          <div className="btn-row" style={{ justifyContent: 'space-between' }}>
            <button id="btn-save-preferences" type="submit" className="btn-primary" disabled={saving}>
              <Save size={15} />
              {saving ? 'Saving…' : 'Save preferences'}
            </button>
            <button
              id="btn-account-logout"
              type="button"
              className="btn-ghost"
              onClick={() => {
                onClose();
                onLogout();
              }}
            >
              <LogOut size={15} />
              Sign out
            </button>
          </div>
        </form>

        <div className="account-section" style={{ borderTop: '1px solid var(--border-hairline)', paddingTop: 14, marginTop: 14 }}>
          <div className="metric-label" style={{ marginBottom: 6 }}>Reports &amp; Purchases</div>
          {loadingPurchases ? (
            <p style={{ margin: 0, fontSize: 13, color: 'var(--ink-muted)' }}>Loading purchase history…</p>
          ) : purchases.length === 0 ? (
            <p style={{ margin: 0, fontSize: 13, color: 'var(--ink-muted)' }}>
              No purchases yet. Your saved family charts stay accessible here anytime.
            </p>
          ) : (
            <ul className="purchase-list">
              {purchases.map((p) => (
                <li key={p.id} className="purchase-row">
                  <div>
                    <strong style={{ fontSize: 13.5 }}>
                      {p.product_code === 'manglik_pdf' ? 'Manglik Second Opinion PDF' : 'Founding Member Pass'}
                    </strong>
                    <div className="mono-num" style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                      ${(p.amount_cents / 100).toFixed(2)} {p.currency.toUpperCase()} · {p.status}
                    </div>
                  </div>
                  {p.pdf_download_url && (
                    <a className="btn-secondary" style={{ minHeight: 34, padding: '4px 10px', fontSize: 12.5 }} href={p.pdf_download_url}>
                      <FileDown size={14} />
                      PDF
                    </a>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};

export const AccountModal: React.FC<AccountModalProps> = ({ open, user, ...rest }) => {
  if (!open || !user) return null;
  return <AccountModalInner key={user.id} user={user} {...rest} />;
};
