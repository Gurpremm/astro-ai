import React, { useState } from 'react';
import { Mail, X } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { ApiError, requestMagicLink } from '../lib/api';

interface AuthModalProps {
  open: boolean;
  nextPath: string;
  onClose: () => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({ open, nextPath, onClose }) => {
  const { brandName } = useBrandConfig();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sentInfo, setSentInfo] = useState<{ expires: number; devUrl?: string } | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await requestMagicLink(email.trim(), nextPath || '/daily');
      setSentInfo({
        expires: res.expires_in_minutes,
        devUrl: res.dev_verify_url,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to send magic link right now.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="auth-modal-title">
      <div className="modal-dialog">
        <div className="modal-head">
          <h2 id="auth-modal-title" className="section-title" style={{ margin: 0 }}>
            Sign in to {brandName}
          </h2>
          <button
            id="btn-close-auth"
            type="button"
            className="btn-ghost"
            style={{ minHeight: 38, padding: '6px 10px' }}
            onClick={onClose}
            aria-label="Close sign in dialog"
          >
            <X size={18} />
          </button>
        </div>

        <p style={{ color: 'var(--ink-secondary)', marginTop: 0, fontSize: 14 }}>
          No passwords to remember. We email a single-use sign-in link to sync your 5 family profiles across devices.
        </p>

        {sentInfo ? (
          <div className="info-banner">
            <p style={{ margin: '0 0 8px', fontWeight: 600 }}>
              Check your email — link valid for {sentInfo.expires} minutes.
            </p>
            {sentInfo.devUrl && (
              <p style={{ margin: 0, fontSize: 13 }}>
                Local dev mode:{' '}
                <a id="link-dev-verify" href={sentInfo.devUrl}>
                  Click here to sign in immediately
                </a>
              </p>
            )}
          </div>
        ) : (
          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="field-group">
              <label className="field-label" htmlFor="input-auth-email">
                Email address
              </label>
              <input
                id="input-auth-email"
                type="email"
                required
                className="text-input"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            {error && <div className="error-banner">{error}</div>}

            <button id="btn-send-magic-link" type="submit" className="btn-primary" disabled={busy}>
              <Mail size={16} />
              {busy ? 'Sending link…' : 'Email one-click sign-in link'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
