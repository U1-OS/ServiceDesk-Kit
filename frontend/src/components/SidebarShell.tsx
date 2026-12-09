import React, { useEffect, useRef } from "react";
import {
  IconAsset,
  IconAudit,
  IconBackup,
  IconBank,
  IconBill,
  IconChevron,
  IconClose,
  IconContacts,
  IconDashboard,
  IconExpense,
  IconInvoice,
  IconMenu,
  IconMoon,
  IconPO,
  IconPayment,
  IconPayroll,
  IconPlug,
  IconPlus,
  IconQuote,
  IconReport,
  IconRocket,
  IconSearch,
  IconSettings,
  IconSidebar,
  IconSparkle,
  IconSun,
  IconTax,
  IconUsers,
} from "./Icons";
import { RouteId, allowedNavForRole, findRouteMeta } from "./nav";

const ROUTE_ICONS: Record<RouteId, React.ComponentType<{ size?: number }>> = {
  dashboard: IconDashboard,
  invoices: IconInvoice,
  bills: IconBill,
  payments: IconPayment,
  bank_rec: IconBank,
  expenses: IconExpense,
  quotes: IconQuote,
  purchase_orders: IconPO,
  fixed_assets: IconAsset,
  onboarding: IconRocket,
  contacts: IconContacts,
  payroll: IconPayroll,
  pnl: IconReport,
  balance_sheet: IconReport,
  cash_flow: IconReport,
  tax_summary: IconTax,
  settings: IconSettings,
  users_roles: IconUsers,
  audit_log: IconAudit,
  integrations: IconPlug,
  backups: IconBackup,
};

