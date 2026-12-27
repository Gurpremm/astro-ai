import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Bell, Lock, X } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { ApiError, joinBillingWaitlist, startCheckout } from '../lib/api';

interface CheckoutModalProps {
  open: boolean;
  productCode: 'founding_annual' | 'manglik_pdf';
  defaultEmail?: string;
  manglikPayload?: Record<string, unknown> | null;
  onClose: () => void;
}

const CheckoutModalInner: React.FC<Omit<CheckoutModalProps, 'open'>> = ({
  productCode,
  defaultEmail = '',
  manglikPayload = null,
  onClose,
}) => {
  const cfg = useBrandConfig();
  const [email, setEmail] = useState(defaultEmail);
  const [country, setCountry] = useState('US');
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [waitlistJoined, setWaitlistJoined] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const isFounding = productCode === 'founding_annual';
  const showWaitlist = cfg.configLoaded && !cfg.stripeConfigured;
  const priceUsd = isFounding ? cfg.dailyFoundingPriceUsd : cfg.manglikPriceUsd;

  const headline = isFounding
    ? `Founding Member Pass — $${priceUsd}/yr`
    : `Manglik Second Opinion PDF — $${priceUsd}`;
  const subline = showWaitlist
    ? isFounding
      ? `Online card checkout is opening soon for US, Canada, and Australia. Leave your email to lock in the Year 1 Founding rate ($${priceUsd}/yr, renews at $${cfg.dailyRenewalPriceUsd}/yr) with a 30-day refund guarantee once billing opens.`
      : `Online card checkout is opening soon for US, Canada, and Australia. Leave your email to lock in early access at $${priceUsd} (30-day refund guarantee once billing opens).`
    : isFounding
      ? `Upfront Year 1 rate (renews at $${cfg.dailyRenewalPriceUsd}/yr). Backed by a 30-day no-questions refund guarantee.`
      : 'Complete ~6-page classical cancellation audit, D9 & Dasha timeline PDF. Backed by a 30-day full refund guarantee.';

  const isValidEmail = (val: string) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(val.trim());

  const handleCheckout = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isValidEmail(email)) {
      setError('Enter a valid email address.');
      return;
    }
    if (!termsAccepted) return;
    setError('');
    setSubmitting(true);
    trackEvent('checkout_start', window.location.pathname, '', { product_code: productCode, country });
    try {
      const res = await startCheckout({
        product_code: productCode,
        email: email.trim(),
        billing_country: country,
        terms_accepted: true,
        manglik_payload: productCode === 'manglik_pdf' ? manglikPayload : null,
      });
      if (res.checkout_url) {
        window.location.href = res.checkout_url;
      } else {
        setError('Checkout initialized without redirect URL.');
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === 'GEO_RESTRICTED') {
        trackEvent('checkout_blocked_geo', window.location.pathname, '', { country });
      }
      setError(err instanceof ApiError ? err.message : 'Unable to start checkout right now.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleWaitlist = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isValidEmail(email)) {
      setError('Enter a valid email address.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      await joinBillingWaitlist({
        product_code: productCode,
        email: email.trim(),
        billing_country: country,
        source_route: window.location.pathname,
      });
      setWaitlistJoined(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save early access request.');
    } finally {
      setSubmitting(false);
    }
  };

  const paypalUrl = isFounding ? cfg.paypalFoundingUrl : cfg.paypalManglikUrl;

  return createPortal(
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="checkout-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-dialog">
        <div className="modal-head">
          <h2 id="checkout-modal-title" className="section-title" style={{ margin: 0 }}>
            {headline}
          </h2>
          <button
            id="btn-close-checkout"
            type="button"
            className="btn-ghost"
            style={{ minHeight: 38, padding: '6px 10px' }}
            onClick={onClose}
            aria-label="Close checkout dialog"
          >
            <X size={18} />
          </button>
        </div>

        <p style={{ marginTop: 0, fontSize: 14, color: 'var(--ink-secondary)' }}>{subline}</p>

        {!cfg.configLoaded ? (
          <p style={{ margin: '12px 0', color: 'var(--ink-muted)', fontSize: 14 }}>
            Checking payment availability…
          </p>
        ) : showWaitlist ? (
          waitlistJoined ? (
            <div id="waitlist-success-banner" className="info-banner" style={{ margin: 0 }}>
              <strong>You&apos;re on the early access list.</strong> We&apos;ll notify {email.trim()} as soon as checkout opens so you can lock in ${priceUsd}.
            </div>
          ) : (
            <form noValidate onSubmit={handleWaitlist} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="field-group">
                <label className="field-label" htmlFor="input-checkout-email">
                  Email address
                </label>
                <input
                  id="input-checkout-email"
                  type="email"
                  required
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

              <div className="field-group">
                <label className="field-label" htmlFor="select-checkout-country">
                  Country (US, Canada, Australia rollout)
                </label>
                <select
                  id="select-checkout-country"
                  className="text-input"
                  value={country}
                  onChange={(e) => setCountry(e.target.value)}
                >
                  <option value="US">United States (US)</option>
                  <option value="CA">Canada (CA)</option>
                  <option value="AU">Australia (AU)</option>
                </select>
              </div>

              {error && <div className="error-banner" role="alert" style={{ margin: 0 }}>{error}</div>}

              <button
                id="btn-join-waitlist"
                type="submit"
                className="btn-primary"
                disabled={submitting || !email.trim()}
              >
                <Bell size={16} />
                {submitting ? 'Saving…' : `Notify me — lock in $${priceUsd}`}
              </button>

              {cfg.paypalFallbackEnabled && paypalUrl && (
                <a
                  id="link-paypal-fallback"
                  href={paypalUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary"
                >
                  Or pay via PayPal
                </a>
              )}
            </form>
          )
        ) : (
          <form noValidate onSubmit={handleCheckout} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="field-group">
              <label className="field-label" htmlFor="input-checkout-email">
                Receipt &amp; access email
              </label>
              <input
                id="input-checkout-email"
                type="email"
                required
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

            <div className="field-group">
              <label className="field-label" htmlFor="select-checkout-country">
                Billing country (US, Canada, Australia rollout)
              </label>
              <select
                id="select-checkout-country"
                className="text-input"
                value={country}
                onChange={(e) => setCountry(e.target.value)}
              >
                <option value="US">United States (US)</option>
                <option value="CA">Canada (CA)</option>
                <option value="AU">Australia (AU)</option>
              </select>
              <span style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                Paid billing is limited to US, Canada, and Australia during launch (UK &amp; EU billing unavailable).
              </span>
            </div>

            <label className="checkbox-row" htmlFor="chk-checkout-terms">
              <input
                id="chk-checkout-terms"
                type="checkbox"
                checked={termsAccepted}
                onChange={(e) => setTermsAccepted(e.target.checked)}
              />
              <span>
                I agree to the Terms &amp; Refund Policy (30-day full refund) and understand this is
                cultural/informational guidance, not medical, financial, legal, or relationship advice. I confirm I am not checking out from the UK or EU.
              </span>
            </label>

            {error && <div className="error-banner" role="alert" style={{ margin: 0 }}>{error}</div>}

            <button
              id="btn-checkout-submit"
              type="submit"
              className="btn-primary"
              disabled={!termsAccepted || submitting || !email.trim()}
            >
              <Lock size={16} />
              {submitting ? 'Preparing Stripe Checkout…' : `Continue to Stripe — $${priceUsd}`}
            </button>

            {cfg.paypalFallbackEnabled && paypalUrl && termsAccepted && (
              <a
                id="link-paypal-fallback"
                href={paypalUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-secondary"
              >
                Or pay via PayPal
              </a>
            )}
          </form>
        )}
      </div>
    </div>,
    document.body
  );
};

export const CheckoutModal: React.FC<CheckoutModalProps> = ({ open, ...rest }) => {
  if (!open) return null;
  return <CheckoutModalInner key={`${rest.productCode}-${rest.defaultEmail || ''}`} {...rest} />;
};
