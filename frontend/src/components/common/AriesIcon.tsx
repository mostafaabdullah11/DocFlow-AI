
import type { SVGProps } from "react";

type IconName =
  | "home"
  | "users"
  | "logout"
  | "building"
  | "mail"
  | "lock"
  | "eye"
  | "eye-off"
  | "arrow"
  | "plus"
  | "check"
  | "shield"
  | "refresh"
  | "calendar"
  | "user"
  | "menu"
  | "close"
  | "chevron"
  | "search"
  | "info"
  | "sparkle"
  | "briefcase";

type Props = SVGProps<SVGSVGElement> & {
  name: IconName;
  size?: number;
};

export default function AriesIcon({
  name,
  size = 18,
  ...props
}: Props) {
  const shared = {
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };

  let paths;

  switch (name) {
    case "home":
      paths = (
        <>
          <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
          <path d="M9 21v-8h6v8" />
        </>
      );
      break;

    case "users":
      paths = (
        <>
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
        </>
      );
      break;

    case "logout":
      paths = (
        <>
          <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
          <path d="m16 17 5-5-5-5M21 12H9" />
        </>
      );
      break;

    case "building":
      paths = (
        <>
          <rect x="3" y="4" width="18" height="17" rx="2" />
          <path d="M8 9h2M14 9h2M8 13h2M14 13h2M10 21v-4h4v4" />
        </>
      );
      break;

    case "mail":
      paths = (
        <>
          <rect x="2" y="4" width="20" height="16" rx="3" />
          <path d="m3 6 9 7 9-7" />
        </>
      );
      break;

    case "lock":
      paths = (
        <>
          <rect x="4" y="10" width="16" height="12" rx="2" />
          <path d="M8 10V7a4 4 0 0 1 8 0v3M12 15v2" />
        </>
      );
      break;

    case "eye":
      paths = (
        <>
          <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z" />
          <circle cx="12" cy="12" r="3" />
        </>
      );
      break;

    case "eye-off":
      paths = (
        <>
          <path d="m3 3 18 18M10.6 5.1c.46-.07.93-.1 1.4-.1 6 0 10 7 10 7a18 18 0 0 1-3 3.6M6.6 6.7C3.7 8.4 2 12 2 12s4 7 10 7a10 10 0 0 0 4.3-.9" />
        </>
      );
      break;

    case "arrow":
      paths = <path d="M4 12h16m-7-7 7 7-7 7" />;
      break;

    case "plus":
      paths = <path d="M12 5v14M5 12h14" />;
      break;

    case "check":
      paths = <path d="m5 12 4 4L19 6" />;
      break;

    case "shield":
      paths = (
        <>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
          <path d="m9 12 2 2 4-4" />
        </>
      );
      break;

    case "refresh":
      paths = (
        <>
          <path d="M20 11a8 8 0 0 0-14-5L3 9m0-5v5h5M4 13a8 8 0 0 0 14 5l3-3m0 5v-5h-5" />
        </>
      );
      break;

    case "calendar":
      paths = (
        <>
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M7 3v4M17 3v4M3 10h18" />
        </>
      );
      break;

    case "user":
      paths = (
        <>
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21a8 8 0 0 1 16 0" />
        </>
      );
      break;

    case "menu":
      paths = <path d="M4 7h16M4 12h16M4 17h16" />;
      break;

    case "close":
      paths = <path d="M5 5l14 14M19 5 5 19" />;
      break;

    case "chevron":
      paths = <path d="m9 18 6-6-6-6" />;
      break;

    case "search":
      paths = (
        <>
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m16 16 5 5" />
        </>
      );
      break;

    case "info":
      paths = (
        <>
          <circle cx="12" cy="12" r="10" />
          <path d="M12 11v5m0-8h.01" />
        </>
      );
      break;

    case "sparkle":
      paths = (
        <>
          <path d="m12 2 1.8 7.2L21 11l-7.2 1.8L12 20l-1.8-7.2L3 11l7.2-1.8L12 2ZM19 18v4m-2-2h4" />
        </>
      );
      break;

    case "briefcase":
      paths = (
        <>
          <rect x="3" y="7" width="18" height="14" rx="2" />
          <path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18" />
        </>
      );
      break;
  }

  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      aria-hidden="true"
      {...shared}
      {...props}
    >
      {paths}
    </svg>
  );
}
