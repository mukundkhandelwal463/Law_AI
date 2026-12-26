import { ReactNode, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowDown,
  ArrowUp,
  Check,
  FolderLock,
  Globe,
  Laptop,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Scale,
  Search,
  Shield,
  ShieldCheck,
  SquarePen,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import {
  deleteChatSession,
  fetchChatSessions,
  fetchMyCases,
  renameChatSession,
} from "../lib/api";
import { useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../lib/useAuth";

interface LayoutProps {
  children: ReactNode;
}

const primaryNav = [
  { to: "/assistant", label: "New chat", icon: SquarePen },
  { to: "/research", label: "Search", icon: Search },
  { to: "/library", label: "Library", icon: Library },
];

const systemNav = [
  { to: "/website", label: "Website & Online", icon: Globe },
  { to: "/offline", label: "Offline App", icon: Laptop },
  { to: "/status", label: "System Readiness", icon: Activity },
  { to: "/privacy", label: "Privacy & DPDP", icon: Shield },
  { to: "/terms", label: "Legal Notice", icon: Scale },
];

function getInitials(name: string): string {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function Layout({ children }: LayoutProps) {
  const { user, isAdminPanelUser, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [editingChatId, setEditingChatId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [chatOrder, setChatOrder] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = window.localStorage.getItem("bharatlaw_chat_order");
      return raw ? (JSON.parse(raw) as string[]) : [];
    } catch {
      return [];
    }
  });
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    if (typeof window !== "undefined") {
      return window.localStorage.getItem("bharatlaw_theme") === "light" ? "light" : "dark";
    }
    return "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("bharatlaw_theme", theme);
    }
  }, [theme]);

  const casesQuery = useQuery({
    queryKey: ["sidebarCases", user?.id],
    queryFn: () => fetchMyCases(1, 5),
    enabled: Boolean(user),
    retry: false,
  });

  const chatsQuery = useQuery({
    queryKey: ["sidebarChats", user?.id],
    queryFn: () => fetchChatSessions(1, 20),
    enabled: Boolean(user),
    retry: false,
  });

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  function saveOrder(nextOrder: string[]) {
    setChatOrder(nextOrder);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("bharatlaw_chat_order", JSON.stringify(nextOrder));
    }
  }

  const orderedChats = (() => {
    const raw = chatsQuery.data?.items ?? [];
    if (chatOrder.length === 0) return raw;
    const rank = new Map(chatOrder.map((id, idx) => [id, idx]));
    return [...raw].sort((a, b) => (rank.get(a.id) ?? 9999) - (rank.get(b.id) ?? 9999));
  })();

  function moveChat(id: string, dir: -1 | 1) {
    const ids = orderedChats.map((c) => c.id);
    const idx = ids.indexOf(id);
    const target = idx + dir;
    if (idx === -1 || target < 0 || target >= ids.length) return;
    [ids[idx], ids[target]] = [ids[target], ids[idx]];
    saveOrder(ids);
  }

  async function commitRename(id: string) {
    const clean = editingTitle.trim();
    setEditingChatId(null);
    if (!clean) return;
    await renameChatSession(id, clean);
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["sidebarChats"] }),
      queryClient.invalidateQueries({ queryKey: ["chatSessions"] }),
    ]);
  }

  async function handleDeleteChat(id: string) {
    await deleteChatSession(id);
    saveOrder(chatOrder.filter((x) => x !== id));
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["sidebarChats"] }),
      queryClient.invalidateQueries({ queryKey: ["chatSessions"] }),
    ]);
  }

  function renderSidebarContent(isMobile = false) {
    return (
      <div className="flex h-full flex-col">
        {/* Sidebar Top Header */}
        <div className="flex items-center justify-between px-3 py-3">
          <Link
            to="/"
            onClick={() => setMobileDrawerOpen(false)}
            className="flex items-center gap-2.5 rounded-lg px-1.5 py-1 transition hover:bg-[var(--bg-surface-hover)]"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-gold-500/40 bg-[#222] text-gold-400">
              <Scale className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="font-serif text-sm font-semibold tracking-tight text-[var(--text-primary)]">
              BharatLaw AI
            </span>
          </Link>
          {isMobile ? (
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileDrawerOpen(false)}
              className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="button"
              aria-label="Collapse sidebar"
              onClick={() => setSidebarOpen(false)}
              className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        {/* Scrollable Sidebar Body */}
        <nav
          aria-label="Primary navigation"
          className="flex-1 space-y-5 overflow-y-auto px-2.5 pb-4"
        >
          <div className="space-y-0.5">
            {primaryNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileDrawerOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                        : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                </NavLink>
              );
            })}
          </div>

          {/* Authenticated Workspaces / Cases */}
          {user && (
            <div className="space-y-1">
              <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Workspaces
              </p>
              <NavLink
                to="/cases"
                onClick={() => setMobileDrawerOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                    isActive
                      ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                  }`
                }
              >
                <FolderLock className="h-4 w-4 shrink-0 text-gold-400" aria-hidden="true" />
                <span>My Cases</span>
              </NavLink>
              <NavLink
                to="/dashboard"
                onClick={() => setMobileDrawerOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                    isActive
                      ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                  }`
                }
              >
                <LayoutDashboard className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Account &amp; DPDP</span>
              </NavLink>
              {isAdminPanelUser && (
                <NavLink
                  to="/admin"
                  onClick={() => setMobileDrawerOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-[var(--bg-surface)] text-gold-300"
                        : "text-gold-400/90 hover:bg-[var(--bg-surface-hover)] hover:text-gold-300"
                    }`
                  }
                >
                  <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Admin Centre</span>
                </NavLink>
              )}

              {casesQuery.data && casesQuery.data.items.length > 0 && (
                <div className="mt-2 space-y-0.5 pl-2">
                  {casesQuery.data.items.map((c) => (
                    <Link
                      key={c.id}
                      to={`/cases/${c.id}`}
                      onClick={() => setMobileDrawerOpen(false)}
                      className="block truncate rounded-md px-2.5 py-1.5 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                    >
                      {c.title}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Recent AI Consultations (Rename, Move Up/Down, Delete) */}
          {user && orderedChats.length > 0 && (
            <div className="space-y-1">
              <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Recents
              </p>
              <div className="space-y-0.5">
                {orderedChats.map((sess, idx) => (
                  <div
                    key={sess.id}
                    className="group flex items-center justify-between gap-1 rounded-md px-2 py-1 hover:bg-[var(--bg-surface-hover)]"
                  >
                    {editingChatId === sess.id ? (
                      <div className="flex flex-1 items-center gap-1">
                        <input
                          autoFocus
                          aria-label="Rename chat"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") void commitRename(sess.id);
                            if (e.key === "Escape") setEditingChatId(null);
                          }}
                          className="min-w-0 flex-1 rounded border border-gold-500/50 bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px] text-[var(--text-primary)] focus:outline-none"
                        />
                        <button
                          type="button"
                          aria-label="Save chat name"
                          onClick={() => void commitRename(sess.id)}
                          className="p-0.5 text-emerald-400 hover:text-emerald-300"
                        >
                          <Check className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                    ) : (
                      <>
                        <Link
                          to={`/assistant?session=${sess.id}`}
                          onClick={() => setMobileDrawerOpen(false)}
                          className="min-w-0 flex-1 truncate text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]"
                        >
                          {sess.title}
                        </Link>
                        <div className="hidden shrink-0 items-center gap-0.5 group-hover:flex group-focus-within:flex">
                          <button
                            type="button"
                            aria-label="Move chat up"
                            disabled={idx === 0}
                            onClick={() => moveChat(sess.id, -1)}
                            className="rounded p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-30"
                          >
                            <ArrowUp className="h-3 w-3" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            aria-label="Move chat down"
                            disabled={idx === orderedChats.length - 1}
                            onClick={() => moveChat(sess.id, 1)}
                            className="rounded p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-30"
                          >
                            <ArrowDown className="h-3 w-3" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            aria-label="Rename chat"
                            onClick={() => {
                              setEditingChatId(sess.id);
                              setEditingTitle(sess.title);
                            }}
                            className="rounded p-0.5 text-[var(--text-muted)] hover:text-gold-300"
                          >
                            <Pencil className="h-3 w-3" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            aria-label="Delete chat"
                            onClick={() => void handleDeleteChat(sess.id)}
                            className="rounded p-0.5 text-[var(--text-muted)] hover:text-rose-400"
                          >
                            <Trash2 className="h-3 w-3" aria-hidden="true" />
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Offline & Platform Info */}
          <div className="space-y-0.5">
            <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              System
            </p>
            {systemNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileDrawerOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                        : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                    }`
                  }
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                </NavLink>
              );
            })}
          </div>
        </nav>

        {/* Bottom Pinned Profile & Theme Bar */}
        <div className="border-t border-[var(--border-subtle)] p-2.5">
          <div className="mb-2 flex items-center justify-between px-1">
            <span className="text-[10px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Appearance
            </span>
            <button
              type="button"
              onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? (
                <>
                  <Sun className="h-3 w-3 text-gold-400" aria-hidden="true" />
                  Light
                </>
              ) : (
                <>
                  <Moon className="h-3 w-3" aria-hidden="true" />
                  Dark
                </>
              )}
            </button>
          </div>

          {user ? (
            <div className="flex items-center justify-between gap-2 rounded-lg px-1.5 py-1.5 hover:bg-[var(--bg-surface-hover)]">
              <Link
                to="/dashboard"
                onClick={() => setMobileDrawerOpen(false)}
                className="flex min-w-0 items-center gap-2.5"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-900 text-[11px] font-semibold text-emerald-100">
                  {getInitials(user.full_name)}
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-xs font-medium text-[var(--text-primary)]">
                    {user.full_name}
                  </span>
                  <span className="block truncate text-[10px] capitalize text-[var(--text-muted)]">
                    {user.role}
                  </span>
                </span>
              </Link>
              <button
                type="button"
                aria-label="Sign out"
                onClick={() => void handleLogout()}
                className="rounded-md p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Link
                to="/login"
                onClick={() => setMobileDrawerOpen(false)}
                className="rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-center text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
              >
                Sign In
              </Link>
              <Link
                to="/signup"
                onClick={() => setMobileDrawerOpen(false)}
                className="rounded-lg bg-gold-500 px-3 py-1.5 text-center text-xs font-semibold text-navy-950 hover:bg-gold-400"
              >
                Register
              </Link>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-gold-500 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-navy-950"
      >
        Skip to main content
      </a>

      {/* Desktop Collapsible Sidebar */}
      {sidebarOpen && (
        <aside className="hidden w-64 shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)] lg:sticky lg:top-0 lg:block lg:h-screen">
          {renderSidebarContent(false)}
        </aside>
      )}

      {/* Mobile Drawer Overlay */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <button
            type="button"
            aria-label="Close drawer backdrop"
            className="fixed inset-0 bg-black/60"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <aside className="relative z-10 w-64 max-w-[82vw] border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)]">
            {renderSidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Minimal Codex/ChatGPT Top Bar */}
        <header className="sticky top-0 z-20 flex h-12 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]/90 px-4 backdrop-blur">
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileDrawerOpen(true)}
              className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] lg:hidden"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            {!sidebarOpen && (
              <button
                type="button"
                aria-label="Expand sidebar"
                onClick={() => setSidebarOpen(true)}
                className="hidden rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] lg:inline-flex"
              >
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
            <span className="truncate text-xs font-medium text-[var(--text-secondary)]">
              BharatLaw AI <span className="text-[var(--text-muted)]">· Self-Hosted Legal Research</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/offline"
              className="hidden items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition hover:text-[var(--text-primary)] sm:inline-flex"
            >
              <Laptop className="h-3 w-3 text-emerald-400" aria-hidden="true" />
              Offline App
            </Link>
            <Link
              to="/assistant"
              state={{ resetChat: Date.now() }}
              className="inline-flex items-center gap-1.5 rounded-full bg-[var(--bg-surface)] px-3 py-1 text-[11px] font-medium text-[var(--text-primary)] ring-1 ring-[var(--border-subtle)] transition hover:bg-[var(--bg-surface-hover)]"
            >
              <SquarePen className="h-3 w-3 text-gold-400" aria-hidden="true" />
              New chat
            </Link>
          </div>
        </header>

        <main
          id="main-content"
          className="bharat-content w-full flex-1 px-[5%] py-5"
        >
          {children}
        </main>

        <footer className="border-t border-[var(--border-subtle)] px-6 py-4 text-[11px] text-[var(--text-muted)]">
          <div className="mx-auto flex max-w-5xl flex-col justify-between gap-2 sm:flex-row sm:items-center">
            <p className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-gold-500/80" aria-hidden="true" />
              Research aid only — not legal advice · Self-hosted open-weight models · No external LLM APIs
            </p>
            <div className="flex gap-4">
              <Link to="/website" className="hover:text-[var(--text-primary)]">
                Website
              </Link>
              <Link to="/status" className="hover:text-[var(--text-primary)]">
                Readiness
              </Link>
              <Link to="/privacy" className="hover:text-[var(--text-primary)]">
                Privacy &amp; DPDP
              </Link>
              <Link to="/terms" className="hover:text-[var(--text-primary)]">
                Legal Notice
              </Link>
            </div>
          </div>
        </footer>
      </div>
    </div>
  );
}
