import React, { useState } from 'react';
import { ArrowRight, Users } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { navigateTo } from '../lib/router';
import { CheckoutModal } from './CheckoutModal';

interface FamilyPackSpotlightProps {
  citySlug?: string;
  cityShortName: string;
  userEmail?: string;
  isFoundingMember?: boolean;
}

export const FamilyPackSpotlight: React.FC<FamilyPackSpotlightProps> = ({
  citySlug = '',
  cityShortName,
  userEmail = '',
  isFoundingMember = false,
}) => {
  const cfg = useBrandConfig();
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const foundingPrice = cfg.dailyFoundingPriceUsd;
  const renewalPrice = cfg.dailyRenewalPriceUsd;
  const waitlistMode = cfg.configLoaded && !cfg.stripeConfigured;

  return (
    <>
      <section className="family-spotlight" aria-label="Family Pack daily timing">
        <div className="family-spotlight-body">
          <div className="eyebrow-row" style={{ marginBottom: 6, flexWrap: 'nowrap', gap: 6 }}>
            <Users size={13} style={{ color: 'var(--accent-vermilion)', flexShrink: 0 }} />
            <span>
              {isFoundingMember
                ? 'Family Pack · Up to 5 Charts'
                : `Family Pack · 1 Free Self Check · 5 Charts ($${foundingPrice}/yr)`}
            </span>
          </div>
          <h2 className="family-spotlight-title">
            Check Today&apos;s Green / Amber / Red Timing for Your Whole Family
          </h2>
          <p className="family-spotlight-copy">
            Enter your own birth details free to verify your Moon sign, Nakshatra &amp; today&apos;s
            timing in {cityShortName} (no login). Unlock up to 5 family charts, Household Overlap,
            future dates &amp; 6 AM briefs with the Founding Pass.
          </p>
          <div className="family-spotlight-chips" aria-label="Included in Family Pack">
            <span className="spotlight-chip spotlight-chip--green">Green · Best Hours</span>
            <span className="spotlight-chip spotlight-chip--amber">Amber · Steady</span>
            <span className="spotlight-chip spotlight-chip--red">Red · Caution</span>
            <span className="spotlight-chip spotlight-chip--neutral">6 AM Brief &amp; Birthdays</span>
          </div>
        </div>

        <div className="family-spotlight-actions">
          {isFoundingMember ? (
            <>
              <span
                className="spotlight-chip spotlight-chip--green"
                style={{ justifyContent: 'center', padding: '8px 12px', fontSize: 12.5 }}
              >
                Founding Member Active
              </span>
              <a
                id="cta-open-daily"
                href="/daily"
                className="btn-primary"
                onClick={(e) => {
                  e.preventDefault();
                  navigateTo('/daily');
                }}
              >
                Open Family Timing
                <ArrowRight size={15} />
              </a>
            </>
          ) : (
            <>
              <a
                id="cta-open-daily"
                href="/daily?add=1"
                className="btn-primary"
                onClick={(e) => {
                  e.preventDefault();
                  trackEvent('cta_click', window.location.pathname, citySlug, { target: 'spotlight_check_dob_free' });
                  navigateTo('/daily?add=1');
                }}
              >
                Check Your DOB (1 Free)
              </a>
              <button
                id="cta-founding-pass"
                type="button"
                className="btn-secondary"
                onClick={() => {
                  trackEvent('paywall_open', window.location.pathname, citySlug, {
                    product_code: 'founding_annual',
                    trigger: 'homepage_spotlight',
                  });
                  setCheckoutOpen(true);
                }}
              >
                {waitlistMode
                  ? `Reserve Family Pack (5 Charts) — $${foundingPrice}/yr`
                  : `Get Family Pack (5 Charts) — $${foundingPrice}/yr`}
              </button>
              <a
                id="cta-demo-family"
                href="/daily?demo=1"
                className="family-spotlight-textlink"
                onClick={(e) => {
                  e.preventDefault();
                  trackEvent('cta_click', window.location.pathname, citySlug, { target: 'spotlight_sample_demo' });
                  navigateTo('/daily?demo=1');
                }}
              >
                Try 4-Person Sample Demo
                <ArrowRight size={14} />
              </a>
              <div className="family-spotlight-note">
                Year 1 ${foundingPrice}/yr (renews ${renewalPrice}/yr)
                {waitlistMode
                  ? ' · Early access (no card today) · 30-day refund once billing opens'
                  : ' · 30-day refund'}
              </div>
            </>
          )}
        </div>
      </section>

      {!isFoundingMember && (
        <CheckoutModal
          open={checkoutOpen}
          productCode="founding_annual"
          defaultEmail={userEmail}
          onClose={() => setCheckoutOpen(false)}
        />
      )}
    </>
  );
};
