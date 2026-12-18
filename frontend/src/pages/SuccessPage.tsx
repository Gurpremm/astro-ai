import React, { useEffect, useState } from 'react';
import { CheckCircle2, Download } from 'lucide-react';
import { ApiError, fetchBillingStatus } from '../lib/api';
import { navigateTo } from '../lib/router';
import type { BillingStatusResponse } from '../types/astro';

function readCheckoutParams(): { pid: string; sid?: string; dl?: string } {
  const sp = new URLSearchParams(window.location.search);
  return {
    pid: sp.get('purchase_id') || '',
    sid: sp.get('session_id') || undefined,
    dl: sp.get('dl') || undefined,
  };
}

export const SuccessPage: React.FC = () => {
  const [params] = useState(readCheckoutParams);
  const [status, setStatus] = useState<BillingStatusResponse | null>(null);
  const [error, setError] = useState(() =>
    params.pid ? '' : 'Missing purchase reference in confirmation URL.'
  );
  const [loading, setLoading] = useState(() => Boolean(params.pid));

  useEffect(() => {
    if (!params.pid) return;
    let active = true;
    fetchBillingStatus(params.pid, params.sid, params.dl)
      .then((res) => {
        if (active) setStatus(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof ApiError ? err.message : 'Unable to verify order status.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [params]);

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="eyebrow-row">Order Confirmation</div>
        <h1 className="hero-h1">Thank you — Order Status</h1>
      </div>

      <section className="editorial-card">
        {loading && <p>Confirming Stripe payment verification…</p>}
        {error && <div className="error-banner">{error}</div>}
        {status && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <CheckCircle2 size={22} color="var(--positive-ink)" />
              <strong>
                Status: {status.status.toUpperCase()} ({status.product_code})
              </strong>
            </div>

            {status.pdf_download_url && (
              <div>
                <a
                  id="btn-download-paid-pdf"
                  href={status.pdf_download_url}
                  className="btn-primary"
                >
                  <Download size={16} />
                  Download Your Second Opinion PDF
                </a>
              </div>
            )}

            {status.product_code === 'founding_annual' && status.status === 'paid' && (
              <div>
                <p style={{ marginTop: 0 }}>
                  Your Founding Member Family Daily Pass is now active! You can save up to 5 family profiles and manage your 6 AM email brief inside Family Timing.
                </p>
                <a
                  href="/daily"
                  className="btn-primary"
                  onClick={(e) => {
                    e.preventDefault();
                    navigateTo('/daily');
                  }}
                >
                  Open Family Daily Timing
                </a>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
