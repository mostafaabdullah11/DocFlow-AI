import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import Brand from "../common/Brand";
import { AuthShowcase } from "../common/OriginalDesign";
import { V22ThemeQuickToggle } from "../../context/ThemeContext";
import { useLanguage, useUiText } from "../../context/LanguageContext";
import { V22Icon } from "../ui/V22Icons";

export default function AriesAuth({
  kind,
  wide = false,
  children,
}: {
  kind: "login" | "register";
  wide?: boolean;
  children: ReactNode;
}) {
  const uiText = useUiText();
  const { language, setLanguage } = useLanguage();

  const tabClass = ({ isActive }: { isActive: boolean }) =>
    `px-2 sm:px-3 py-1 rounded-lg text-[12px] font-semibold transition whitespace-nowrap ${
      isActive
        ? "bg-white text-[#0F172A] shadow-card border border-[#E2E8F0]/80"
        : "text-[#64748B] hover:text-[#0F172A]"
    }`;

  return (
    <div id="auth-root" data-auth={kind}>
      <div className="min-h-screen w-full flex flex-col lg:flex-row bg-white text-[#0F172A]">
        {/* LEFT SIDE: AUTHENTICATION WORKSPACE (52%) */}
        <section className="w-full lg:w-[52%] min-h-screen bg-white flex flex-col justify-between border-e border-[#E2E8F0]">
          <header className="w-full px-5 sm:px-8 pt-6 pb-4 flex flex-wrap items-center justify-between gap-3">
            <Brand to="/" />

            <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
              <nav
                className="inline-flex items-center gap-1 p-1 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]"
                aria-label={uiText("Authentication navigation")}
              >
                <NavLink to="/login" end className={tabClass}>
                  {uiText("Sign In")}
                </NavLink>
                <NavLink to="/register" end className={tabClass}>
                  {uiText("Create Company")}
                </NavLink>
              </nav>

              <button
                type="button"
                onClick={() => setLanguage(language === "ar" ? "en" : "ar")}
                aria-label={uiText("Language")}
                className="h-8 px-2 sm:px-2.5 rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] text-[11.5px] font-semibold text-[#475467] inline-flex items-center gap-1.5 transition"
              >
                <V22Icon name="globe" size={14} className="hidden min-[370px]:block text-[#667085]" />
                <span>{language === "ar" ? "EN" : "عربي"}</span>
              </button>

              <V22ThemeQuickToggle compact />
            </div>
          </header>

          <main className="flex-1 flex flex-col px-5 sm:px-8 py-6 sm:py-8">
            <div
              className={`w-full my-auto mx-auto ${
                wide ? "max-w-[620px]" : "max-w-[440px]"
              } view-enter`}
            >
              {children}
            </div>
          </main>

          <footer className="px-5 sm:px-8 py-4 border-t border-[#F1F5F9] flex flex-wrap items-center justify-between gap-2 text-[12px] text-[var(--df-muted)]">
            <span>
              © {new Date().getFullYear()}
              {uiText(" DocFlow AI. All rights reserved.")}
            </span>
          </footer>
        </section>

        {/* RIGHT SIDE: V22 ENTERPRISE PRODUCT SHOWCASE (48%) */}
        <AuthShowcase />
      </div>
    </div>
  );
}
