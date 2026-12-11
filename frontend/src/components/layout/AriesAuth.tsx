import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import Brand from "../common/Brand";

type Props = {
  kind: "login" | "register";
  children: ReactNode;
};

const BAR_HEIGHTS = [
  58, 44, 72, 64,
  84, 92, 70, 78,
  86, 62, 76, 90,
  82, 96, 88, 94,
];

function ProductShowcase() {
  return (
    <aside
      className="v25-showcase"
      aria-label="Illustrative product preview"
    >
      <div className="v25-glow v25-glow-top" />
      <div className="v25-glow v25-glow-bottom" />

      <div className="v25-showcase-header">
        <span className="v25-showcase-pill">
          <i />
          Illustrative financial automation dashboard
        </span>

        <span className="v25-sample-label">
          Sample data
        </span>
      </div>

      <div className="v25-showcase-cards">
        <article className="v25-float-card v25-extraction-card">
          <div className="v25-card-top">
            <div>
              <div className="v25-card-label">
                AI Extraction Success Rate
              </div>

              <div className="v25-metric-row">
                <strong className="v25-metric">
                  98.4%
                </strong>

                <span className="v25-chip v25-chip-green">
                  +4.2% this month
                </span>
              </div>
            </div>

            <span className="v25-chip v25-chip-sky">
              Hybrid OCR
            </span>
          </div>

          <div
            className="v25-bar-chart"
            aria-hidden="true"
          >
            {BAR_HEIGHTS.map((height, index) => (
              <span
                key={index}
                style={{
                  height: `${height}%`,
                  background:
                    height >= 90
                      ? "#2563EB"
                      : height >= 72
                        ? "#0EA5E9"
                        : "#38BDF8",
                  animationDelay: `${index * 35}ms`,
                }}
              />
            ))}
          </div>
        </article>

        <div className="v25-showcase-grid">
          <article className="v25-float-card">
            <div className="v25-card-top">
              <strong className="v25-invoice-number">
                Invoice #INV-2026-0842
              </strong>

              <span className="v25-chip v25-chip-green">
                Sample OCR result
              </span>
            </div>

            <div className="v25-invoice-details">
              <div>
                <span>Supplier</span>
                <strong>Delta Logistics</strong>
              </div>

              <div>
                <span>Total Amount</span>
                <strong>14,250 EGP</strong>
              </div>
            </div>

            <div className="v25-invoice-footer">
              <span className="v25-chip v25-chip-blue">
                99% sample confidence
              </span>

              <span className="v25-validation">
                ✓ R1–R3 Passed
              </span>
            </div>
          </article>

          <article className="v25-float-card v25-value-card">
            <div>
              <div className="v25-card-label">
                Example Invoice Value
              </div>

              <strong className="v25-value">
                $288,267
              </strong>
            </div>

            <svg
              viewBox="0 0 140 44"
              className="v25-sparkline"
              aria-hidden="true"
            >
              <defs>
                <linearGradient
                  id="v25-spark-gradient"
                  x1="0"
                  y1="0"
                  x2="0"
                  y2="1"
                >
                  <stop
                    offset="0%"
                    stopColor="#0EA5E9"
                    stopOpacity=".28"
                  />

                  <stop
                    offset="100%"
                    stopColor="#0EA5E9"
                    stopOpacity="0"
                  />
                </linearGradient>
              </defs>

              <path
                d="
                  M0 34 L18 28 L36 31
                  L54 20 L72 24 L90 12
                  L108 16 L124 8 L140 10
                  L140 44 L0 44 Z
                "
                fill="url(#v25-spark-gradient)"
              />

              <path
                d="
                  M0 34 L18 28 L36 31
                  L54 20 L72 24 L90 12
                  L108 16 L124 8 L140 10
                "
                fill="none"
                stroke="#0EA5E9"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </article>
        </div>
      </div>

      <div className="v25-showcase-copy">
        <h2>
          Intelligent financial document automation,
          built for accuracy.
        </h2>

        <p>
          Extract structured invoice and purchase order
          data, identify validation issues and duplicates,
          and manage document review workflows.
        </p>

        <div className="v25-feature-badges">
          <span>
            <i style={{ background: "#2563EB" }} />
            Secure Authentication
          </span>

          <span>
            <i style={{ background: "#10B981" }} />
            Document Validation
          </span>

          <span>
            <i style={{ background: "#0EA5E9" }} />
            Company Workspace
          </span>

          <span>
            <i style={{ background: "#6366F1" }} />
            Role-Based Access Control
          </span>
        </div>
      </div>
    </aside>
  );
}

export default function AriesAuth({
  kind,
  children,
}: Props) {
  return (
    <div
      className="aries-auth-page v25-auth-page"
      data-auth={kind}
    >
      <section className="aries-auth-main">
        <header className="v25-auth-header">
          <Brand to="/login" />

          <nav
            className="v25-auth-switch"
            aria-label="Authentication navigation"
          >
            <NavLink to="/login" end>
              Sign In
            </NavLink>

            <NavLink to="/register" end>
              Create Company
            </NavLink>
          </nav>
        </header>

        <main className="v25-auth-center">
          <div className="aries-auth-card">
            {children}
          </div>
        </main>

        <footer className="v25-auth-footer">
          <span>
            © {new Date().getFullYear()} DocFlow AI.
            All rights reserved.
          </span>

          <span>
            Enterprise IDP
          </span>
        </footer>
      </section>

      <ProductShowcase />
    </div>
  );
}