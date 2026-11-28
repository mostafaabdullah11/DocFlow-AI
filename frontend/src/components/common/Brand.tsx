import { Link } from "react-router-dom";

interface BrandProps {
  light?: boolean;
  to?: string;
  compact?: boolean;
}

export default function Brand({
  to = "/dashboard",
  compact = false,
}: BrandProps) {
  return (
    <Link
      className="df-brand"
      to={to}
      aria-label="DocFlow AI home"
    >
      <span
        className="df-brand-mark"
        aria-hidden="true"
      >
        d
      </span>

      {!compact && (
        <span className="df-brand-word">
          docflow
          <span className="df-brand-ai">.ai</span>
        </span>
      )}
    </Link>
  );
}