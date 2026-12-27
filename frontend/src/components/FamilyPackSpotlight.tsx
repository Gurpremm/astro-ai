import React from 'react';
import { ArrowRight, Users } from 'lucide-react';
import { navigateTo } from '../lib/router';

interface FamilyPackSpotlightProps {
  cityShortName: string;
}

export const FamilyPackSpotlight: React.FC<FamilyPackSpotlightProps> = ({ cityShortName }) => {
  return (
    <section className="family-spotlight" aria-label="Family Pack daily timing">
      <div className="family-spotlight-body">
        <div className="eyebrow-row" style={{ marginBottom: 6 }}>
          <Users size={13} style={{ color: 'var(--accent-vermilion)' }} />
          <span>Family Pack · Up to 5 Charts</span>
        </div>
        <h2 className="family-spotlight-title">
          Check Today&apos;s Green / Amber / Red Timing for Your Whole Family
        </h2>
        <p className="family-spotlight-copy">
          Personal Tarabala, Chandrabala, and shared Golden Hours for up to 5 family members in{' '}
          {cityShortName} — free to try, no account required.
        </p>
        <div className="family-spotlight-chips" aria-label="Included in Family Pack">
          <span className="spotlight-chip spotlight-chip--green">Green · Best Hours</span>
          <span className="spotlight-chip spotlight-chip--amber">Amber · Steady</span>
          <span className="spotlight-chip spotlight-chip--red">Red · Caution</span>
          <span className="spotlight-chip spotlight-chip--neutral">Household Overlap</span>
        </div>
      </div>

      <div className="family-spotlight-actions">
        <a
          id="cta-open-daily"
          href="/daily"
          className="btn-primary"
          onClick={(e) => {
            e.preventDefault();
            navigateTo('/daily');
          }}
        >
          Open Family Pack
          <ArrowRight size={15} />
        </a>
        <a
          id="cta-demo-family"
          href="/daily?demo=1"
          className="btn-secondary"
          onClick={(e) => {
            e.preventDefault();
            navigateTo('/daily?demo=1');
          }}
        >
          Try 4-Person Demo
        </a>
      </div>
    </section>
  );
};
