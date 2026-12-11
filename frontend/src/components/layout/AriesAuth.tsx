import type { ReactNode } from "react";

import {
  NavLink,
} from "react-router-dom";

import Brand from "../common/Brand";

import {
  OriginalShowcase,
} from "../common/OriginalDesign";

import {
  ThemeControl,
} from "../../context/ThemeContext";


export default function AriesAuth({
  kind,
  children,
}: {
  kind: "login" | "register";
  children: ReactNode;
}) {

  return (

    <div
      id="auth-root"
      className="aries-auth-page v25-auth-page df-v22-auth"
      data-auth={kind}
    >

      <section className="aries-auth-main w-full lg:w-[52%] min-h-screen bg-white flex flex-col justify-between border-r border-[#E2E8F0]">

        <header className="v25-auth-header w-full px-5 sm:px-8 pt-6 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">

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

          <div className="aries-auth-card w-full max-w-[440px]">

            {children}

          </div>

        </main>


        <footer className="v25-auth-footer">

          <span>

            © {new Date().getFullYear()} DocFlow AI.
            All rights reserved.

          </span>

          <ThemeControl />

          <span>

            Enterprise IDP

          </span>

        </footer>

      </section>


      <OriginalShowcase />

    </div>

  );

}
