import { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { useUiText } from "../../context/LanguageContext";
import { V22Accordion } from "../ui/Accordion";

export function GoogleAuthenticatorMark({ size = 22 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle cx="12" cy="12" r="11" fill="#F8FAFC" stroke="#E2E8F0" />
      <path
        d="M12 5.2v6.8"
        stroke="#4285F4"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M17.89 8.6L12 12"
        stroke="#EA4335"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M17.89 15.4L12 12"
        stroke="#FBBC05"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M12 18.8V12"
        stroke="#34A853"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M6.11 15.4L12 12"
        stroke="#4285F4"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M6.11 8.6L12 12"
        stroke="#1A73E8"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

const stores = {
  Android: "https://play.google.com/store/apps/details?id=com.google.android.apps.authenticator2",
  iOS: "https://apps.apple.com/app/google-authenticator/id388497605",
};

function AuthenticatorQR({ value, size, title }: {
  value: string;
  size: number;
  title: string;
}) {
  return (
    <div className="df-qr-safe shrink-0">
      <QRCodeSVG
        value={value}
        size={size}
        level="M"
        marginSize={4}
        bgColor="#FFFFFF"
        fgColor="#000000"
        title={title}
        role="img"
        className="block max-w-full h-auto"
      />
    </div>
  );
}

export function canRenderEnrollment(uri?: string): uri is string {
  // A version 40 QR at level M holds at most 2,331 bytes in byte mode.
  return typeof uri === "string" && uri.startsWith("otpauth://totp/") &&
    uri.length <= 2331 && new TextEncoder().encode(uri).length <= 2331;
}

export function EnrollmentQR({ uri }: { uri: string }) {
  const uiText = useUiText();
  return (
    <AuthenticatorQR
      value={uri}
      size={244}
      title={uiText("Scan this authenticator setup QR code")}
    />
  );
}

export function AuthenticatorDownload() {
  const uiText = useUiText();
  const [platform, setPlatform] = useState<keyof typeof stores>("Android");
  return (
    <V22Accordion
      icon={<GoogleAuthenticatorMark size={20} />}
      title={uiText("Need Google Authenticator on your phone?")}
      subtitle={uiText("Install the official Google Authenticator app for iOS or Android.")}
    >
      <div className="flex flex-col items-center gap-3 pt-2 text-center">
        <div className="flex gap-2" role="group" aria-label={uiText("Phone platform")}>
          {(["Android", "iOS"] as const).map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={platform === name}
              onClick={() => setPlatform(name)}
              className={platform === name ? "df-btn df-btn--primary" : "df-btn"}
            >
              {name}
            </button>
          ))}
        </div>
        <AuthenticatorQR
          value={stores[platform]}
          size={180}
          title={uiText("Google Authenticator mobile app download QR")}
        />
        <a
          href={stores[platform]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-[13px] font-semibold text-[var(--df-blue-text)] underline"
        >
          {platform === "Android" ? "Google Play" : "App Store"}
        </a>
        <p className="text-[12px] text-[var(--df-muted)] leading-relaxed">
          {uiText("Use your phone camera to download the app. Inside the app, scan the account QR above to link your account.")}
        </p>
      </div>
    </V22Accordion>
  );
}
