import React, { useEffect } from 'react';
import { Calendar, Compass, Home, ShieldCheck, Users } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { navigateTo } from '../lib/router';

export const NotFoundPage: React.FC = () => {
  const cfg = useBrandConfig();

  useEffect(() => {
    document.title = `Page Not Found | ${cfg.brandName}`;
  }, [cfg.brandName]);

  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    navigateTo(path);
  };

  return (
    <div className="page-container">
      <section className="editorial-card" aria-labelledby="not-found-heading" style={{ maxWidth: 680, margin: '28px auto' }}>
        <div className="eyebrow-row">404 · Page Not Found</div>
        <h1 id="not-found-heading" className="hero-h1" style={{ marginTop: 6 }}>
          Page not found
        </h1>
        <p className="hero-subtitle" style={{ marginBottom: 20 }}>
          We couldn&apos;t find that route, festival, or city page on {cfg.brandName}. Pick one of the live pages below:
        </p>

        <div className="btn-row" style={{ gap: 10, flexWrap: 'wrap' }}>
          <a href="/panchang/bay-area" className="btn-primary" onClick={(e) => go(e, '/panchang/bay-area')}>
            <Home size={15} />
            Bay Area Panchang
          </a>
          <a
            href="/saphala-ekadashi/2027/bay-area"
            className="btn-secondary"
            onClick={(e) => go(e, '/saphala-ekadashi/2027/bay-area')}
          >
            <Calendar size={15} />
            Saphala Ekadashi 2027
          </a>
          <a
            href="/makar-sankranti/2027/bay-area"
            className="btn-secondary"
            onClick={(e) => go(e, '/makar-sankranti/2027/bay-area')}
          >
            <Compass size={15} />
            Makar Sankranti 2027
          </a>
          <a href="/daily" className="btn-secondary" onClick={(e) => go(e, '/daily')}>
            <Users size={15} />
            Family Timing
          </a>
          <a href="/manglik" className="btn-secondary" onClick={(e) => go(e, '/manglik')}>
            <ShieldCheck size={15} />
            Manglik Check
          </a>
        </div>
      </section>
    </div>
  );
};
