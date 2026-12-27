import React, { useEffect, useState } from 'react';
import { AccountModal } from './components/AccountModal';
import { AuthModal } from './components/AuthModal';
import { BrandProvider } from './components/BrandProvider';
import { Footer } from './components/Footer';
import { TopNav } from './components/TopNav';
import { fetchAuthMe, fetchCities, logoutSession } from './lib/api';
import { getSavedGuestCitySlug } from './lib/panchangCache';
import { usePathname } from './lib/router';
import { DailyFamilyPage } from './pages/DailyFamilyPage';
import { FestivalPage } from './pages/FestivalPage';
import { LegalPage } from './pages/LegalPage';
import { ManglikPage } from './pages/ManglikPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PanchangPage } from './pages/PanchangPage';
import { SuccessPage } from './pages/SuccessPage';
import type { AuthUser, FlagshipCity } from './types/astro';

const FALLBACK_CITIES: FlagshipCity[] = [
  { slug: 'bay-area', name: 'Bay Area, CA', short_name: 'Bay Area', lat: 37.3688, lon: -122.0363, timezone: 'America/Los_Angeles', country: 'US', region_label: 'California (PT)' },
  { slug: 'los-angeles', name: 'Los Angeles, CA', short_name: 'Los Angeles', lat: 34.0522, lon: -118.2437, timezone: 'America/Los_Angeles', country: 'US', region_label: 'Southern California (PT)' },
  { slug: 'new-york', name: 'New York, NY', short_name: 'New York', lat: 40.7128, lon: -74.006, timezone: 'America/New_York', country: 'US', region_label: 'New York Metro (ET)' },
  { slug: 'new-jersey', name: 'Edison / Central NJ', short_name: 'New Jersey', lat: 40.5187, lon: -74.4121, timezone: 'America/New_York', country: 'US', region_label: 'Central New Jersey (ET)' },
  { slug: 'dallas', name: 'Dallas–Fort Worth, TX', short_name: 'Dallas', lat: 33.1507, lon: -96.8236, timezone: 'America/Chicago', country: 'US', region_label: 'North Texas (CT)' },
  { slug: 'toronto', name: 'Toronto, ON', short_name: 'Toronto', lat: 43.6532, lon: -79.3832, timezone: 'America/Toronto', country: 'CA', region_label: 'Greater Toronto Area (ET)' },
  { slug: 'sydney', name: 'Sydney, NSW', short_name: 'Sydney', lat: -33.8688, lon: 151.2093, timezone: 'Australia/Sydney', country: 'AU', region_label: 'New South Wales (AET)' },
];

const AppShell: React.FC = () => {
  const pathname = usePathname();
  const [cities, setCities] = useState<FlagshipCity[]>(FALLBACK_CITIES);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authResolved, setAuthResolved] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);

  useEffect(() => {
    fetchCities()
      .then((res) => {
        if (res.cities?.length) setCities(res.cities);
      })
      .catch(() => undefined);

    fetchAuthMe()
      .then((res) => setUser(res.user))
      .catch(() => undefined)
      .finally(() => setAuthResolved(true));
  }, []);

  const handleLogout = () => {
    void logoutSession().then(() => setUser(null));
  };

  const renderPage = () => {
    const clean = pathname.replace(/\/+/g, '/').replace(/\/+$/, '') || '/';
    const normalizedLower = clean.toLowerCase().replace(/_/g, '-');

    if (clean === '/daily') {
      return (
        <DailyFamilyPage
          cities={cities}
          user={user}
          authResolved={authResolved}
          onOpenAuth={() => setAuthOpen(true)}
        />
      );
    }
    if (clean === '/manglik') {
      return <ManglikPage user={user} />;
    }
    if (clean === '/checkout/success') {
      return <SuccessPage />;
    }
    if (clean === '/privacy') {
      return <LegalPage section="privacy" />;
    }
    if (clean === '/terms') {
      return <LegalPage section="terms" />;
    }
    if (clean === '/refunds') {
      return <LegalPage section="refunds" />;
    }
    if (clean === '/methodology') {
      return <LegalPage section="methodology" />;
    }

    const festMatch = normalizedLower.match(/^\/([a-z0-9-]+)\/(\d{4})\/([a-z0-9-]+)$/);
    if (festMatch) {
      const yearNum = Number(festMatch[2]);
      if (yearNum < 2025 || yearNum > 2030) {
        return <NotFoundPage />;
      }
      return (
        <FestivalPage
          cities={cities}
          festivalSlug={festMatch[1]}
          year={yearNum}
          citySlug={festMatch[3]}
          userEmail={user?.email}
        />
      );
    }

    const panchangMatch = normalizedLower.match(/^\/panchang\/([a-z0-9-]+)$/);
    if (panchangMatch) {
      return (
        <PanchangPage
          cities={cities}
          initialCitySlug={panchangMatch[1]}
          userEmail={user?.email}
          isFoundingMember={Boolean(user?.founding_member_active)}
        />
      );
    }

    if (clean === '/') {
      const defaultCity =
        user?.home_city_slug ||
        getSavedGuestCitySlug(cities.map((c) => c.slug)) ||
        'bay-area';
      return (
        <PanchangPage
          cities={cities}
          initialCitySlug={defaultCity}
          userEmail={user?.email}
          isFoundingMember={Boolean(user?.founding_member_active)}
        />
      );
    }

    return <NotFoundPage />;
  };

  return (
    <div className="site-shell">
      <TopNav
        pathname={pathname}
        user={user}
        onOpenAuth={() => setAuthOpen(true)}
        onOpenAccount={() => setAccountOpen(true)}
        onLogout={handleLogout}
      />
      <main className="main-content">{renderPage()}</main>
      <Footer />
      <AuthModal
        open={authOpen}
        nextPath={pathname || '/daily'}
        onAuthenticated={(u) => setUser(u)}
        onClose={() => setAuthOpen(false)}
      />
      <AccountModal
        open={accountOpen}
        user={user}
        cities={cities}
        onUserUpdated={(u) => setUser(u)}
        onLogout={handleLogout}
        onClose={() => setAccountOpen(false)}
      />
    </div>
  );
};

export function App() {
  return (
    <BrandProvider>
      <AppShell />
    </BrandProvider>
  );
}

export default App;
