import React, { useState } from "react";
import { SparxLogo, StatementCardsArtwork } from "./SparxBrandVisual";

export function LoginView({
  mode,
  setMode,
  email,
  setEmail,
  password,
  setPassword,
  fullName,
  setFullName,
  loginError,
  onLogin,
  onSignup,
  onBackHome,
}) {
  const [showPassword, setShowPassword] = useState(false);
  const [showHelp, setShowHelp] = useState(false);

  const isSignup = mode === "signup";

  return (
    <div className="auth-split-shell">
      <aside className="auth-hero-emerald">
        <div className="auth-hero-top">
          <SparxLogo />
        </div>

        <div className="auth-hero-center">
          <h1 className="auth-hero-headline">
            Your loan,
            <br />
            <span className="serif-italic">in focus.</span>
          </h1>
          <p className="auth-hero-sub">
            Review your balance, explore repayment options and follow every servicing request in one place.
          </p>
          <StatementCardsArtwork />
        </div>

        <div className="auth-hero-footer">
          Team Sparx &nbsp;/&nbsp; Loan servicing workspace
        </div>
      </aside>

      <main className="auth-form-cream">
        <div className="auth-form-box">
          <button type="button" className="auth-back-link" onClick={onBackHome}>
            ← Back to Home
          </button>

          <div className="auth-eyebrow">ACCOUNT ACCESS</div>
          <h2 className="auth-title">{isSignup ? "Create account." : "Welcome back."}</h2>
          <p className="muted" style={{ marginBottom: 22 }}>
            {isSignup
              ? "Register your customer profile to start servicing loans."
              : "Sign in to your servicing workspace."}
          </p>

          {loginError && (
            <div className="error-box" role="alert">
              {loginError}
            </div>
          )}

          <form onSubmit={isSignup ? onSignup : onLogin}>
            {isSignup && (
              <div className="field">
                <label htmlFor="auth-name">Full name</label>
                <input
                  id="auth-name"
                  type="text"
                  placeholder="Alex Rivera"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
            )}

            <div className="field">
              <label htmlFor="auth-email">Email address</label>
              <input
                id="auth-email"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="auth-password">Password</label>
              <div className="password-wrap">
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  placeholder={isSignup ? "Minimum 8 characters" : "Enter your password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={isSignup ? 8 : undefined}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
            </div>

            <button className="btn btn-emerald" style={{ width: "100%", padding: "12px 16px", fontSize: 14, marginTop: 4 }} type="submit">
              {isSignup ? "Create account" : "Sign in"}
            </button>
          </form>

          <div className="auth-switch-row">
            {isSignup ? (
              <>
                Already have an account?{" "}
                <button type="button" className="text-link" onClick={() => setMode("signin")}>
                  Sign in
                </button>
              </>
            ) : (
              <>
                New to Sparx?{" "}
                <button type="button" className="text-link" onClick={() => setMode("signup")}>
                  Create an account
                </button>
              </>
            )}
          </div>

          {import.meta.env.DEV && (
            <div className="auth-help-wrap">
              <button type="button" className="auth-help-toggle" onClick={() => setShowHelp((v) => !v)}>
                <span>{showHelp ? "▾" : "▸"}</span> Need access or a password reset?
              </button>
              {showHelp && (
                <div className="auth-help-panel">
                  <p className="muted" style={{ margin: "0 0 10px", fontSize: 12.5 }}>
                    For production environments, contact your Bank Servicing Administrator. For local demo testing, quick-fill a synthetic account:
                  </p>
                  <div className="demo-pills">
                    <button
                      type="button"
                      className="pill-btn"
                      onClick={() => {
                        setMode("signin");
                        setEmail("aarav.mehta@example.com");
                        setPassword("demo123");
                      }}
                    >
                      Aarav (Customer)
                    </button>
                    <button
                      type="button"
                      className="pill-btn"
                      onClick={() => {
                        setMode("signin");
                        setEmail("priya.nair@example.com");
                        setPassword("demo123");
                      }}
                    >
                      Priya (KYC Demo)
                    </button>
                    <button
                      type="button"
                      className="pill-btn"
                      onClick={() => {
                        setMode("signin");
                        setEmail("officer@sparxbank.com");
                        setPassword("officer123");
                      }}
                    >
                      Vikram (Bank Officer)
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
