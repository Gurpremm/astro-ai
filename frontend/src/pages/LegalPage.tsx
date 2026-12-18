import React from 'react';
import { useBrandConfig } from '../config/brand';

interface LegalPageProps {
  section: 'privacy' | 'terms' | 'refunds' | 'methodology';
}

export const LegalPage: React.FC<LegalPageProps> = ({ section }) => {
  const cfg = useBrandConfig();

  if (section === 'refunds') {
    return (
      <div className="page-container">
        <div className="page-header">
          <div className="eyebrow-row">{cfg.brandName} · Policy</div>
          <h1 className="hero-h1">30-Day No-Questions Refund Policy</h1>
        </div>
        <article className="editorial-card">
          <p>
            Every Founding Member Daily Pass (${cfg.dailyFoundingPriceUsd}/yr) and Manglik Second Opinion PDF
            (${cfg.manglikPriceUsd}) is covered by a full 30-day no-questions refund guarantee.
          </p>
          <p>
            Email <a href={`mailto:${cfg.supportEmail}`}>{cfg.supportEmail}</a> within 30 days of purchase with
            your order email and we will issue a 100% refund back to your original payment method.
          </p>
        </article>
      </div>
    );
  }

  if (section === 'privacy') {
    return (
      <div className="page-container">
        <div className="page-header">
          <div className="eyebrow-row">{cfg.brandName} · Privacy</div>
          <h1 className="hero-h1">Privacy Policy</h1>
        </div>
        <article className="editorial-card">
          <p>
            {cfg.brandName} runs with zero display ads, zero third-party ad pixels, and zero email open-tracking
            pixels.
          </p>
          <p>
            Public Panchang and free Manglik previews do not require creating an account. If you sign in via
            magic link or save up to 5 family profiles, your encrypted session cookie stays scoped to your household
            account and you can delete profiles or unsubscribe in one click at any time.
          </p>
        </article>
      </div>
    );
  }

  if (section === 'terms') {
    return (
      <div className="page-container">
        <div className="page-header">
          <div className="eyebrow-row">{cfg.brandName} · Terms</div>
          <h1 className="hero-h1">Terms of Service &amp; Disclaimers</h1>
        </div>
        <article className="editorial-card">
          <p>
            All Panchang schedules, Tarabala/Chandrabala scores, and Manglik cancellation checks provided by{' '}
            {cfg.brandName} are traditional Vedic cultural and informational guidance — not medical, financial,
            legal, or relationship counseling.
          </p>
          <p>
            Paid checkout is restricted during our initial launch to billing locations in the United States,
            Canada, and Australia (UK and EU checkout is disabled).
          </p>
        </article>
      </div>
    );
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="eyebrow-row">{cfg.brandName} · Astronomy &amp; Siddhanta</div>
        <h1 className="hero-h1">Calculation Methodology</h1>
      </div>
      <article className="editorial-card">
        <h2 className="section-title">True Sidereal Astronomy + Local Horizon</h2>
        <p>{cfg.ephemerisCredit}</p>
        <p>
          All sunrise, sunset, Tithi, Nakshatra, Nitya Yoga, Karana, and planetary Hora transition times are
          solved via numerical bisection using Chitra-paksha (Lahiri) Ayanamsha and exact IANA timezone rules
          for each diaspora metro (including daylight saving transitions).
        </p>
        <h2 className="section-title">Classical Cancellation Standards</h2>
        <p>
          Our Manglik engine checks Mars relative to Lagna, Moon, and Venus alongside 9 traditional BPHS,
          Phaladeepika, and Muhurta Chintamani cancellation exemptions — never recommending gemstones,
          remedies, or fear-driven rituals.
        </p>
      </article>
    </div>
  );
};
