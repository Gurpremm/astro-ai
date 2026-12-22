import React, { useEffect, useState } from 'react';
import { BrandConfigContext, DEFAULT_BRAND_CONFIG, type BrandConfig } from '../config/brand';
import { fetchBillingConfig } from '../lib/api';

export const BrandProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [config, setConfig] = useState<BrandConfig>(DEFAULT_BRAND_CONFIG);

  useEffect(() => {
    let active = true;
    fetchBillingConfig()
      .then((remote) => {
        if (!active) return;
        setConfig({
          brandName: remote.brand_name || DEFAULT_BRAND_CONFIG.brandName,
          domain: remote.domain || DEFAULT_BRAND_CONFIG.domain,
          supportEmail: remote.support_email || DEFAULT_BRAND_CONFIG.supportEmail,
          manglikPriceUsd: remote.manglik_price_usd,
          dailyFoundingPriceUsd: remote.daily_founding_price_usd,
          dailyRenewalPriceUsd: remote.daily_renewal_price_usd,
          allowedCountries: remote.allowed_countries,
          stripeConfigured: remote.stripe_configured,
          paypalFallbackEnabled: remote.paypal_fallback_enabled,
          paypalFoundingUrl: remote.paypal_founding_url,
          paypalManglikUrl: remote.paypal_manglik_url,
          ephemerisCredit: DEFAULT_BRAND_CONFIG.ephemerisCredit,
          configLoaded: true,
        });
      })
      .catch(() => {
        if (!active) return;
        setConfig((prev) => ({ ...prev, configLoaded: false }));
      });
    return () => {
      active = false;
    };
  }, []);

  return <BrandConfigContext.Provider value={config}>{children}</BrandConfigContext.Provider>;
};
