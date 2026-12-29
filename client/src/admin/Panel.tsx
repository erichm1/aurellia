import { Fragment, lazy, type ReactNode, Suspense, useCallback, useEffect, useState } from "react";
import { logout, restoreSession, type Session } from "../net/api";
import { getMatrix, getReports } from "./api";
import { CharacterPage } from "./CharacterPage";
import { EconomyPage } from "./EconomyPage";
import { GuildsPage, MarketPage } from "./MarketPage";
import { Login } from "./Login";
import { isLog, Logs } from "./Logs";
import { Overview } from "./Overview";
import { Icon, Problem, Staff, useLoad, Waiting } from "./parts";
import { AccountPage, Players } from "./Players";
import { VictoriesPage } from "./VictoriesPage";
import { RankingPage } from "./RankingPage";
import { RatesPage } from "./RatesPage";
import { Reports } from "./Reports";
import { useSheets, useTheme } from "./sheets";
import { UpkeepPage } from "./UpkeepPage";

const Studio = lazy(() => import("../studio/Studio"));
const Wiki = lazy(() => import("./wiki/Wiki"));

const PAGES: Record<string, [name: string, permission: string, icon: string]> = {
  overview: ["Dashboard", "server.view", "speedometer2"],
  players: ["Players", "players.view", "people-fill"],
  ranking: ["Ranking", "players.view", "trophy-fill"],
  guilds: ["Guilds", "players.view", "shield-fill"],
  reports: ["Reports", "reports.handle", "flag-fill"],
  economy: ["Economy", "logs.view", "cash-coin"],
  market: ["Market", "logs.view", "shop"],
  rates: ["Rates and events", "server.view", "lightning-charge-fill"],
  victories: ["Boss fights", "server.view", "fire"],
  content: ["Content", "content.edit", "pencil-square"],
  wiki: ["Wiki", "wiki.read", "book-half"],
  logs: ["Logs", "logs.view", "journal-text"],
  upkeep: ["Maintenance", "server.manage", "tools"],
};
const MENU: [heading: string, pages: string[]][] = [
  ["", ["overview"]],
  ["Community", ["players", "ranking", "guilds", "reports"]],
  ["Economy", ["economy", "market"]],
  ["World", ["wiki", "rates", "victories", "content"]],
  ["System", ["logs", "upkeep"]],
];
/** Pages without an entry of their own in the menu. */
const PART_OF: Record<string, string> = { account: "players", character: "players" };

/** "#/logs/gold?character=5" */
function readAddress(): { page: string; rest?: string; path: string[]; filter: Record<string, string> } {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const [page, ...parts] = path.split("/");
  return { page, rest: parts[0], path: parts, filter: Object.fromEntries(new URLSearchParams(query)) };
}

/** Chooses the sheet first: the studio looks like the game, everything else like AdminLTE. */
export function Panel() {
  const [studio, setStudio] = useState(false);
  return <Sheeted key={String(studio)} studio={studio} onStudio={setStudio} />;
}

function Sheeted({ studio, onStudio }: { studio: boolean; onStudio: (open: boolean) => void }) {
  return useSheets(studio ? "studio" : "panel") ? <Entrance studio={studio} onStudio={onStudio} /> : null;
}

function Entrance({ studio, onStudio }: { studio: boolean; onStudio: (open: boolean) => void }) {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [error, setError] = useState("");
  useEffect(() => {
    restoreSession().then(setSession, (reason: Error) => setError(reason.message));
  }, []);
  useEffect(() => {
    if (session === null) onStudio(false); // the login belongs to the panel
  }, [session, onStudio]);
  if (error) {
    return (
      <main className="screen">
        <Problem text={error} />
      </main>
    );
  }
  if (session === undefined) return <main className="screen">Loading…</main>;
  if (!session) return <Login onLogin={setSession} />;
  if (!session.permissions.length) {
    return (
      <main className="screen">
        <p>This account has no staff role.</p>
        <p>
          <a href="/">Back to the game</a>
        </p>
      </main>
    );
  }
  return (
    <Pages
      session={session}
      studio={studio}
      onStudio={onStudio}
      onLogout={() =>
        logout().then(
          () => setSession(null),
          (reason: Error) => setError(reason.message),
        )
      }
    />
  );
}

