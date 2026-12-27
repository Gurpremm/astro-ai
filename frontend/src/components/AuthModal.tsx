import React, { useEffect, useState } from 'react';
import { KeyRound, Mail, X } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { ApiError, requestMagicLink, verifyMagicOtp } from '../lib/api';
import type { AuthUser } from '../types/astro';

interface AuthModalProps {
  open: boolean;
  nextPath: string;
  onAuthenticated: (user: AuthUser) => void;
  onClose: () => void;
}

const AuthModalInner: React.FC<Omit<AuthModalProps, 'open'>> = ({
  nextPath,
  onAuthenticated,
  onClose,
}) => {
  const { brandName } = useBrandConfig();
  const [email, setEmail] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState('');
  const [cooldown, setCooldown] = useState(0);
  const [sentInfo, setSentInfo] = useState<{
    expires: number;
    devUrl?: string;
    devOtp?: string;
  } | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = window.setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearTimeout(t);
  }, [cooldown]);

  const sendCode = async () => {
    setError('');
    setBusy(true);
    try {
      const res = await requestMagicLink(email.trim(), nextPath || '/daily');
      setSentInfo({
        expires: res.expires_in_minutes,
        devUrl: res.dev_verify_url,
        devOtp: res.dev_otp_code,
      });
      setOtpCode('');
      setCooldown(30);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to send sign-in code right now.');
    } finally {
      setBusy(false);
    }
  };

  const handleRequestSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(clean)) {
      setError('Enter a valid email address.');
      return;
    }
    void sendCode();
  };

  const handleVerifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = otpCode.replace(/\D/g, '').slice(0, 6);
    if (cleaned.length !== 6) {
      setError('Enter the 6-digit code from your email.');
      return;
    }
    setError('');
    setVerifying(true);
    try {
      const res = await verifyMagicOtp(email.trim(), cleaned, nextPath || '/daily');
      onAuthenticated(res.user);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Invalid or expired sign-in code.');
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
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

        <p style={{ color: 'var(--ink-secondary)', marginTop: 0, marginBottom: 10, fontSize: 14 }}>
          No passwords required. Enter your email to receive both a 6-digit code and a one-click sign-in link (new accounts are created automatically).
        </p>

        {sentInfo ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="info-banner" style={{ margin: 0 }}>
              <p style={{ margin: '0 0 6px', fontWeight: 600 }}>
                Code sent to {email.trim()} · expires in {sentInfo.expires} minutes.
              </p>
              <p style={{ margin: 0, fontSize: 12.5 }}>
                Entering the 6-digit code here works smoothly even when mobile email apps open links separately.
              </p>
              {(sentInfo.devOtp || sentInfo.devUrl) && (
                <div style={{ marginTop: 8, fontSize: 12.5 }}>
                  {sentInfo.devOtp && (
                    <div>
                      Local dev OTP: <strong id="dev-otp-code" className="mono-num">{sentInfo.devOtp}</strong>
                    </div>
                  )}
                  {sentInfo.devUrl && (
                    <div>
                      Local dev link:{' '}
                      <a id="link-dev-verify" href={sentInfo.devUrl}>
                        Click to sign in directly
                      </a>
                    </div>
                  )}
                </div>
              )}
            </div>

            <form onSubmit={handleVerifySubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="field-group">
                <label className="field-label" htmlFor="input-auth-otp">
                  6-digit verification code
                </label>
                <input
                  id="input-auth-otp"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  className="text-input otp-input mono-num"
                  placeholder="000000"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  autoFocus
                />
              </div>

              {error && <div className="error-banner" style={{ margin: 0 }}>{error}</div>}

              <button
                id="btn-verify-otp"
                type="submit"
                className="btn-primary"
                disabled={verifying || otpCode.length !== 6}
              >
                <KeyRound size={16} />
                {verifying ? 'Verifying code…' : 'Verify code & sign in'}
              </button>
            </form>

            <div className="btn-row" style={{ justifyContent: 'space-between' }}>
              <button
                id="btn-resend-code"
                type="button"
                className="btn-ghost"
                disabled={busy || cooldown > 0}
                onClick={() => void sendCode()}
              >
                {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend code'}
              </button>
              <button
                id="btn-change-email"
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setSentInfo(null);
                  setOtpCode('');
                  setError('');
                  setCooldown(0);
                }}
              >
                Use a different email
              </button>
            </div>
          </div>
        ) : (
          <form noValidate onSubmit={handleRequestSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <ul className="auth-perks-list" aria-label="Included with a free account" style={{ marginBottom: 0 }}>
              <li>Save your home city across devices</li>
              <li>Keep your free birth chart ready for daily timing</li>
              <li>Optional daily timing brief preferences</li>
            </ul>
            <div className="field-group">
              <label className="field-label" htmlFor="input-auth-email">
                Email address
              </label>
              <input
                id="input-auth-email"
                type="email"
                className="text-input"
                placeholder="you@example.com"
                aria-invalid={Boolean(error)}
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (error) setError('');
                }}
              />
            </div>

            {error && <div className="error-banner" role="alert" style={{ margin: 0 }}>{error}</div>}

            <button id="btn-send-magic-link" type="submit" className="btn-primary" disabled={busy}>
              <Mail size={16} />
              {busy ? 'Sending code…' : 'Email sign-in code & link'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export const AuthModal: React.FC<AuthModalProps> = ({ open, ...rest }) => {
  if (!open) return null;
  return <AuthModalInner {...rest} />;
};
