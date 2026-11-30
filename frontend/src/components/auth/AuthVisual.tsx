import Brand from "../common/Brand";

export default function AuthVisual({
  registration = false,
}: {
  registration?: boolean;
}) {
  return (
    <section className="df-auth-showcase">
      <div className="df-auth-showcase-top">
        <Brand to="/login" />

        <span className="df-auth-showcase-label">
          DOCUMENT WORKSPACE
        </span>
      </div>

      <div className="df-auth-showcase-content">
        <p className="df-auth-overline">
          DOCFLOW AI / WORKSPACE
        </p>

        <h1>
          {registration ? (
            <>
              A fresh start
              <br />
              for your team.
            </>
          ) : (
            <>
              A calmer way
              <br />
              to work.
            </>
          )}
        </h1>

        <p>
          {registration
            ? "Bring your team together in one organized, considered space."
            : "Your people, documents and work — thoughtfully organized in one place."}
        </p>
      </div>

      <div className="df-showcase-footer">
        <span>Simple. Clear. Connected.</span>

        <span>
          © {new Date().getFullYear()} DocFlow AI
        </span>
      </div>
    </section>
  );
}