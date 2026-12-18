import { ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { LogOut, Scale, ShieldCheck } from "lucide-react";
import { useAuth } from "../lib/useAuth";

interface LayoutProps {
  children: ReactNode;
}

const publicNavItems = [
  { to: "/", label: "Overview" },
  { to: "/research", label: "Hybrid Search" },
  { to: "/assistant", label: "AI Assistant" },
  { to: "/constitution", label: "Constitution" },
  { to: "/legislation", label: "Acts & Codes" },
  { to: "/judgments", label: "Judgments" },
  { to: "/books", label: "Legal Books" },
  { to: "/library", label: "Corpus Library" },
  { to: "/offline", label: "Offline App" },
  { to: "/status", label: "System Readiness" },
  { to: "/privacy", label: "Privacy & DPDP" },
  { to: "/terms", label: "Legal Notice" },
];

export function Layout({ children }: LayoutProps) {
  const { user, isAdminPanelUser, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-gold-500 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-navy-950"
      >
        Skip to main content
      </a>

      <header className="border-b border-navy-700 bg-navy-900 text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <Link to="/" className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-gold-500/40 bg-navy-800 text-gold-400">
              <Scale className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <span className="block font-serif text-lg font-semibold tracking-tight text-white">
                BharatLaw AI
              </span>
              <span className="block text-xs text-slate-300">
                Indian Legal Intelligence · Online Edition
              </span>
            </div>
          </Link>

          <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-2">
            {publicNavItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-navy-800 text-gold-400 ring-1 ring-gold-500/40"
                      : "text-slate-200 hover:bg-navy-800 hover:text-white"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}

            {user ? (
              <>
                <NavLink
                  to="/cases"
                  className={({ isActive }) =>
                    `rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? "bg-navy-800 text-gold-400 ring-1 ring-gold-500/40"
                        : "text-slate-200 hover:bg-navy-800 hover:text-white"
                    }`
                  }
                >
                  My Cases
                </NavLink>
                <NavLink
                  to="/dashboard"
                  className={({ isActive }) =>
                    `rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? "bg-navy-800 text-gold-400 ring-1 ring-gold-500/40"
                        : "text-slate-200 hover:bg-navy-800 hover:text-white"
                    }`
                  }
                >
                  Workspace
                </NavLink>
                {isAdminPanelUser && (
                  <NavLink
                    to="/admin"
                    className={({ isActive }) =>
                      `rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? "bg-navy-800 text-gold-400 ring-1 ring-gold-500/40"
                          : "text-gold-300 hover:bg-navy-800 hover:text-gold-200"
                      }`
                    }
                  >
                    Admin Centre
                  </NavLink>
                )}
                <button
                  type="button"
                  onClick={() => void handleLogout()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-600 px-3 py-2 text-sm font-medium text-slate-100 hover:border-gold-400 hover:text-gold-400"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  Sign Out
                </button>
              </>
            ) : (
              <>
                <NavLink
                  to="/login"
                  className={({ isActive }) =>
                    `rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? "bg-navy-800 text-gold-400 ring-1 ring-gold-500/40"
                        : "text-slate-200 hover:bg-navy-800 hover:text-white"
                    }`
                  }
                >
                  Sign In
                </NavLink>
                <NavLink
                  to="/signup"
                  className="rounded-md bg-gold-500 px-3.5 py-2 text-sm font-semibold text-navy-950 transition hover:bg-gold-400"
                >
                  Register
                </NavLink>
              </>
            )}
          </nav>
        </div>
      </header>

      <div className="border-b border-amber-200 bg-gold-100/70 px-6 py-2 text-xs text-navy-900">
        <div className="mx-auto flex max-w-6xl items-center gap-2">
          <ShieldCheck className="h-4 w-4 shrink-0 text-navy-800" aria-hidden="true" />
          <span>
            Research &amp; decision-support tool only — not legal advice and no outcome guarantees.
            Online mode processes queries on operator-controlled servers (never external LLM APIs).
          </span>
        </div>
      </div>

      <main id="main-content" className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">
        {children}
      </main>

      <footer className="border-t border-slate-200 bg-white px-6 py-6 text-xs text-slate-600">
        <div className="mx-auto flex max-w-6xl flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <p>
            BharatLaw AI · Phase 13 Windows 11 Offline-Ready Edition · Self-Hosted Open-Weight Architecture
          </p>
          <div className="flex gap-4">
            <Link to="/status" className="hover:text-navy-900 hover:underline">
              Readiness
            </Link>
            <Link to="/privacy" className="hover:text-navy-900 hover:underline">
              Privacy &amp; Processing
            </Link>
            <Link to="/terms" className="hover:text-navy-900 hover:underline">
              Terms &amp; Disclaimers
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
