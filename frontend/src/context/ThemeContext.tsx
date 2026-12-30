import {
  createContext,
  useContext,
  useEffect,
  useState,
} from "react";

import type { ReactNode } from "react";

import { useAuth } from "./AuthContext";
import { isPlatformUser } from "../types/auth";
import { apiRequest } from "../services/api";
import { isLiveWorkspace } from "../services/workspaceService";
import { V22Icon } from "../components/ui/V22Icons";
import type { ThemePreference } from "../types/auth";
import { useLanguage } from "./LanguageContext";

const KEY = "docflow.theme.v22";
const EVENT = "docflow-theme-change";

export function isTheme(value: unknown): value is ThemePreference {
  return value === "LIGHT" || value === "DARK" || value === "SYSTEM";
}

export function readTheme(): ThemePreference {
  try {
    const value = localStorage.getItem(KEY);
    return isTheme(value) ? value : "SYSTEM";
  } catch {
    return "SYSTEM";
  }
}

export function resolveTheme(
  value: ThemePreference,
  dark: boolean,
): "dark" | "light" {
  return value === "DARK" || (value === "SYSTEM" && dark)
    ? "dark"
    : "light";
}

export function commitTheme(value: ThemePreference) {
  try {
    localStorage.setItem(KEY, value);
  } catch {
    // Preference remains available in memory.
  }

  const dark =
    window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;

  document.documentElement.dataset.theme = resolveTheme(value, dark);

  window.dispatchEvent(
    new CustomEvent(EVENT, {
      detail: value,
    }),
  );
}

interface ThemeContextValue {
  preference: ThemePreference;
  resolved: "light" | "dark";
  choose: (value: ThemePreference) => Promise<void>;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function useTheme() {
  return useContext(ThemeContext);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { user, isAuthenticated } = useAuth();
  const [preference, setPreference] = useState<ThemePreference>(readTheme);
  const [systemDark, setSystemDark] = useState<boolean>(
    () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false,
  );

  const identity = isAuthenticated ? user?.id : undefined;
  const profileEndpoint = isPlatformUser(user) ? "/platform/profile" : "/account/profile";

  useEffect(() => {
    const sync = (event: Event) => {
      const value = (event as CustomEvent<unknown>).detail;
      if (isTheme(value)) {
        setPreference(value);
      }
    };

    window.addEventListener(EVENT, sync);
    return () => window.removeEventListener(EVENT, sync);
  }, []);

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");

    const apply = () => {
      const isDark = media?.matches ?? false;
      setSystemDark(isDark);
      document.documentElement.dataset.theme = resolveTheme(
        preference,
        isDark,
      );
    };

    apply();
    media?.addEventListener("change", apply);
    return () => media?.removeEventListener("change", apply);
  }, [preference]);

  useEffect(() => {
    if (!isLiveWorkspace || !identity) {
      return;
    }

    const controller = new AbortController();

    const sync = (event: Event) => {
      if (isTheme((event as CustomEvent<unknown>).detail)) {
        controller.abort();
      }
    };

    window.addEventListener(EVENT, sync);

    void apiRequest<{ theme_preference: ThemePreference }>(profileEndpoint, {
      requiresAuth: true,
      signal: controller.signal,
    })
      .then((profile) => {
        if (
          !controller.signal.aborted &&
          isTheme(profile.theme_preference)
        ) {
          commitTheme(profile.theme_preference);
        }
      })
      .catch(() => {
        // Keep the cached preference.
      });

    return () => {
      controller.abort();
      window.removeEventListener(EVENT, sync);
    };
  }, [identity, profileEndpoint]);

  async function choose(value: ThemePreference) {
    if (isLiveWorkspace && identity) {
      const profile = await apiRequest<{ theme_preference: ThemePreference }>(
        profileEndpoint,
        {
          method: "PATCH",
          requiresAuth: true,
          body: { theme_preference: value },
        },
      );

      if (!isTheme(profile.theme_preference)) {
        throw new Error("Invalid theme returned by the server.");
      }

      commitTheme(profile.theme_preference);
    } else {
      commitTheme(value);
    }
  }

  const resolved = resolveTheme(preference, systemDark);

  return (
    <ThemeContext.Provider value={{ preference, resolved, choose }}>
      {children}
    </ThemeContext.Provider>
  );
}

/** Compact icon-only theme toggle button (Moon -> switch to Dark Mode, Sun -> switch to Light Mode) */
export function V22ThemeQuickToggle({ compact = false }: { compact?: boolean }) {
  const theme = useContext(ThemeContext);
  const { language } = useLanguage();
  const [busy, setBusy] = useState(false);

  const currentResolved =
    theme?.resolved ??
    (typeof document !== "undefined" &&
    document.documentElement.dataset.theme === "dark"
      ? "dark"
      : "light");

  const isDark = currentResolved === "dark";

  async function toggle() {
    if (busy) return;
    const next: ThemePreference = isDark ? "LIGHT" : "DARK";
    if (!theme) {
      commitTheme(next);
      return;
    }
    setBusy(true);
    try {
      await theme.choose(next);
    } catch {
      commitTheme(next);
    } finally {
      setBusy(false);
    }
  }

  const label = isDark
    ? language === "ar"
      ? "التبديل إلى الوضع الفاتح"
      : "Switch to light mode"
    : language === "ar"
      ? "التبديل إلى الوضع الداكن"
      : "Switch to dark mode";

  return (
    <button
      type="button"
      data-theme-toggle="true"
      aria-label={label}
      aria-pressed={isDark}
      disabled={busy}
      onClick={() => void toggle()}
      title={label}
      className={`${
        compact ? "w-8 h-8" : "w-9 h-9"
      } rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] text-[#475467] inline-flex items-center justify-center shrink-0 transition`}
    >
      <V22Icon name={isDark ? "sun" : "moon"} size={compact ? 16 : 17} />
    </button>
  );
}

export function ThemeControl({ compact = false }: { compact?: boolean }) {
  const theme = useContext(ThemeContext);
  const { language } = useLanguage();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!theme) return null;

  return (
    <div className="inline-flex items-center gap-2 flex-wrap">
      <label className="inline-flex items-center gap-2 text-[12.5px] font-semibold text-[#475467]">
        <span className={compact ? "sr-only" : ""}>
          {language === "ar" ? "المظهر" : "Theme"}
        </span>
        <select
          aria-label="Theme"
          value={theme.preference}
          disabled={busy}
          className={
            compact
              ? "h-8 px-2.5 rounded-lg border border-[#E2E8F0] bg-white text-[12px] font-semibold text-[#475569] focus:outline-none focus:border-[#2563EB]"
              : "h-10 px-3.5 rounded-xl border border-[#EAECF0] bg-white text-[13px] font-semibold text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          }
          onChange={async (event) => {
            const value = event.target.value;
            if (!isTheme(value)) return;
            setBusy(true);
            setError("");
            try {
              await theme.choose(value);
            } catch (reason) {
              setError(
                reason instanceof Error
                  ? reason.message
                  : "Could not save theme.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          <option value="LIGHT">{language === "ar" ? "فاتح" : "Light"}</option>
          <option value="DARK">{language === "ar" ? "داكن" : "Dark"}</option>
          <option value="SYSTEM">
            {language === "ar" ? "حسب الجهاز" : "System"}
          </option>
        </select>
      </label>

      {error && (
        <span role="alert" className="text-[12px] font-medium text-red-600">
          {error}
        </span>
      )}
    </div>
  );
}
