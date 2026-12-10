import {
  Activity, ChartCandlestick, ChartNoAxesCombined, ChevronDown, Clock3, Database,
  Globe2, LayoutDashboard, ListFilter, Monitor, Moon, PanelLeftClose, PanelLeftOpen, Sun,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useOutletContext, useSearchParams } from "react-router-dom";
import { GlobalSearch } from "@/components/global-search";
import { useTheme } from "@/components/theme-provider";
import { Button } from "@/components/ui/button";
import { Hint } from "@/components/ui/tooltip";
import { useOverview } from "@/hooks/use-research";
import type { Theme } from "@/hooks/theme";
import type { ExchangeFilter } from "@/types/api";
import { localTime, session } from "@/utils/market";

const navigation = [
  { to: "/", title: "Market Overview", icon: LayoutDashboard },
  { to: "/markets", title: "Market Explorer", icon: ListFilter },
  { to: "/stocks", title: "Stock Analysis", icon: ChartCandlestick },
  { to: "/sentiment", title: "Sentiment Intelligence", icon: Activity },
  { to: "/forecasts", title: "Price Forecasts", icon: ChartNoAxesCombined },
  { to: "/models", title: "Model Performance", icon: Globe2 },
  { to: "/sources", title: "Data Sources", icon: Database },
];

function ThemeControl() {
  const { preference, setPreference } = useTheme();
  const Icon = preference === "light" ? Sun : preference === "dark" ? Moon : Monitor;
  return (
    <label className="select-control">
      <Icon size={16} aria-hidden="true" />
      <select aria-label="Theme" value={preference} onChange={(event) => setPreference(event.target.value as Theme)}>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
        <option value="system">System</option>
      </select>
      <ChevronDown size={13} className="select-chevron" aria-hidden="true" />
    </label>
  );
}

function Freshness({ exchange }: { exchange: ExchangeFilter }) {
  const overview = useOverview(exchange);
  const records = overview.data?.freshness ?? [];
  const dates = records.flatMap(({ latest_session }) => latest_session ? [latest_session] : []);
  const latest = dates.sort().at(-1);
  return (
    <details className="freshness">
      <summary aria-label="Saved data freshness">
        <Clock3 size={16} aria-hidden="true" />
        <span><small>Latest saved session</small><strong>{overview.isPending ? "Loading…" : session(latest)}</strong></span>
        <ChevronDown size={13} aria-hidden="true" />
      </summary>
      <div className="freshness-popover">
        {records.length ? records.map((record) => (
          <div key={record.exchange}>
            <strong>{record.exchange}</strong>
            <span>{record.latest_scheduled_close_at
              ? localTime(record.latest_scheduled_close_at, record.timezone)
              : session(record.latest_session)}</span>
            <small>{record.timezone}</small>
            <small>Retrieved {record.retrieved_at_utc ? `${localTime(record.retrieved_at_utc, "UTC")} UTC` : "unavailable"}</small>
          </div>
        )) : <p>{overview.isPending ? "Loading saved session times…" : "Saved session times are unavailable."}</p>}
        {overview.isError && <Button size="compact" onClick={() => void overview.refetch()}>Retry</Button>}
      </div>
    </details>
  );
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(() => matchMedia("(max-width: 760px)").matches);
  const [params, setParams] = useSearchParams();
  const { pathname } = useLocation();
  const filterable = ["/", "/markets", "/sentiment", "/forecasts"].includes(pathname);
  const requested = params.get("exchange");
  const exchange: ExchangeFilter = requested === "HKEX" || requested === "KRX" ? requested : "all";
  const currentExchange = filterable ? exchange : "all";
  const Toggle = collapsed ? PanelLeftOpen : PanelLeftClose;

  useEffect(() => {
    const narrow = matchMedia("(max-width: 760px)");
    const collapseOnMobile = (event: MediaQueryListEvent) => {
      if (event.matches) setCollapsed(true);
    };
    narrow.addEventListener("change", collapseOnMobile);
    return () => narrow.removeEventListener("change", collapseOnMobile);
  }, []);

  return (
    <div className={`app-shell${collapsed ? " sidebar-collapsed" : ""}`}>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <aside className="sidebar" aria-label="Workspace">
        <div className="brand">
          <NavLink className="brand-link" to="/" aria-label="HengSeng Intelligence home">
            <span className="brand-icon"><ChartNoAxesCombined size={21} aria-hidden="true" /></span>
            <span className="brand-copy">HengSeng <strong>Intelligence</strong></span>
          </NavLink>
        </div>
        <nav aria-label="Main navigation" className="navigation">
          {navigation.map(({ to, title, icon: Icon }) => (
            <Hint key={to} text={title}>
              <NavLink end={to === "/"} className="nav-link" to={["/", "/markets", "/sentiment", "/forecasts"].includes(to) && exchange !== "all"
                ? `${to}?exchange=${exchange}` : to} aria-label={title}
                onClick={() => { if (matchMedia("(max-width: 760px)").matches) setCollapsed(true); }}>
                <Icon size={17} strokeWidth={1.8} aria-hidden="true" /><span>{title}</span>
              </NavLink>
            </Hint>
          ))}
        </nav>
        <div className="sidebar-footer">
          <Hint text={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
            <Button variant="ghost" size="icon" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!collapsed} onClick={() => setCollapsed((value) => !value)}>
              <Toggle size={18} aria-hidden="true" />
            </Button>
          </Hint>
          <span>Local research workspace</span>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <GlobalSearch />
          <div className="top-controls">
            <label className="select-control exchange-control">
              <Globe2 size={16} aria-hidden="true" />
              <select aria-label="Exchange" value={currentExchange} disabled={!filterable}
                onChange={(event) => {
                  const value = event.target.value;
                  setParams((current) => {
                    const next = new URLSearchParams(current);
                    if (value === "all") next.delete("exchange");
                    else next.set("exchange", value);
                    return next;
                  });
                }}>
                <option value="all">All Exchanges</option>
                <option value="HKEX">HKEX</option>
                <option value="KRX">KRX</option>
              </select>
              <ChevronDown size={13} className="select-chevron" aria-hidden="true" />
            </label>
            <ThemeControl />
            <Freshness exchange={currentExchange} />
          </div>
        </header>
        <main id="main-content" tabIndex={-1}><Outlet context={{ exchange }} /></main>
      </div>
    </div>
  );
}

export function useExchange() {
  return useOutletContext<{ exchange: ExchangeFilter }>().exchange;
}
