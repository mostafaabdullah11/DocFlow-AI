import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import logoLight from "../../assets/logo-light.webp";
import logoDark from "../../assets/logo-dark.webp";

interface BrandProps {
  light?: boolean;
  to?: string;
  compact?: boolean;
}

interface BrandImageProps {
  compact?: boolean;
  light?: boolean;
}

export function BrandImage({
  compact = false,
  light = false,
}: BrandImageProps) {
  const dimensions = compact
    ? { width: 132, maxWidth: "100%" }
    : undefined;

  if (light) {
    return (
      <img
        src={logoDark}
        className="df-brand-logo"
        alt="DocFlow AI"
        draggable={false}
        style={dimensions}
      />
    );
  }

  return (
    <>
      <img
        src={logoLight}
        className="df-brand-logo df-brand-light"
        alt="DocFlow AI"
        draggable={false}
        style={dimensions}
      />
      <img
        src={logoDark}
        className="df-brand-logo df-brand-dark"
        alt=""
        aria-hidden="true"
        draggable={false}
        style={dimensions}
      />
    </>
  );
}

export default function Brand({
  to = "/dashboard",
  compact = false,
  light = false,
}: BrandProps) {
  const uiText = useUiText();

  return (
    <Link
      to={to}
      className="inline-flex items-center min-w-0"
      aria-label={uiText("DocFlow AI home")}
    >
      <BrandImage compact={compact} light={light} />
    </Link>
  );
}
