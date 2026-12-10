export const themeKey = "hengseng-theme";
export const systemQuery = "(prefers-color-scheme: dark)";
export type Theme = "light" | "dark" | "system";

export function parseTheme(preference: string | null): Theme {
  return preference === "light" || preference === "dark" ? preference : "system";
}

export function resolveTheme(preference: Theme, systemIsDark: boolean) {
  return preference === "system" ? (systemIsDark ? "dark" : "light") : preference;
}
