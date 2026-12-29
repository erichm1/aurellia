// The staff panel is styled by AdminLTE, the studio by the game's own sheet. Both style plain buttons and
// tables, so only one of them may be on the page at a time.
import { useLayoutEffect, useState } from "react";
import adminlte from "admin-lte/dist/css/adminlte.min.css?url";
import icons from "bootstrap-icons/font/bootstrap-icons.min.css?url";
import game from "../ui/styles.css?url";
import panel from "./admin.css?url";

const SHEETS = { panel: [adminlte, icons, panel], studio: [game] };

/** Puts these sheets on the page while the component is there. True once they are loaded. */
export function useSheets(which: keyof typeof SHEETS): boolean {
  const [ready, setReady] = useState(false);
  useLayoutEffect(() => {
    let missing = SHEETS[which].length;
    const done = () => --missing || setReady(true);
    const links = SHEETS[which].map((href) => Object.assign(document.createElement("link"), { rel: "stylesheet", href, onload: done, onerror: done }));
    document.head.prepend(...links); // before the studio's own, which changes some of the game's rules
    return () => links.forEach((link) => link.remove());
  }, [which]);
  return ready;
}

const THEME = "admin:theme";
export type Theme = "light" | "dark";

/** Light or dark: as the computer has it, until somebody chooses. */
export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    const chosen = localStorage.getItem(THEME);
    return chosen === "light" || chosen === "dark" ? chosen : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  useLayoutEffect(() => {
    document.documentElement.dataset.bsTheme = theme;
    return () => void delete document.documentElement.dataset.bsTheme;
  }, [theme]);
  return [
    theme,
    (next) => {
      localStorage.setItem(THEME, next);
      setTheme(next);
    },
  ];
}
