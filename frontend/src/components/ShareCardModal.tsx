import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, Copy, Download, MessageCircle, X } from 'lucide-react';
import { trackEvent } from '../lib/analytics';

interface ShareCardModalProps {
  open: boolean;
  citySlug: string;
  cityLabel: string;
  dateStr: string;
  dateDisplay: string;
  tithiName: string;
  rahuKaal: string;
  modalTitle?: string;
  customCardUrl?: string;
  customSharePageUrl?: string;
  customShareText?: string;
  customDownloadFilename?: string;
  onClose: () => void;
}

export const ShareCardModal: React.FC<ShareCardModalProps> = ({
  open,
  citySlug,
  cityLabel,
  dateStr,
  dateDisplay,
  tithiName,
  rahuKaal,
  modalTitle,
  customCardUrl,
  customSharePageUrl,
  customShareText,
  customDownloadFilename,
  onClose,
}) => {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const cardUrl =
    customCardUrl ||
    `/api/panchang/${encodeURIComponent(citySlug)}/card.png?date=${encodeURIComponent(dateStr)}`;
  const sharePageUrl = customSharePageUrl || `${window.location.origin}/panchang/${citySlug}`;
  const shortDate = dateDisplay.replace(/,\s*\d{4}$/, '');
  const shareText =
    customShareText ||
    `${cityLabel} Panchang (${shortDate}) — ${tithiName} · Rahu Kaal: ${rahuKaal} ${sharePageUrl}`;
  const whatsappHref = `https://wa.me/?text=${encodeURIComponent(shareText)}`;
  const downloadName = customDownloadFilename || `${citySlug}-${dateStr}-panchang.png`;

  const handleCopy = () => {
    void navigator.clipboard?.writeText(shareText);
    setCopied(true);
    trackEvent('card_share', sharePageUrl.replace(window.location.origin, '') || `/panchang/${citySlug}`, citySlug, {
      method: 'copy_link',
    });
    window.setTimeout(() => setCopied(false), 2000);
  };

  return createPortal(
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="share-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-dialog" style={{ maxWidth: 480 }}>
        <div className="modal-head">
          <h2 id="share-modal-title" className="section-title" style={{ margin: 0 }}>
            {modalTitle || 'WhatsApp Panchang Card'}
          </h2>
          <button
            id="btn-close-share"
            type="button"
            className="btn-ghost"
            style={{ minHeight: 38, padding: '6px 10px' }}
            onClick={onClose}
            aria-label="Close share card preview"
          >
            <X size={18} />
          </button>
        </div>

        <div
          style={{
            borderRadius: 12,
            overflow: 'hidden',
            border: '1px solid var(--border-hairline)',
            marginBottom: 14,
            background: '#FAF6EF',
          }}
        >
          <img
            id="img-whatsapp-card"
            src={cardUrl}
            alt={`${modalTitle || `${cityLabel} Panchang card`} for ${dateDisplay}`}
            style={{ width: '100%', height: 'auto', display: 'block' }}
          />
        </div>

        <div className="btn-row">
          <a
            id="btn-share-whatsapp-direct"
            href={whatsappHref}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-whatsapp"
            onClick={() =>
              trackEvent('whatsapp_share_click', window.location.pathname, citySlug, { date: dateStr })
            }
          >
            <MessageCircle size={16} />
            Open WhatsApp
          </a>
          <a
            id="btn-download-card"
            href={cardUrl}
            download={downloadName}
            className="btn-secondary"
            onClick={() =>
              trackEvent('card_share', window.location.pathname, citySlug, { method: 'png_download' })
            }
          >
            <Download size={16} />
            Save PNG
          </a>
          <button id="btn-copy-card-link" type="button" className="btn-ghost" onClick={handleCopy}>
            {copied ? <Check size={16} /> : <Copy size={16} />}
            {copied ? 'Copied' : 'Copy text'}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};
