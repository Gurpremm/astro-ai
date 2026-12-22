import { createContext, useContext } from 'react';

export interface BrandConfig {
  brandName: string;
  domain: string;
  supportEmail: string;
  manglikPriceUsd: number;
  dailyFoundingPriceUsd: number;
  dailyRenewalPriceUsd: number;
  allowedCountries: string[];
  stripeConfigured: boolean;
  paypalFallbackEnabled: boolean;
  paypalFoundingUrl: string;
  paypalManglikUrl: string;
  ephemerisCredit: string;
  configLoaded: boolean;
}

export const DEFAULT_BRAND_CONFIG: BrandConfig = {
  brandName: import.meta.env.VITE_BRAND_NAME || 'VedicTimeDemo',
  domain: import.meta.env.VITE_DOMAIN || 'demo.example.com',
  supportEmail: import.meta.env.VITE_SUPPORT_EMAIL || 'support@demo.example.com',
  manglikPriceUsd: Number(import.meta.env.VITE_MANGLIK_PRICE_USD || 19),
  dailyFoundingPriceUsd: Number(import.meta.env.VITE_DAILY_FOUNDING_PRICE_USD || 19),
  dailyRenewalPriceUsd: Number(import.meta.env.VITE_DAILY_RENEWAL_PRICE_USD || 29),
  allowedCountries: ['US', 'CA', 'AU'],
  stripeConfigured: false,
  paypalFallbackEnabled: false,
  paypalFoundingUrl: '',
  paypalManglikUrl: '',
  ephemerisCredit:
    'Astronomical calculations use public-domain JPL DE440s ephemeris data; not affiliated with NASA.',
  configLoaded: false,
};

export const BrandConfigContext = createContext<BrandConfig>(DEFAULT_BRAND_CONFIG);

export function useBrandConfig(): BrandConfig {
  return useContext(BrandConfigContext);
}
