import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, Copy, Download, MessageCircle, Share2, X } from 'lucide-react';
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
  const [sharingFile, setSharingFile] = useState(false);
  const [shareHintState, setShareHintState] = useState<{ key: string; text: string }>({ key: '', text: '' });
  const [prefetched, setPrefetched] = useState<{ key: string; file: File | null }>({ key: '', file: null });

  const cardUrl =
    customCardUrl ||
    `/api/panchang/${encodeURIComponent(citySlug)}/card.png?date=${encodeURIComponent(dateStr)}`;
  const downloadName = customDownloadFilename || `${citySlug}-${dateStr}-panchang.png`;
  const cardKey = `${cardUrl}|${downloadName}`;
  const shareHint = shareHintState.key === cardKey ? shareHintState.text : '';
  const prefetchedFile = prefetched.key === cardKey ? prefetched.file : null;

  const canAttemptNativeFileShare =
    typeof navigator !== 'undefined' &&
    typeof navigator.share === 'function' &&
    typeof navigator.canShare === 'function';

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  // Prefetch PNG File while modal is open so iOS/WebKit navigator.share() stays inside the tap gesture.
  useEffect(() => {
    if (!open || !canAttemptNativeFileShare) return;
    const controller = new AbortController();
    fetch(cardUrl, { signal: controller.signal })
      .then((resp) => (resp.ok ? resp.blob() : null))
      .then((blob) => {
        if (!blob || controller.signal.aborted) return;
        setPrefetched({
          key: cardKey,
          file: new File([blob], downloadName, { type: 'image/png' }),
        });
      })
      .catch(() => {
        // Silent — fallback runs on click or user uses Save PNG.
      });
    return () => controller.abort();
  }, [open, canAttemptNativeFileShare, cardUrl, cardKey, downloadName]);

  if (!open) return null;

  const sharePageUrl = customSharePageUrl || `${window.location.origin}/panchang/${citySlug}`;
  const shortDate = dateDisplay.replace(/,\s*\d{4}$/, '');
  const shareText =
    customShareText ||
    `${cityLabel} Panchang (${shortDate}) — ${tithiName} · Rahu Kaal: ${rahuKaal} ${sharePageUrl}`;
  const whatsappHref = `https://wa.me/?text=${encodeURIComponent(shareText)}`;

  const invokeShareWithFile = (file: File) => {
    if (!navigator.canShare({ files: [file] })) {
      setShareHintState({
        key: cardKey,
        text: 'Direct image share is unavailable in this browser — tap Save PNG to attach it.',
      });
      return;
    }
    trackEvent('card_share', sharePageUrl.replace(window.location.origin, '') || `/panchang/${citySlug}`, citySlug, {
      method: 'native_file_share',
    });
    navigator
      .share({
        files: [file],
        title: modalTitle || `${cityLabel} Panchang`,
        text: shareText,
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setShareHintState({
          key: cardKey,
          text: 'Could not open share sheet — tap Save PNG to attach the image manually.',
        });
      });
  };

  const handleNativeShareImage = async () => {
    setShareHintState({ key: cardKey, text: '' });
    if (prefetchedFile) {
      invokeShareWithFile(prefetchedFile);
      return;
    }
    setSharingFile(true);
    try {
      const resp = await fetch(cardUrl);
      if (!resp.ok) {
        setShareHintState({ key: cardKey, text: 'Could not prepare image — please use Save PNG instead.' });
        return;
      }
      const blob = await resp.blob();
      const file = new File([blob], downloadName, { type: 'image/png' });
      setPrefetched({ key: cardKey, file });
      invokeShareWithFile(file);
    } catch {
      setShareHintState({
        key: cardKey,
        text: 'Could not open share sheet — tap Save PNG to attach the image manually.',
      });
    } finally {
      setSharingFile(false);
    }
  };

  const handleCopy = () => {
    void navigator.clipboard?.writeText(shareText);
    setCopied(true);
    trackEvent('card_share', sharePageUrl.replace(window.location.origin, '') || `/panchang/${citySlug}`, citySlug, {
      method: 'copy_link',
    });
    window.setTimeout(() => setCopied(false), 2000);
  };

  const defaultHint = canAttemptNativeFileShare
    ? 'Tap Share Image to attach the card directly, or WhatsApp Link uses the link preview.'
    : 'WhatsApp shows this card via the link preview — or Save PNG to attach the image directly.';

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

        <div className="share-modal-actions">
          {canAttemptNativeFileShare && (
            <button
              id="btn-share-image-native"
              type="button"
              className="btn-whatsapp"
              disabled={sharingFile}
              onClick={() => void handleNativeShareImage()}
            >
              <Share2 size={16} />
              {sharingFile ? 'Preparing…' : 'Share Image'}
            </button>
          )}
          <a
            id="btn-share-whatsapp-direct"
            href={whatsappHref}
            target="_blank"
            rel="noopener noreferrer"
            className={canAttemptNativeFileShare ? 'btn-secondary' : 'btn-whatsapp'}
            onClick={() =>
              trackEvent('whatsapp_share_click', window.location.pathname, citySlug, { date: dateStr })
            }
          >
            <MessageCircle size={16} />
            WhatsApp Link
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

        <p className="share-modal-hint">{shareHint || defaultHint}</p>
      </div>
    </div>,
    document.body
  );
};
