import {
  createContext,
  useContext,
  useEffect,
  useState,
} from "react";

import type { ReactNode } from "react";

import { useAuth } from "./AuthContext";

import { apiRequest } from "../services/api";

import {
  isLiveWorkspace,
} from "../services/workspaceService";

import type {
  ThemePreference,
} from "../types/auth";
import { useLanguage } from "./LanguageContext";


const KEY = "docflow.theme.v22";

const EVENT = "docflow-theme-change";


export function isTheme(
  value: unknown,
): value is ThemePreference {

  return (
    value === "LIGHT"
    || value === "DARK"
    || value === "SYSTEM"
  );
}


export function readTheme(): ThemePreference {

  try {

    const value = localStorage.getItem(KEY);

    return isTheme(value)
      ? value
      : "SYSTEM";

  } catch {

    return "SYSTEM";

  }
}


export function resolveTheme(
  value: ThemePreference,
  dark: boolean,
) {

  return (
    value === "DARK"
    || (value === "SYSTEM" && dark)
  )
    ? "dark"
    : "light";

}


export function commitTheme(
  value: ThemePreference,
) {

  try {

    localStorage.setItem(KEY, value);

  } catch {

    // Preference remains available in memory.

  }

  const dark = window.matchMedia?.(
    "(prefers-color-scheme: dark)",
  ).matches ?? false;

  document.documentElement.dataset.theme =
    resolveTheme(value, dark);

  window.dispatchEvent(
    new CustomEvent(EVENT, {
      detail: value,
    }),
  );
}


const ThemeContext = createContext<{
  preference: ThemePreference;

  choose: (
    value: ThemePreference,
  ) => Promise<void>;
} | null>(null);


export function ThemeProvider({
  children,
}: {
  children: ReactNode;
}) {

  const {
    user,
    isAuthenticated,
  } = useAuth();

  const [preference, setPreference] =
    useState(readTheme);

  const identity =
    isAuthenticated
      ? user?.id
      : undefined;


  useEffect(() => {

    const sync = (event: Event) => {

      const value =
        (event as CustomEvent<unknown>).detail;

      if (isTheme(value)) {
        setPreference(value);
      }

    };

    window.addEventListener(EVENT, sync);

    return () => {
      window.removeEventListener(EVENT, sync);
    };

  }, []);


  useEffect(() => {

    const media = window.matchMedia?.(
      "(prefers-color-scheme: dark)",
    );

    const apply = () => {

      document.documentElement.dataset.theme =
        resolveTheme(
          preference,
          media?.matches ?? false,
        );

    };

    apply();

    media?.addEventListener(
      "change",
      apply,
    );

    return () => {

      media?.removeEventListener(
        "change",
        apply,
      );

    };

  }, [preference]);


  useEffect(() => {

    if (!isLiveWorkspace || !identity) {
      return;
    }

    const controller =
      new AbortController();

    const sync = (event: Event) => {

      if (
        isTheme(
          (event as CustomEvent<unknown>).detail,
        )
      ) {

        controller.abort();

      }

    };

    window.addEventListener(EVENT, sync);

    void apiRequest<{
      theme_preference: ThemePreference;
    }>(
      "/account/profile",
      {
        requiresAuth: true,
        signal: controller.signal,
      },
    )
      .then(profile => {

        if (
          !controller.signal.aborted
          && isTheme(profile.theme_preference)
        ) {

          commitTheme(
            profile.theme_preference,
          );

        }

      })
      .catch(() => {

        // Keep the existing cached preference.
        // The settings page reports API errors.

      });

    return () => {

      controller.abort();

      window.removeEventListener(
        EVENT,
        sync,
      );

    };

  }, [identity]);


  async function choose(
    value: ThemePreference,
  ) {

    if (isLiveWorkspace && identity) {

      const profile = await apiRequest<{
        theme_preference: ThemePreference;
      }>(
        "/account/profile",
        {
          method: "PATCH",

          requiresAuth: true,

          body: {
            theme_preference: value,
          },
        },
      );

      if (
        !isTheme(profile.theme_preference)
      ) {

        throw new Error(
          "Invalid theme returned by the server.",
        );

      }

      commitTheme(
        profile.theme_preference,
      );

    } else {

      commitTheme(value);

    }

  }


  return (

    <ThemeContext.Provider
      value={{
        preference,
        choose,
      }}
    >

      {children}

    </ThemeContext.Provider>

  );

}


export function ThemeControl() {

  const theme = useContext(ThemeContext);
  const { language } = useLanguage();

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  if (!theme) return null;

  return (

    <div className="df-theme-control">

      <label className="df-theme-label">

        Theme

        <select
          aria-label="Theme"
          value={theme.preference}
          disabled={busy}
          onChange={async event => {

            const value =
              event.target.value;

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
          <option value="SYSTEM">{language === "ar" ? "حسب الجهاز" : "System"}</option>

        </select>

      </label>

      {error && (

        <span
          role="alert"
          className="df-theme-error"
        >
          {error}
        </span>

      )}

    </div>

  );

}