function Pages({ session, studio, onStudio, onLogout }: { session: Session; studio: boolean; onStudio: (open: boolean) => void; onLogout: () => void }) {
  const [address, setAddress] = useState(readAddress);
  const [open, setOpen] = useState(0);
  const may = useCallback((permission: string) => session.permissions.includes(permission), [session]);
  useEffect(() => {
    const follow = () => {
      setAddress(readAddress());
      scrollTo(0, 0);
    };
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);
  const allowed = Object.keys(PAGES).filter((page) => may(PAGES[page][1]));
  const { rest, filter } = address;
  const wanted = PART_OF[address.page] ?? address.page;
  const menu = allowed.includes(wanted) ? wanted : allowed[0];
  const page = menu === wanted ? address.page : menu;
  const matrix = useLoad(async () => (may("players.view") ? getMatrix() : null), [may]);
  useEffect(() => {
    if (may("reports.handle"))
      getReports(false).then(
        (reports) => setOpen(reports.open),
        () => undefined,
      );
  }, [may, page]);

  const inStudio = page === "content";
  useEffect(() => onStudio(inStudio), [onStudio, inStudio]);
  if (inStudio !== studio) return null; // until the other sheet is there
  if (inStudio) {
    const others = allowed.filter((other) => other !== "content");
    return (
      <Suspense fallback={<main className="screen">Loading…</main>}>
        <Studio onClose={() => (others.length ? (location.hash = `#/${others[0]}`) : (location.href = "/"))} />
      </Suspense>
    );
  }
  if (!matrix.data && (matrix.error || may("players.view"))) return <main className="screen">{matrix.error ? <Problem text={matrix.error} /> : "Loading…"}</main>;
  const id = Number(rest);
  const shown: ReactNode =
    page === "overview" ? (
      <Overview />
    ) : page === "players" ? (
      <Players />
    ) : page === "account" ? (
      <AccountPage key={id} id={id} />
    ) : page === "character" ? (
      <CharacterPage key={id} id={id} />
    ) : page === "reports" ? (
      <Reports onCount={setOpen} />
    ) : page === "rates" ? (
      <RatesPage />
    ) : page === "upkeep" ? (
      <UpkeepPage />
    ) : page === "ranking" ? (
      <RankingPage />
    ) : page === "guilds" ? (
      <GuildsPage />
    ) : page === "market" ? (
      <MarketPage character={filter.character} />
    ) : page === "victories" ? (
      <VictoriesPage character={filter.character} />
    ) : page === "wiki" ? (
      <Suspense fallback={<Waiting error="" />}>
        <Wiki path={address.path} />
      </Suspense>
    ) : page === "logs" ? (
      <Logs kind={isLog(rest) ? rest : "staff"} filter={filter} />
    ) : (
      <EconomyPage />
    );
  return (
    <Staff.Provider value={{ matrix: matrix.data!, may }}>
      <Frame session={session} allowed={allowed} menu={menu} open={open} onLogout={onLogout}>
        {shown}
      </Frame>
    </Staff.Provider>
  );
}

interface FrameProps {
  session: Session;
  /** The pages this person may see, and the one they are on. */
  allowed: string[];
  menu: string;
  /** Reports that wait for somebody. */
  open: number;
  onLogout: () => void;
  children: ReactNode;
}

const WIDE = "(min-width: 992px)"; // where AdminLTE puts the menu beside the page
const BODY = ["layout-fixed", "sidebar-expand-lg", "sidebar-mini", "bg-body-tertiary"];

/** Menu, top bar and footer around every page. */
function Frame({ session, allowed, menu, open, onLogout, children }: FrameProps) {
  const [theme, setTheme] = useTheme();
  useEffect(() => {
    document.body.classList.add(...BODY);
    return () => document.body.classList.remove(...BODY, "sidebar-collapse", "sidebar-open");
  }, []);
  const close = () => document.body.classList.remove("sidebar-open");
  const toggle = () => document.body.classList.toggle(matchMedia(WIDE).matches ? "sidebar-collapse" : "sidebar-open");
  return (
    <div className="app-wrapper">
      <nav className="app-header navbar navbar-expand bg-body" aria-label="Top bar">
        <div className="container-fluid">
          <ul className="navbar-nav">
            <li className="nav-item">
              <button className="nav-link" onClick={toggle} aria-label="Show or hide the menu">
                <Icon name="list" />
              </button>
            </li>
            <li className="nav-item d-none d-md-block">
              <a className="nav-link" href="/">
                Back to the game
              </a>
            </li>
          </ul>
          <ul className="navbar-nav ms-auto align-items-center">
            {open > 0 && (
              <li className="nav-item">
                <a className="nav-link" href="#/reports" title="Open reports">
                  <Icon name="flag-fill" /> <span className="badge text-bg-danger">{open}</span>
                </a>
              </li>
            )}
            <li className="nav-item">
              <button
                className="nav-link"
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                aria-label={theme === "dark" ? "Light colors" : "Dark colors"}
                title={theme === "dark" ? "Light colors" : "Dark colors"}
              >
                <Icon name={theme === "dark" ? "sun-fill" : "moon-stars-fill"} />
              </button>
            </li>
            <li className="nav-item">
              <span className="nav-link">
                <Icon name="person-circle" /> {session.username}
              </span>
            </li>
            <li className="nav-item">
              <button className="nav-link" onClick={onLogout}>
                <Icon name="box-arrow-right" /> Log out
              </button>
            </li>
          </ul>
        </div>
      </nav>
      <aside className="app-sidebar bg-body-secondary shadow" data-bs-theme="dark">
        <div className="sidebar-brand">
          <a href={`#/${allowed[0]}`} className="brand-link" onClick={close}>
            <i className="bi bi-gem text-warning fs-4" aria-hidden />
            <span className="brand-text fw-light">
              <b>Aurellia</b> staff
            </span>
          </a>
        </div>
        <div className="sidebar-wrapper">
          <nav className="mt-2" aria-label="Pages">
            <ul className="nav sidebar-menu flex-column">
              {MENU.map(([heading, pages]) => {
                const mine = pages.filter((page) => allowed.includes(page));
                return (
                  mine.length > 0 && (
                    <Fragment key={heading}>
                      {heading && <li className="nav-header text-uppercase">{heading}</li>}
                      {mine.map((page) => (
                        <li key={page} className="nav-item">
                          <a href={`#/${page}`} className={`nav-link${page === menu ? " active" : ""}`} aria-current={page === menu ? "page" : undefined} onClick={close}>
                            <i className={`nav-icon bi bi-${PAGES[page][2]}`} aria-hidden />
                            <p>
                              {PAGES[page][0]}
                              {page === "reports" && open > 0 && <span className="nav-badge badge text-bg-danger">{open}</span>}
                            </p>
                          </a>
                        </li>
                      ))}
                    </Fragment>
                  )
                );
              })}
            </ul>
          </nav>
        </div>
      </aside>
      <div className="sidebar-overlay" onClick={close} />
      <main className="app-main">{children}</main>
    </div>
  );
}