export function SidebarShell({
  businessName,
  role,
  userEmail,
  userName,
  isDemo,
  route,
  subTab,
  exceptionCount = 0,
  sidebarRail,
  onToggleRail,
  mobileOpen,
  onSetMobileOpen,
  dark,
  onToggleDark,
  reducedMotion,
  onToggleMotion,
  createOpen,
  onSetCreateOpen,
  userMenuOpen,
  onSetUserMenuOpen,
  onNavigate,
  onOpenPalette,
  onToggleCopilot,
  onOpenQuickModal,
  onSignOut,
  children,
}: {
  businessName: string;
  role: string;
  userEmail: string;
  userName: string;
  isDemo: boolean;
  route: RouteId;
  subTab?: string;
  exceptionCount?: number;
  sidebarRail: boolean;
  onToggleRail: () => void;
  mobileOpen: boolean;
  onSetMobileOpen: (open: boolean) => void;
  dark: boolean;
  onToggleDark: () => void;
  reducedMotion: boolean;
  onToggleMotion: () => void;
  createOpen: boolean;
  onSetCreateOpen: (open: boolean) => void;
  userMenuOpen: boolean;
  onSetUserMenuOpen: (open: boolean) => void;
  onNavigate: (r: RouteId, sub?: string) => void;
  onOpenPalette: () => void;
  onToggleCopilot: () => void;
  onOpenQuickModal: (kind: "invoice" | "bill" | "expense") => void;
  onSignOut: () => void;
  children: React.ReactNode;
}) {
  const navGroups = allowedNavForRole(role);
  const activeMeta = findRouteMeta(route);
  const canManage = role === "owner" || role === "manager";
  const navListRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onSetMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen, onSetMobileOpen]);

  function onSidebarKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const buttons = Array.from(navListRef.current?.querySelectorAll<HTMLButtonElement>("button.sd-sb-item") || []);
    if (buttons.length === 0) return;
    const idx = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (idx === -1) return;
    e.preventDefault();
    if (e.key === "ArrowDown") buttons[(idx + 1) % buttons.length].focus();
    else if (e.key === "ArrowUp") buttons[(idx - 1 + buttons.length) % buttons.length].focus();
    else if (e.key === "Home") buttons[0].focus();
    else if (e.key === "End") buttons[buttons.length - 1].focus();
  }

  return (
    <div className={`sd-shell ${sidebarRail ? "rail" : ""}`}>
      <a href="#sd-main-content" className="sd-skip">
        Skip to content
      </a>

      <div
        className={`sd-sb-backdrop ${mobileOpen ? "open" : ""}`}
        onClick={() => onSetMobileOpen(false)}
        aria-hidden="true"
      />

      <aside
        className={`sd-sidebar ${mobileOpen ? "mobile-open" : ""}`}
        aria-label="Primary Navigation"
      >
        <div className="sd-sb-brand">
          <button
            type="button"
            className="sd-sb-brand-btn"
            onClick={() => onNavigate(role === "staff" ? "payroll" : role === "family" ? "invoices" : "dashboard")}
            title={businessName}
          >
            <span className="sd-brand-mark" aria-hidden="true">
              {businessName.slice(0, 2).toUpperCase()}
            </span>
            <span className="sd-sb-brand-text truncate">
              <span className="sd-brand-title truncate">{businessName}</span>
              <span className="sd-brand-sub">Accounting OS</span>
            </span>
          </button>

          <button
            type="button"
            className="sd-sb-toggle"
            onClick={onToggleRail}
            aria-label={sidebarRail ? "Expand sidebar menu" : "Collapse sidebar to icon rail"}
            aria-expanded={!sidebarRail}
            title={sidebarRail ? "Expand sidebar" : "Collapse to rail"}
          >
            <IconSidebar size={16} />
          </button>

          {mobileOpen && (
            <button
              type="button"
              className="sd-sb-toggle"
              onClick={() => onSetMobileOpen(false)}
              aria-label="Close navigation drawer"
            >
              <IconClose size={16} />
            </button>
          )}
        </div>

        <nav
          ref={navListRef}
          className="sd-sb-scroll"
          aria-label="Workspace Sections"
          onKeyDown={onSidebarKeyDown}
        >
          {navGroups.map((grp) => (
            <div key={grp.section} className="sd-sb-group">
              <div className="sd-sb-group-label">{grp.section}</div>
              {grp.items.map((item) => {
                const Icon = ROUTE_ICONS[item.id];
                const isActive = route === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-route={item.id}
                    className={`sd-sb-item ${isActive ? "active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    title={sidebarRail ? item.label : undefined}
                    onClick={() => {
                      onNavigate(item.id);
                      onSetMobileOpen(false);
                    }}
                  >
                    <Icon size={17} />
                    <span className="sd-sb-item-label truncate">{item.label}</span>
                    {item.id === "bank_rec" && exceptionCount > 0 && (
                      <span className="sd-sb-item-badge" aria-label={`${exceptionCount} exceptions`}>
                        {exceptionCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sd-sb-footer">
          <div className="sd-sb-footer-copy">
            <div>Signed in as {role}</div>
            <div className="mono" style={{ fontSize: 10.5, opacity: 0.85 }}>{userEmail}</div>
          </div>
          <a
            href="/classic"
            style={{ color: "#7dd3fc", fontSize: 11.5, fontWeight: 600 }}
            title="Switch to classic ServiceDesk portal"
          >
            {sidebarRail ? "Classic" : "Classic UI"}
          </a>
        </div>
      </aside>

      <div className="sd-workspace">
        <header className="sd-topbar">
          <div className="sd-top-left">
            <button
              type="button"
              className="sd-mobile-menu-btn"
              onClick={() => onSetMobileOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileOpen}
            >
              <IconMenu size={18} />
            </button>
            <nav className="sd-breadcrumbs" aria-label="Breadcrumb">
              <span>{activeMeta.section}</span>
              <IconChevron size={13} />
              <strong>{activeMeta.label}</strong>
              {subTab && (
                <>
                  <IconChevron size={13} />
                  <span style={{ textTransform: "capitalize" }}>{subTab}</span>
                </>
              )}
            </nav>
          </div>

          <div className="sd-top-right">
            <span
              className={`sd-mode-pill ${isDemo ? "demo" : "live"}`}
              title={isDemo ? "Fictional demo dataset active" : "Connected live workspace database"}
            >
              {isDemo ? "Demo" : "Live"}<span className="sd-hide-xs">{isDemo ? " Workspace" : " Production"}</span>
            </span>

            {canManage && (
              <div className="sd-menu-wrap">
                <button
                  type="button"
                  className="sd-btn primary sm"
                  aria-label="Create record"
                  aria-haspopup="menu"
                  aria-expanded={createOpen}
                  onClick={() => {
                    onSetCreateOpen(!createOpen);
                    onSetUserMenuOpen(false);
                  }}
                >
                  <IconPlus size={14} /> <span className="sd-hide-xs">Create</span>
                </button>
                {createOpen && (
                  <div className="sd-menu" role="menu">
                    <button type="button" role="menuitem" onClick={() => onOpenQuickModal("invoice")}>
                      New Sales Invoice
                    </button>
                    <button type="button" role="menuitem" onClick={() => onOpenQuickModal("bill")}>
                      New Supplier Bill
                    </button>
                    <button type="button" role="menuitem" onClick={() => onOpenQuickModal("expense")}>
                      Record Expense
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        onSetCreateOpen(false);
                        onNavigate("quotes");
                      }}
                    >
                      New Quote
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        onSetCreateOpen(false);
                        onNavigate("purchase_orders");
                      }}
                    >
                      New Purchase Order
                    </button>
                  </div>
                )}
              </div>
            )}

            {canManage && (
              <button
                type="button"
                className="sd-btn sm"
                onClick={onOpenPalette}
                title="Search ledger or jump (⌘K)"
                aria-label="Search ledger or jump to page"
              >
                <IconSearch size={14} /> <span className="mono sd-hide-xs" style={{ fontSize: 11 }}>⌘K</span>
              </button>
            )}

            {canManage && (
              <button
                type="button"
                className="sd-btn sm"
                onClick={onToggleCopilot}
                aria-label="Evidence-Based AI Copilot"
                title="Evidence-Based AI Copilot"
              >
                <IconSparkle size={14} /> <span className="sd-hide-xs">Copilot</span>
              </button>
            )}

            <button
              type="button"
              className="sd-btn icon sm"
              onClick={onToggleDark}
              aria-label={dark ? "Switch to Light Mode" : "Switch to Dark Mode"}
              title={dark ? "Light Mode" : "Dark Mode"}
            >
              {dark ? <IconSun size={15} /> : <IconMoon size={15} />}
            </button>

            <div className="sd-menu-wrap">
              <button
                type="button"
                className="sd-btn sm"
                aria-label={`Account menu (${userName || userEmail || "Account"})`}
                aria-haspopup="menu"
                aria-expanded={userMenuOpen}
                onClick={() => {
                  onSetUserMenuOpen(!userMenuOpen);
                  onSetCreateOpen(false);
                }}
              >
                <span className="sd-hide-xs truncate" style={{ maxWidth: 110 }}>
                  {userName || userEmail || "Account"}
                </span>
                <span style={{ display: "inline" }}>
                  <IconUsers size={14} />
                </span>
              </button>
              {userMenuOpen && (
                <div className="sd-menu" role="menu">
                  <div style={{ padding: "8px 10px", borderBottom: "1px solid var(--line)", marginBottom: 4 }}>
                    <strong style={{ display: "block", fontSize: 13 }}>{userName || "User"}</strong>
                    <span style={{ fontSize: 11.5, color: "var(--muted)" }}>{userEmail} ({role})</span>
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      onSetUserMenuOpen(false);
                      onNavigate("users_roles");
                    }}
                  >
                    Security, Passkeys &amp; 2FA
                  </button>
                  <button type="button" role="menuitem" onClick={onToggleMotion}>
                    Motion: {reducedMotion ? "Reduced (On)" : "Standard"}
                  </button>
                  <button type="button" role="menuitem" onClick={() => { window.location.href = "/classic"; }}>
                    Switch to Legacy Portal (/classic)
                  </button>
                  <button type="button" role="menuitem" onClick={onSignOut}>
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main id="sd-main-content" className="sd-main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
