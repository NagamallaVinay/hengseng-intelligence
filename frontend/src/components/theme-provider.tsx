import { createContext, useContext, useLayoutEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { parseTheme, resolveTheme, systemQuery, themeKey, type Theme } from "@/hooks/theme";

type ThemeSettings = { preference: Theme; resolved: "light" | "dark"; setPreference: (value: Theme) => void };
const ThemeContext = createContext<ThemeSettings | null>(null);

function readPreference(): Theme {
  try {
    return parseTheme(localStorage.getItem(themeKey));
  } catch {
    return "system";
  }
}

function subscribe(callback: () => void) {
  const query = matchMedia(systemQuery);
  query.addEventListener("change", callback);
  return () => query.removeEventListener("change", callback);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setTheme] = useState(readPreference);
  const systemIsDark = useSyncExternalStore(subscribe, () => matchMedia(systemQuery).matches);
  const resolved = resolveTheme(preference, systemIsDark);

  useLayoutEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = resolved;
    root.style.colorScheme = resolved;
    root.style.removeProperty("background-color");
  }, [resolved]);

  function setPreference(value: Theme) {
    setTheme(value);
    try {
      localStorage.setItem(themeKey, value);
    } catch {
      // The selection still applies for the current session.
    }
  }

  return <ThemeContext.Provider value={{ preference, resolved, setPreference }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("ThemeProvider is required.");
  return value;
}
