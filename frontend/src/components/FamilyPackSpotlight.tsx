import React, { useState } from 'react';
import { ArrowRight, Users } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { navigateTo } from '../lib/router';
import { CheckoutModal } from './CheckoutModal';

interface FamilyPackSpotlightProps {
  cityShortName: string;
  userEmail?: string;
  isFoundingMember?: boolean;
}

export const FamilyPackSpotlight: React.FC<FamilyPackSpotlightProps> = ({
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
              Family Pack · Up to 5 Charts
              {!isFoundingMember && ` · Founding $${foundingPrice}/yr`}
            </span>
          </div>
          <h2 className="family-spotlight-title">
            Check Today&apos;s Green / Amber / Red Timing for Your Whole Family
          </h2>
          <p className="family-spotlight-copy">
            Personal Tarabala, Chandrabala, and shared Golden Hours for up to 5 family members in{' '}
            {cityShortName} — free to try, no account required. Or lock in the Founding Pass for
            a 6 AM daily family brief &amp; Lunar Birthday alerts (30-day refund).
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
              <button
                id="cta-founding-pass"
                type="button"
                className="btn-primary"
                onClick={() => setCheckoutOpen(true)}
              >
                Get Family Pack — ${foundingPrice}/yr
              </button>
              <a
                id="cta-demo-family"
                href="/daily?demo=1"
                className="btn-secondary"
                onClick={(e) => {
                  e.preventDefault();
                  navigateTo('/daily?demo=1');
                }}
              >
                Try Free 4-Person Demo
              </a>
              <a
                id="cta-open-daily"
                href="/daily"
                className="family-spotlight-textlink"
                onClick={(e) => {
                  e.preventDefault();
                  navigateTo('/daily');
                }}
              >
                Open Family Timing grid
                <ArrowRight size={14} />
              </a>
              <div className="family-spotlight-note">
                Year 1 ${foundingPrice}/yr (renews ${renewalPrice}/yr) · 30-day refund
                {waitlistMode ? ' · Early access (no card today)' : ''}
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
