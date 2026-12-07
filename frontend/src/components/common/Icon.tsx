import type { ReactNode, SVGProps } from "react";

export type IconName =
  | "arrow-right"
  | "arrow-left"
  | "arrow-up-right"
  | "arrow-down"
  | "check"
  | "check-circle"
  | "chevron-left"
  | "chevron-right"
  | "chevron-down"
  | "dashboard"
  | "users"
  | "file"
  | "files"
  | "sparkles"
  | "shield"
  | "lock"
  | "mail"
  | "user"
  | "building"
  | "eye"
  | "eye-off"
  | "plus"
  | "log-out"
  | "settings"
  | "layers"
  | "activity"
  | "clock"
  | "menu"
  | "x"
  | "bolt"
  | "globe"
  | "check-square"
  | "more"
  | "search"
  | "key"
  | "database"
  | "wand"
  | "help"
  | "refresh"
  | "filter"
  | "arrow-up"
  | "info";

type IconProps = Omit<SVGProps<SVGSVGElement>, "children"> & {
  name: IconName;
  size?: number;
};

const paths: Record<IconName, ReactNode> = {
  "arrow-right": (
    <>
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </>
  ),

  "arrow-left": (
    <>
      <path d="M19 12H5" />
      <path d="m11 18-6-6 6-6" />
    </>
  ),

  "arrow-up-right": (
    <>
      <path d="M7 17 17 7" />
      <path d="M7 7h10v10" />
    </>
  ),

  "arrow-down": (
    <>
      <path d="M12 4v16" />
      <path d="m6 14 6 6 6-6" />
    </>
  ),

  "arrow-up": (
    <>
      <path d="M12 20V4" />
      <path d="m6 10 6-6 6 6" />
    </>
  ),

  "check": (
    <path d="m5 12 4 4L19 6" />
  ),

  "check-circle": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="m8 12 3 3 5-6" />
    </>
  ),

  "chevron-left": (
    <path d="m15 18-6-6 6-6" />
  ),

  "chevron-right": (
    <path d="m9 18 6-6-6-6" />
  ),

  "chevron-down": (
    <path d="m6 9 6 6 6-6" />
  ),

  "dashboard": (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </>
  ),

  "users": (
    <>
      <path d="M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 20v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    </>
  ),

  "file": (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
      <path d="M14 2v6h6M8 13h8M8 17h6" />
    </>
  ),

  "files": (
    <>
      <rect x="7" y="7" width="14" height="14" rx="2" />
      <path d="M17 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h2M11 12h6M11 16h4" />
    </>
  ),

  "sparkles": (
    <>
      <path d="m12 3 1.5 5.5L19 10l-5.5 1.5L12 17l-1.5-5.5L5 10l5.5-1.5L12 3Z" />
      <path d="m19 16 .6 2.4L22 19l-2.4.6L19 22l-.6-2.4L16 19l2.4-.6L19 16ZM4 2l.5 1.5L6 4l-1.5.5L4 6l-.5-1.5L2 4l1.5-.5L4 2Z" />
    </>
  ),

  "shield": (
    <>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),

  "lock": (
    <>
      <rect x="5" y="10" width="14" height="11" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" />
    </>
  ),

  "mail": (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m3 7 9 6 9-6" />
    </>
  ),

  "user": (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21v-2a8 8 0 0 1 16 0v2" />
    </>
  ),

  "building": (
    <>
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M9 21v-5h6v5M8 8h.01M12 8h.01M16 8h.01M8 12h.01M12 12h.01M16 12h.01" />
    </>
  ),

  "eye": (
    <>
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),

  "eye-off": (
    <>
      <path d="m3 3 18 18M10.6 5.2A11 11 0 0 1 12 5c6.4 0 10 7 10 7a15 15 0 0 1-3.1 3.8M6 6.1C3.4 8 2 12 2 12s3.6 7 10 7c1.4 0 2.7-.3 3.8-.8M10 10a3 3 0 0 0 4 4" />
    </>
  ),

  "plus": (
    <path d="M12 5v14M5 12h14" />
  ),

  "log-out": (
    <>
      <path d="M10 17l5-5-5-5M15 12H3" />
      <path d="M12 3h6a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3h-6" />
    </>
  ),

  "settings": (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2 2-.1-.1a1.7 1.7 0 0 0-1.9-.3l-.2.1a1.7 1.7 0 0 0-1 1.5V21h-3v-.8a1.7 1.7 0 0 0-1-1.5l-.2-.1a1.7 1.7 0 0 0-1.9.3l-.1.1-2-2 .1-.1a1.7 1.7 0 0 0 .3-1.9l-.1-.2a1.7 1.7 0 0 0-1.5-1H4v-3h.8a1.7 1.7 0 0 0 1.5-1l.1-.2a1.7 1.7 0 0 0-.3-1.9L6 7.5l2-2 .1.1a1.7 1.7 0 0 0 1.9.3l.2-.1a1.7 1.7 0 0 0 1-1.5V3h3v.8a1.7 1.7 0 0 0 1 1.5l.2.1a1.7 1.7 0 0 0 1.9-.3l.1-.1 2 2-.1.1a1.7 1.7 0 0 0-.3 1.9l.1.2a1.7 1.7 0 0 0 1.5 1h.8v3h-.8a1.7 1.7 0 0 0-1.5 1l-.1.2Z" />
    </>
  ),

  "layers": (
    <>
      <path d="m12 2 10 5-10 5L2 7l10-5ZM2 12l10 5 10-5M2 17l10 5 10-5" />
    </>
  ),

  "activity": (
    <path d="M3 12h4l3-8 4 16 3-8h4" />
  ),

  "clock": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),

  "menu": (
    <path d="M4 7h16M4 12h16M4 17h16" />
  ),

  "x": (
    <path d="M5 5l14 14M19 5 5 19" />
  ),

  "bolt": (
    <path d="m13 2-9 12h7l-1 8 10-12h-7l0-8Z" />
  ),

  "globe": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" />
    </>
  ),

  "check-square": (
    <>
      <rect x="3" y="3" width="18" height="18" rx="3" />
      <path d="m8 12 3 3 5-6" />
    </>
  ),

  "more": (
    <>
      <circle cx="5" cy="12" r="1" />
      <circle cx="12" cy="12" r="1" />
      <circle cx="19" cy="12" r="1" />
    </>
  ),

  "search": (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m16 16 5 5" />
    </>
  ),

  "key": (
    <>
      <circle cx="8" cy="15" r="4" />
      <path d="m10.8 12.2 9-9L22 5.4l-2.5 2.5-2-2-2.5 2.5 2 2-4 4" />
    </>
  ),

  "database": (
    <>
      <ellipse cx="12" cy="5" rx="9" ry="3" />
      <path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5M3 12c0 1.7 4 3 9 3s9-1.3 9-3" />
    </>
  ),

  "wand": (
    <>
      <path d="m4 20 12-12 4 4L8 24M14 6l1-3 1 3 3 1-3 1-1 3-1-3-3-1 3-1ZM4 2l.5 2L6 4.5 4.5 5 4 7l-.5-2L2 4.5 3.5 4 4 2Z" />
    </>
  ),

  "help": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9a2.5 2.5 0 1 1 4.3 1.7c-1.2 1.2-1.8 1.5-1.8 3M12 17h.01" />
    </>
  ),

  "refresh": (
    <>
      <path d="M20 7v5h-5M4 17v-5h5" />
      <path d="M5.3 9A7 7 0 0 1 18 7l2 5M4 12l2 5a7 7 0 0 0 12.7-2" />
    </>
  ),

  "filter": (
    <path d="M4 5h16l-6 7v6l-4 2v-8L4 5Z" />
  ),

  "info": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5M12 8h.01" />
    </>
  ),
};

export default function Icon({
  name,
  size = 20,
  ...props
}: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {paths[name]}
    </svg>
  );
}