import React from "react";

export function SparxLogo({ darkText = false }) {
  return (
    <div className="sparx-logo-wrap">
      <div className="sparx-bolt-badge" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0b2e2a" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round">
          <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
        </svg>
      </div>
      <div>
        <div className="sparx-logo-name" style={{ color: darkText ? "#0b2421" : "#ffffff" }}>
          Sparx
        </div>
        <div className="sparx-logo-sub" style={{ color: darkText ? "#4b6b66" : "rgba(218, 245, 232, 0.72)" }}>
          LOAN SERVICES
        </div>
      </div>
    </div>
  );
}

export function StatementCardsArtwork() {
  return (
    <div className="stmt-artwork" aria-hidden="true">
      <div className="stmt-card stmt-card-back2" />
      <div className="stmt-card stmt-card-back1" />
      <div className="stmt-card stmt-card-front">
        <div className="stmt-card-title">
          <span className="stmt-brand">Sparx</span>
          <span className="stmt-sep">/</span>
          <span>Account statement</span>
        </div>
        <svg viewBox="0 0 260 44" className="stmt-wave">
          <path
            d="M 4 28 Q 48 18, 92 22 T 182 26 T 256 24"
            fill="none"
            stroke="#134e43"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <line x1="4" y1="38" x2="256" y2="38" stroke="rgba(19, 78, 67, 0.25)" strokeWidth="1.2" />
        </svg>
      </div>
    </div>
  );
}
