export type RouteId =
  | "dashboard"
  | "invoices"
  | "bills"
  | "payments"
  | "bank_rec"
  | "expenses"
  | "quotes"
  | "purchase_orders"
  | "fixed_assets"
  | "onboarding"
  | "contacts"
  | "payroll"
  | "pnl"
  | "balance_sheet"
  | "cash_flow"
  | "tax_summary"
  | "settings"
  | "users_roles"
  | "audit_log"
  | "integrations"
  | "backups";

export type NavItem = {
  id: RouteId;
  section: string;
  label: string;
  roles: ("owner" | "manager" | "staff" | "family")[];
  keywords?: string;
};

export const NAV_SECTIONS: { section: string; items: NavItem[] }[] = [
  {
    section: "Overview",
    items: [
      { id: "dashboard", section: "Overview", label: "Dashboard", roles: ["owner", "manager"], keywords: "home cash summary kpi" },
    ],
  },
  {
    section: "Money",
    items: [
      { id: "invoices", section: "Money", label: "Invoices", roles: ["owner", "manager", "family"], keywords: "sales receivables overdue" },
      { id: "bills", section: "Money", label: "Bills", roles: ["owner", "manager"], keywords: "payables supplier aba batch" },
      { id: "payments", section: "Money", label: "Payments", roles: ["owner", "manager"], keywords: "receipts refunds fees settlements" },
      { id: "bank_rec", section: "Money", label: "Bank Reconciliation", roles: ["owner", "manager"], keywords: "exceptions csv matching rules" },
      { id: "expenses", section: "Money", label: "Expenses", roles: ["owner", "manager"], keywords: "receipts spend categories" },
    ],
  },
  {
    section: "Operations",
    items: [
      { id: "quotes", section: "Operations", label: "Quotes", roles: ["owner", "manager"], keywords: "estimates signature convert" },
      { id: "purchase_orders", section: "Operations", label: "Purchase Orders", roles: ["owner", "manager"], keywords: "po procurement inventory" },
      { id: "fixed_assets", section: "Operations", label: "Fixed Assets", roles: ["owner", "manager"], keywords: "depreciation register" },
      { id: "onboarding", section: "Operations", label: "Setup Wizard", roles: ["owner", "manager"], keywords: "onboarding configuration checklist" },
    ],
  },
  {
    section: "People",
    items: [
      { id: "contacts", section: "People", label: "Contacts", roles: ["owner", "manager", "family"], keywords: "clients customers bookings loyalty" },
      { id: "payroll", section: "People", label: "Payroll", roles: ["owner", "manager", "staff"], keywords: "staff timesheets leave rates payslips" },
    ],
  },
  {
    section: "Reports",
    items: [
      { id: "pnl", section: "Reports", label: "Profit and Loss", roles: ["owner", "manager"], keywords: "income statement revenue margin" },
      { id: "balance_sheet", section: "Reports", label: "Balance Sheet", roles: ["owner", "manager"], keywords: "equity assets liabilities opening balances" },
      { id: "cash_flow", section: "Reports", label: "Cash Flow", roles: ["owner", "manager"], keywords: "forecast scenarios treasury" },
      { id: "tax_summary", section: "Reports", label: "Tax Summary", roles: ["owner", "manager"], keywords: "gst bas journals lock year end" },
    ],
  },
  {
    section: "Administration",
    items: [
      { id: "settings", section: "Administration", label: "Settings", roles: ["owner", "manager"], keywords: "presets entities abn currency" },
      { id: "users_roles", section: "Administration", label: "Users and Roles", roles: ["owner", "manager", "staff", "family"], keywords: "security passkeys mfa recovery" },
      { id: "audit_log", section: "Administration", label: "Audit Log", roles: ["owner", "manager"], keywords: "evidence trail history compliance" },
      { id: "integrations", section: "Administration", label: "Integrations", roles: ["owner", "manager"], keywords: "xero stripe smtp webhooks bank feeds" },
      { id: "backups", section: "Administration", label: "Backups", roles: ["owner"], keywords: "verify checksum export restore database" },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_SECTIONS.flatMap((s) => s.items);

export function allowedNavForRole(role: string): { section: string; items: NavItem[] }[] {
  const r = (role || "family") as NavItem["roles"][number];
  return NAV_SECTIONS.map((grp) => ({
    section: grp.section,
    items: grp.items.filter((item) => item.roles.includes(r)),
  })).filter((grp) => grp.items.length > 0);
}

export function findRouteMeta(id: string): NavItem {
  return ALL_NAV_ITEMS.find((i) => i.id === id) || ALL_NAV_ITEMS[0];
}
