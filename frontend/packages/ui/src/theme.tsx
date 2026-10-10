import { useSyncExternalStore } from "react";
import { Chip, ChipRow, IconButton } from "./components/basic";

/** Light, dark, or follow the device. Saved per browser; applied as ``data-theme`` on <html>. */
export type ThemeChoice = "light" | "dark" | "system";

const KEY = "kleim_theme";
const listeners = new Set<() => void>();

function read(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

function apply(choice: ThemeChoice) {
  const root = document.documentElement;
  if (choice === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", choice);
}

/** Call once before the app renders so the saved theme is in place on first paint. */
export function initTheme() {
  apply(read());
}

export function setTheme(choice: ThemeChoice) {
  try {
    if (choice === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
  apply(choice);
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  media.addEventListener("change", listener);
  return () => {
    listeners.delete(listener);
    media.removeEventListener("change", listener);
  };
}

const snapshot = () => `${read()}:${window.matchMedia("(prefers-color-scheme: dark)").matches ? "d" : "l"}`;

export function useTheme(): { choice: ThemeChoice; dark: boolean } {
  const value = useSyncExternalStore(subscribe, snapshot, () => "system:l");
  const [choice, device] = value.split(":") as [ThemeChoice, string];
  return { choice, dark: choice === "dark" || (choice === "system" && device === "d") };
}

/** One-tap switch between light and dark for navigation bars. */
export function ThemeToggle() {
  const { dark } = useTheme();
  return (
    <IconButton
      icon={dark ? "sun" : "moon"}
      label={dark ? "Switch to light mode" : "Switch to dark mode"}
      onClick={() => setTheme(dark ? "light" : "dark")}
    />
  );
}

/** Three-way choice for settings screens. */
export function ThemePicker() {
  const { choice } = useTheme();
  const options: { value: ThemeChoice; label: string }[] = [
    { value: "light", label: "Light" },
    { value: "dark", label: "Dark" },
    { value: "system", label: "Match device" },
  ];
  return (
    <ChipRow label="Appearance" wrap>
      {options.map((o) => (
        <Chip key={o.value} selected={choice === o.value} onClick={() => setTheme(o.value)}>
          {o.label}
        </Chip>
      ))}
    </ChipRow>
  );
}
