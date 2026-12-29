import type { ReactNode } from "react";

export type V22IconName =
  | "dashboard"
  | "upload"
  | "library"
  | "review"
  | "validation"
  | "duplicates"
  | "po-matching"
  | "analytics"
  | "export"
  | "approval-queue"
  | "activity-log"
  | "team"
  | "settings"
  | "email"
  | "financial-operations"
  | "business-workspace"
  | "search"
  | "bell"
  | "plus"
  | "check"
  | "check-circle"
  | "alert"
  | "shield"
  | "lock"
  | "mail"
  | "user"
  | "users"
  | "building"
  | "eye"
  | "eye-off"
  | "refresh"
  | "download"
  | "trash"
  | "chevron-left"
  | "chevron-right"
  | "chevron-down"
  | "close"
  | "sparkles"
  | "send"
  | "clock"
  | "file"
  | "layers"
  | "credit"
  | "sun"
  | "moon"
  | "globe"
  | "logout"
  | "menu"
  | "copy"
  | "bolt"
  | "info";

export type V22Tone =
  | "blue"
  | "cyan"
  | "green"
  | "amber"
  | "red"
  | "purple"
  | "slate";

function iconPaths(name: V22IconName): ReactNode {
  switch (name) {
    case "dashboard":
      return (
        <>
          <rect x="3" y="3" width="7" height="7" rx="1.5" />
          <rect x="14" y="3" width="7" height="7" rx="1.5" />
          <rect x="14" y="14" width="7" height="7" rx="1.5" />
          <rect x="3" y="14" width="7" height="7" rx="1.5" />
        </>
      );
    case "upload":
      return <path d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M12 4v12m0-12l-4 4m4-4l4 4" />;
    case "library":
    case "file":
      return (
        <path d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      );
    case "review":
      return (
        <path d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
      );
    case "validation":
    case "check-circle":
      return <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />;
    case "duplicates":
      return (
        <path d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
      );
    case "po-matching":
      return <path d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4" />;
    case "analytics":
      return (
        <path d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
      );
    case "export":
    case "download":
      return <path d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />;
    case "approval-queue":
      return <path d="M9 12l2 2 4-4M5 3h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2z" />;
    case "activity-log":
      return <path d="M3 12h4l3-7 4 14 3-7h4" />;
    case "team":
    case "users":
      return (
        <path d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" />
      );
    case "settings":
      return (
        <>
          <path d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
          <circle cx="12" cy="12" r="3" />
        </>
      );
    case "email":
    case "mail":
      return (
        <path d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
      );
    case "financial-operations":
    case "credit":
      return (
        <>
          <rect x="3" y="5" width="18" height="14" rx="2.5" />
          <path d="M3 10h18M7 15h4" />
        </>
      );
    case "business-workspace":
    case "building":
      return (
        <path d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
      );
    case "search":
      return <path d="M21 21l-4.35-4.35M11 19a8 8 0 100-16 8 8 0 000 16z" />;
    case "bell":
      return (
        <path d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
      );
    case "plus":
      return <path d="M12 4v16m8-8H4" />;
    case "check":
      return <path d="M5 13l4 4L19 7" />;
    case "alert":
      return <path d="M12 9v3m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />;
    case "info":
      return <path d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />;
    case "shield":
      return (
        <path d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
      );
    case "lock":
      return (
        <path d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
      );
    case "user":
      return <path d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />;
    case "eye":
      return (
        <>
          <path d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          <path d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
        </>
      );
    case "eye-off":
      return (
        <path d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.542-7a9.97 9.97 0 012.223-3.592m3.287-2.208A9.956 9.956 0 0112 5c4.478 0 8.268 2.943 9.542 7a9.97 9.97 0 01-4.132 5.411M15 12a3 3 0 00-4.243-2.757M9.88 9.88a3 3 0 004.24 4.24M3 3l18 18" />
      );
    case "refresh":
      return <path d="M20 11a8 8 0 10-2 6M20 4v7h-7" />;
    case "trash":
      return <path d="M3 6h18M9 6V4h6v2m4 0l-1 14H6L5 6m5 4v6m4-6v6" />;
    case "chevron-left":
      return <path d="M15 19l-7-7 7-7" />;
    case "chevron-right":
      return <path d="M9 5l7 7-7 7" />;
    case "chevron-down":
      return <path d="M19 9l-7 7-7-7" />;
    case "close":
      return <path d="M6 18L18 6M6 6l12 12" />;
    case "sparkles":
      return (
        <>
          <path d="M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4L12 3z" />
          <path d="M19 2v4M17 4h4" />
        </>
      );
    case "send":
      return <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z" />;
    case "clock":
      return <path d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />;
    case "layers":
      return <path d="M12 3l10 5-10 5L2 8l10-5zm-10 9l10 5 10-5M2 16l10 5 10-5" />;
    case "sun":
      return (
        <>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32l1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32l1.41-1.41" />
        </>
      );
    case "moon":
      return <path d="M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z" />;
    case "globe":
      return (
        <>
          <circle cx="12" cy="12" r="9" />
          <path d="M3.6 9h16.8M3.6 15h16.8M12 3a14.5 14.5 0 010 18M12 3a14.5 14.5 0 000 18" />
        </>
      );
    case "logout":
      return (
        <path d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
      );
    case "menu":
      return <path d="M4 6h16M4 12h16M4 18h16" />;
    case "copy":
      return (
        <>
          <rect x="8" y="8" width="12" height="12" rx="2" />
          <path d="M16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2" />
        </>
      );
    case "bolt":
      return <path d="M13 2L4 14h7l-1 8 10-12h-7l1-8z" />;
  }
}

export function V22Icon({
  name,
  size = 18,
  className = "",
  strokeWidth = 1.9,
}: {
  name: V22IconName;
  size?: number;
  className?: string;
  strokeWidth?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${className}`.trim()}
      aria-hidden="true"
    >
      {iconPaths(name)}
    </svg>
  );
}

export function TonedIcon({
  name,
  tone = "blue",
  className = "",
}: {
  name: V22IconName;
  tone?: V22Tone;
  className?: string;
}) {
  return (
    <span className={`dfv-icon ${className}`.trim()} data-tone={tone}>
      <V22Icon name={name} size={18} strokeWidth={1.85} />
    </span>
  );
}
