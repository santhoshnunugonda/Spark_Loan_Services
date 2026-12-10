import React from "react";

export function PayoffChart({ curve = [] }) {
  if (!curve.length) return null;

  const width = 560;
  const height = 220;
  const padL = 56;
  const padR = 18;
  const padT = 18;
  const padB = 30;

  const maxMonth = Math.max(...curve.map((d) => d.month), 1);
  const maxBal = Math.max(...curve.map((d) => Math.max(d.baseline, d.improved)), 1);

  const xOf = (m) => padL + (m / maxMonth) * (width - padL - padR);
  const yOf = (b) => height - padB - (b / maxBal) * (height - padT - padB);

  const basePath = curve
    .map((d, i) => `${i === 0 ? "M" : "L"} ${xOf(d.month).toFixed(1)} ${yOf(d.baseline).toFixed(1)}`)
    .join(" ");
  const impPath = curve
    .map((d, i) => `${i === 0 ? "M" : "L"} ${xOf(d.month).toFixed(1)} ${yOf(d.improved).toFixed(1)}`)
    .join(" ");

  const areaPath =
    impPath +
    ` L ${xOf(curve[curve.length - 1].month).toFixed(1)} ${(height - padB).toFixed(1)}` +
    ` L ${xOf(curve[0].month).toFixed(1)} ${(height - padB).toFixed(1)} Z`;

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, marginBottom: 8 }}>
        <div style={{ display: "flex", gap: 16 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--muted)" }}>
            <span style={{ width: 14, height: 3, background: "#94a3b8", borderRadius: 2, display: "inline-block" }} />
            Baseline Schedule
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 700, color: "var(--teal)" }}>
            <span style={{ width: 14, height: 3, background: "#0d9488", borderRadius: 2, display: "inline-block" }} />
            Accelerated Payoff
          </span>
        </div>
        <span className="mono muted" style={{ fontSize: 11 }}>Balance Trajectory</span>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="chart-svg">
        <defs>
          <linearGradient id="tealArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#0d9488" stopOpacity="0.26" />
            <stop offset="100%" stopColor="#0d9488" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = yOf(maxBal * frac);
          return (
            <g key={frac}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="var(--border)" strokeDasharray="3 4" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--muted)" fontFamily="JetBrains Mono, monospace">
                ₹{Math.round((maxBal * frac) / 1000)}k
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#tealArea)" />
        <path d={basePath} fill="none" stroke="#94a3b8" strokeWidth="2.2" strokeDasharray="5 4" />
        <path d={impPath} fill="none" stroke="#0d9488" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />

        {curve.filter((_, i) => i === 0 || i === curve.length - 1 || i % 4 === 0).map((d) => (
          <circle key={d.month} cx={xOf(d.month)} cy={yOf(d.improved)} r="3.5" fill="#0d9488" stroke="var(--surface)" strokeWidth="1.5" />
        ))}

        <text x={padL} y={height - 8} fontSize="10" fill="var(--muted)" fontFamily="JetBrains Mono, monospace">Mo 0</text>
        <text x={(padL + width - padR) / 2} y={height - 8} textAnchor="middle" fontSize="10" fill="var(--muted)" fontFamily="JetBrains Mono, monospace">
          Mo {Math.round(maxMonth / 2)}
        </text>
        <text x={width - padR} y={height - 8} textAnchor="end" fontSize="10" fill="var(--muted)" fontFamily="JetBrains Mono, monospace">
          Mo {maxMonth}
        </text>
      </svg>
    </div>
  );
}

export function HealthGauge({ score = 0, rating = "Healthy" }) {
  const r = 46;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, score));
  const offset = c * (1 - pct / 100);
  const stroke = pct >= 80 ? "#16a34a" : pct >= 60 ? "#d97706" : "#dc2626";

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
      <svg width="118" height="118" viewBox="0 0 118 118" style={{ flexShrink: 0 }}>
        <circle cx="59" cy="59" r={r} fill="none" stroke="var(--border)" strokeWidth="10" />
        <circle
          cx="59"
          cy="59"
          r={r}
          fill="none"
          stroke={stroke}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={offset}
          transform="rotate(-90 59 59)"
          style={{ transition: "stroke-dashoffset 0.5s ease" }}
        />
        <text x="59" y="57" textAnchor="middle" fontSize="24" fontWeight="800" fill="var(--navy)">
          {pct}
        </text>
        <text x="59" y="74" textAnchor="middle" fontSize="10.5" fontWeight="700" fill="var(--muted)">
          / 100
        </text>
      </svg>
      <div>
        <div className="kpi-label">Account Health Rating</div>
        <div style={{ fontSize: 22, fontWeight: 800, color: stroke, marginTop: 4 }}>{rating}</div>
        <div className="muted">Calculated from KYC, arrears, reconciliation &amp; DTI</div>
      </div>
    </div>
  );
}
