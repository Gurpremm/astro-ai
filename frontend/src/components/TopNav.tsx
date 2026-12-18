import React, { useState } from 'react';
import { LogOut, Menu, UserCheck, X } from 'lucide-react';
import { useBrandConfig } from '../config/brand';
import { navigateTo } from '../lib/router';
import type { AuthUser } from '../types/astro';

interface TopNavProps {
  pathname: string;
  user: AuthUser | null;
  onOpenAuth: () => void;
  onLogout: () => void;
}

export const TopNav: React.FC<TopNavProps> = ({ pathname, user, onOpenAuth, onLogout }) => {
  const { brandName } = useBrandConfig();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isPanchang =
    pathname === '/' || pathname.startsWith('/panchang') || /^\/[^/]+\/\d{4}\/[^/]+/.test(pathname);
  const isDaily = pathname.startsWith('/daily');
  const isManglik = pathname.startsWith('/manglik');

  const handleLink = (e: React.MouseEvent<HTMLAnchorElement>, path: string) => {
    e.preventDefault();
    setMobileOpen(false);
    navigateTo(path);
  };

  const monogram = (brandName || 'V').slice(0, 1).toUpperCase();

  return (
    <header className="top-nav">
      <div className="top-nav-inner">
        <a
          id="nav-brand-home"
          href="/panchang/bay-area"
          className="brand-link"
          onClick={(e) => handleLink(e, '/panchang/bay-area')}
        >
          <span className="brand-emblem" aria-hidden="true">
            {monogram}
          </span>
          <span className="brand-name">{brandName}</span>
        </a>

        <nav className="nav-links" aria-label="Main navigation">
          <a
            id="nav-panchang"
            href="/panchang/bay-area"
            className={`nav-tab ${isPanchang ? 'nav-tab--active' : ''}`}
            onClick={(e) => handleLink(e, '/panchang/bay-area')}
          >
            Today&apos;s Panchang
          </a>
          <a
            id="nav-daily"
            href="/daily"
            className={`nav-tab ${isDaily ? 'nav-tab--active' : ''}`}
            onClick={(e) => handleLink(e, '/daily')}
          >
            Family Timing
          </a>
          <a
            id="nav-manglik"
            href="/manglik"
            className={`nav-tab ${isManglik ? 'nav-tab--active' : ''}`}
            onClick={(e) => handleLink(e, '/manglik')}
          >
            Manglik Check
          </a>
        </nav>

        <div className="nav-actions">
          {user ? (
            <div className="desktop-only nav-user-chip">
              <span
                className="nav-tab nav-tab--active"
                title={user.email}
                style={{ fontSize: 13 }}
              >
                <UserCheck size={15} style={{ marginRight: 5 }} />
                {user.founding_member_active ? 'Founding Member' : user.email.split('@')[0]}
              </span>
              <button
                id="btn-logout"
                type="button"
                className="btn-ghost"
                style={{ minHeight: 38, padding: '6px 10px' }}
                onClick={onLogout}
                title="Sign out"
              >
                <LogOut size={15} />
              </button>
            </div>
          ) : (
            <button
              id="btn-open-auth"
              type="button"
              className="btn-secondary desktop-only"
              style={{ minHeight: 40, padding: '8px 14px', fontSize: 13.5 }}
              onClick={onOpenAuth}
            >
              Sign in
            </button>
          )}

          <button
            id="btn-mobile-nav"
            type="button"
            className="mobile-menu-btn"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>

      <div className={`mobile-drawer ${mobileOpen ? 'mobile-drawer--open' : ''}`}>
        <a
          id="nav-mobile-panchang"
          href="/panchang/bay-area"
          className={`nav-tab ${isPanchang ? 'nav-tab--active' : ''}`}
          onClick={(e) => handleLink(e, '/panchang/bay-area')}
        >
          Today&apos;s Panchang
        </a>
        <a
          id="nav-mobile-daily"
          href="/daily"
          className={`nav-tab ${isDaily ? 'nav-tab--active' : ''}`}
          onClick={(e) => handleLink(e, '/daily')}
        >
          Family Timing
        </a>
        <a
          id="nav-mobile-manglik"
          href="/manglik"
          className={`nav-tab ${isManglik ? 'nav-tab--active' : ''}`}
          onClick={(e) => handleLink(e, '/manglik')}
        >
          Manglik Check
        </a>
        {user ? (
          <button
            id="btn-mobile-logout"
            type="button"
            className="btn-secondary"
            onClick={() => {
              setMobileOpen(false);
              onLogout();
            }}
          >
            Sign out ({user.email})
          </button>
        ) : (
          <button
            id="btn-mobile-auth"
            type="button"
            className="btn-secondary"
            onClick={() => {
              setMobileOpen(false);
              onOpenAuth();
            }}
          >
            Sign in via Magic Link
          </button>
        )}
      </div>
    </header>
  );
};
