import React from 'react';
import { useBrandConfig } from '../config/brand';
import { navigateTo } from '../lib/router';

export const Footer: React.FC = () => {
  const { brandName, ephemerisCredit, supportEmail } = useBrandConfig();

  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    navigateTo(path);
  };

  return (
    <footer className="site-footer">
      <div className="footer-inner">
        <div className="footer-links">
          <a href="/panchang/bay-area" onClick={(e) => go(e, '/panchang/bay-area')}>
            Bay Area Panchang
          </a>
          <a href="/daily" onClick={(e) => go(e, '/daily')}>
            Family Timing
          </a>
          <a href="/manglik" onClick={(e) => go(e, '/manglik')}>
            Manglik Check
          </a>
          <a href="/saphala-ekadashi/2027/bay-area" onClick={(e) => go(e, '/saphala-ekadashi/2027/bay-area')}>
            Saphala Ekadashi 2027
          </a>
          <a href="/makar-sankranti/2027/bay-area" onClick={(e) => go(e, '/makar-sankranti/2027/bay-area')}>
            Makar Sankranti 2027
          </a>
          <a href="/vasant-panchami/2027/bay-area" onClick={(e) => go(e, '/vasant-panchami/2027/bay-area')}>
            Vasant Panchami 2027
          </a>
          <a href="/methodology" onClick={(e) => go(e, '/methodology')}>
            Methodology
          </a>
          <a href="/privacy" onClick={(e) => go(e, '/privacy')}>
            Privacy
          </a>
          <a href="/terms" onClick={(e) => go(e, '/terms')}>
            Terms
          </a>
          <a href="/refunds" onClick={(e) => go(e, '/refunds')}>
            30-Day Refunds
          </a>
        </div>

        <p style={{ margin: 0, fontSize: 13 }}>
          <strong>{brandName}</strong> · Zero display ads · Cultural &amp; informational guidance only · Support:{' '}
          <a href={`mailto:${supportEmail}`}>{supportEmail}</a>
        </p>
        <p style={{ margin: 0, fontSize: 12.5, color: 'var(--ink-muted)' }}>{ephemerisCredit}</p>
      </div>
    </footer>
  );
};
