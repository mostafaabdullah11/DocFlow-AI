
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import AriesIcon from "../common/AriesIcon";

type Props = {
  kind: "login" | "register";
  children: ReactNode;
};

export default function AriesAuth({
  kind,
  children,
}: Props) {
  const isLogin = kind === "login";

  return (
    <div className="aries-auth-page">
      <aside className="aries-auth-side">
        <div className="aries-auth-brand">
          <span className="aries-logo">
            <AriesIcon name="sparkle" size={22} />
          </span>

          DocFlow <b>AI</b>
        </div>

        <div className="aries-auth-feature">
          <div className="aries-auth-overline">
            A BETTER WAY TO WORK
          </div>

          <h1>
            Your documents.
            <br />
            <em>Your workspace.</em>
          </h1>

          <p>
            A simple, organized place to manage your
            team and keep your important business
            information within reach.
          </p>

          <div className="aries-auth-preview">
            <div className="aries-preview-head">
              <span className="aries-preview-mark">
                <AriesIcon name="briefcase" size={18} />
              </span>

              <strong>Workspace overview</strong>
              <span className="aries-tag">ACTIVE</span>
            </div>

            <div className="aries-preview-line">
              <AriesIcon name="shield" size={19} />
              <span>Secure account access</span>
              <AriesIcon name="check" size={17} />
            </div>

            <div className="aries-preview-line">
              <AriesIcon name="users" size={19} />
              <span>Team management</span>
              <AriesIcon name="check" size={17} />
            </div>

            <div className="aries-preview-line">
              <AriesIcon name="user" size={19} />
              <span>Role-based workspace</span>
              <AriesIcon name="check" size={17} />
            </div>
          </div>
        </div>

        <div className="aries-auth-side-bottom">
          <span>DocFlow AI</span>
          <span>Company workspace</span>
        </div>
      </aside>

      <section className="aries-auth-main">
        <div className="aries-auth-switch">
          {isLogin ? (
            <>
              New to DocFlow?{" "}
              <Link to="/register">
                Create company
                <AriesIcon name="arrow" size={15} />
              </Link>
            </>
          ) : (
            <>
              Already have an account?{" "}
              <Link to="/login">
                Sign in
                <AriesIcon name="arrow" size={15} />
              </Link>
            </>
          )}
        </div>

        <div className="aries-auth-card">
          {children}
        </div>

        <div className="aries-auth-foot">
          <AriesIcon name="shield" size={15} />
          Secure authentication · DocFlow AI
        </div>
      </section>
    </div>
  );
}
