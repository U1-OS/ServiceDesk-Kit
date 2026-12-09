import React from "react";

type IconProps = { size?: number; className?: string };

const Svg = ({
  size = 16,
  className,
  children,
}: {
  size?: number;
  className?: string;
  children: React.ReactNode;
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
    {children}
  </svg>
);

export const IconPlus = (p: IconProps) => (
  <Svg {...p}>
    <path d="M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6V5z" />
  </Svg>
);

export const IconSearch = (p: IconProps) => (
  <Svg {...p}>
    <path d="M10.5 3a7.5 7.5 0 1 1 4.65 13.38l4.23 4.24-1.41 1.41-4.24-4.23A7.5 7.5 0 0 1 10.5 3zm0 2a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11z" />
  </Svg>
);

export const IconSparkle = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4L12 2z" />
  </Svg>
);

export const IconMoon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12.3 3a9 9 0 1 0 8.7 11.4A7 7 0 0 1 12.3 3z" />
  </Svg>
);

export const IconSun = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="5" />
    <path d="M11 1h2v3h-2V1zm0 19h2v3h-2v-3zM1 11h3v2H1v-2zm19 0h3v2h-3v-2zM4.2 5.6l1.4-1.4 2.1 2.1-1.4 1.4-2.1-2.1zm12.1 12.1l1.4-1.4 2.1 2.1-1.4 1.4-2.1-2.1zM18.4 4.2l1.4 1.4-2.1 2.1-1.4-1.4 2.1-2.1zM6.3 16.3l1.4 1.4-2.1 2.1-1.4-1.4 2.1-2.1z" />
  </Svg>
);

export const IconClose = (p: IconProps) => (
  <Svg {...p}>
    <path d="M18.3 5.71L12 12l6.3 6.29-1.42 1.42L10.59 13.4 4.29 19.71 2.88 18.29 9.17 12 2.88 5.71 4.29 4.29l6.3 6.3 6.29-6.3 1.42 1.42z" />
  </Svg>
);

export const IconMenu = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z" />
  </Svg>
);

export const IconSidebar = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm5 2v12h11V6H9zm-5 0v12h3V6H4z" />
  </Svg>
);

export const IconAlert = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2L1 21h22L12 2zm1 15h-2v-2h2v2zm0-4h-2v-4h2v4z" />
  </Svg>
);

export const IconRefresh = (p: IconProps) => (
  <Svg {...p}>
    <path d="M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.45 11h-2.14A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z" />
  </Svg>
);

export const IconCheck = (p: IconProps) => (
  <Svg {...p}>
    <path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z" />
  </Svg>
);

export const IconShield = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2L4 5v6.09c0 5.05 3.41 9.76 8 10.91 4.59-1.15 8-5.86 8-10.91V5l-8-3zm-1 14l-3.5-3.5 1.41-1.41L11 13.17l4.59-4.58L17 10l-6 6z" />
  </Svg>
);

export const IconTimeline = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm5 1v2h11V6H9zm-5 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm5 1v2h11v-2H9zm-5 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm5 1v2h11v-2H9z" />
  </Svg>
);

export const IconKey = (p: IconProps) => (
  <Svg {...p}>
    <path d="M7.5 14A4.5 4.5 0 1 1 11.7 8H21v3h-2v3h-3v-3h-4.3A4.5 4.5 0 0 1 7.5 14zm0-6a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z" />
  </Svg>
);

export const IconDashboard = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 3h8v10H3V3zm10 0h8v6h-8V3zm0 8h8v10h-8V11zM3 15h8v6H3v-6z" />
  </Svg>
);

export const IconInvoice = (p: IconProps) => (
  <Svg {...p}>
    <path d="M5 2h10l4 4v16H5V2zm9 1.5V7h3.5L14 3.5zM8 10h8v2H8v-2zm0 4h8v2H8v-2zm0 4h5v2H8v-2z" />
  </Svg>
);

export const IconBill = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 2h16v20l-2-1.5L16 22l-2-1.5L12 22l-2-1.5L8 22l-2-1.5L4 22V2zm4 5v2h8V7H8zm0 4v2h8v-2H8zm0 4v2h5v-2H8z" />
  </Svg>
);

export const IconPayment = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 5h18a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zm0 4v2h18V9H3zm0 4v4h6v-2H5v-2H3z" />
  </Svg>
);

export const IconBank = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2L2 7v2h20V7L12 2zM4 11v7h2v-7H4zm5 0v7h2v-7H9zm4 0v7h2v-7h-2zm5 0v7h2v-7h-2zM2 20v2h20v-2H2z" />
  </Svg>
);

export const IconExpense = (p: IconProps) => (
  <Svg {...p}>
    <path d="M19 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2zm-2 10H7v-2h10v2zm-4 4H7v-2h6v2zm4-8H7V7h10v2z" />
  </Svg>
);

export const IconQuote = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 3h16v18l-5-3-5 3-6-3.6V3zm4 4v2h8V7H8zm0 4v2h6v-2H8z" />
  </Svg>
);

export const IconPO = (p: IconProps) => (
  <Svg {...p}>
    <path d="M7 4V2h10v2h3v18H4V4h3zm2 0v2h6V4H9zm-1 6v2h8v-2H8zm0 4v2h8v-2H8z" />
  </Svg>
);

export const IconAsset = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2l9 4.5v11L12 22l-9-4.5v-11L12 2zm0 2.24L5.74 7.37 12 10.5l6.26-3.13L12 4.24zM5 9.24v7.02l6 3v-7.02l-6-3zm8 3v7.02l6-3V9.24l-6 3z" />
  </Svg>
);

export const IconContacts = (p: IconProps) => (
  <Svg {...p}>
    <path d="M9 11a4 4 0 1 1 0-8 4 4 0 0 1 0 8zm0 2c3.87 0 7 2.01 7 4.5V20H2v-2.5C2 15.01 5.13 13 9 13zm7.5-9a3 3 0 1 1 0 6 3 3 0 0 1 0-6zm1 8c2.67 0 4.5 1.38 4.5 3.5V20h-4v-2.5c0-1.45-.58-2.75-1.53-3.71.33-.05.68-.08 1.03-.08z" />
  </Svg>
);

export const IconPayroll = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 10.41l4.29 2.48-1 1.73L11 13.5V7h2v5.41z" />
  </Svg>
);

export const IconReport = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 20h16v2H4v-2zM6 12h3v6H6v-6zm5-5h3v11h-3V7zm5 3h3v8h-3v-8z" />
  </Svg>
);

export const IconTax = (p: IconProps) => (
  <Svg {...p}>
    <path d="M6 2h12a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm2 5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm8 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM8.7 16.7l8-8-1.4-1.4-8 8 1.4 1.4z" />
  </Svg>
);

export const IconSettings = (p: IconProps) => (
  <Svg {...p}>
    <path d="M19.14 12.94a7.9 7.9 0 0 0 .06-.94c0-.32-.02-.63-.06-.94l2.03-1.58a.5.5 0 0 0 .12-.63l-1.92-3.32a.5.5 0 0 0-.6-.22l-2.39.96a7.2 7.2 0 0 0-1.63-.94l-.36-2.54a.48.48 0 0 0-.48-.41h-3.84a.48.48 0 0 0-.48.41l-.36 2.54c-.59.23-1.13.55-1.63.94l-2.39-.96a.5.5 0 0 0-.6.22L2.7 8.85a.5.5 0 0 0 .12.63l2.03 1.58a7.9 7.9 0 0 0-.06.94c0 .32.02.63.06.94l-2.03 1.58a.5.5 0 0 0-.12.63l1.92 3.32a.5.5 0 0 0 .6.22l2.39-.96c.5.39 1.04.71 1.63.94l.36 2.54a.48.48 0 0 0 .48.41h3.84a.48.48 0 0 0 .48-.41l.36-2.54c.59-.23 1.13-.55 1.63-.94l2.39.96a.5.5 0 0 0 .6-.22l1.92-3.32a.5.5 0 0 0-.12-.63l-2.03-1.58zM12 15.5A3.5 3.5 0 1 1 12 8.5a3.5 3.5 0 0 1 0 7z" />
  </Svg>
);

export const IconUsers = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 12a4 4 0 1 1 0-8 4 4 0 0 1 0 8zm0 2c4.42 0 8 2.02 8 4.5V21H4v-2.5c0-2.48 3.58-4.5 8-4.5z" />
  </Svg>
);

export const IconAudit = (p: IconProps) => (
  <Svg {...p}>
    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm-1 7V3.5L18.5 9H13zm-5 4h8v2H8v-2zm0 4h8v2H8v-2z" />
  </Svg>
);

export const IconPlug = (p: IconProps) => (
  <Svg {...p}>
    <path d="M16 7V3h-2v4h-4V3H8v4H6v5c0 2.97 2.16 5.43 5 5.91V22h2v-4.09c2.84-.48 5-2.94 5-5.91V7h-2z" />
  </Svg>
);

export const IconBackup = (p: IconProps) => (
  <Svg {...p}>
    <path d="M19 19H5V5h11l3 3v11zm-7-9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM7 6v4h7V6H7z" />
  </Svg>
);

export const IconRocket = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13.5 2C9.5 4.2 7 8 7 12.5L4.5 15l2 2L9 14.5c2 0 3.8-.5 5.3-1.5l1.2 1.2L17 16l2.5-2.5-1.5-1.5c1-1.5 1.5-3.3 1.5-5.3V3h-6zm1.5 6a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3z" />
  </Svg>
);

export const IconDownload = (p: IconProps) => (
  <Svg {...p}>
    <path d="M11 3h2v10l3.5-3.5 1.41 1.41L12 16.83l-5.91-5.92L7.5 9.5 11 13V3zM5 19h14v2H5v-2z" />
  </Svg>
);

export const IconPrint = (p: IconProps) => (
  <Svg {...p}>
    <path d="M19 8H5c-1.66 0-3 1.34-3 3v6h4v4h12v-4h4v-6c0-1.66-1.34-3-3-3zm-3 11H8v-5h8v5zm3-7c-.55 0-1-.45-1-1s.45-1 1-1 1 .45 1 1-.45 1-1 1zm-1-9H6v4h12V3z" />
  </Svg>
);

export const IconChevron = (p: IconProps) => (
  <Svg {...p}>
    <path d="M9.29 6.71L10.7 5.3l6.71 6.7-6.71 6.7-1.41-1.41L14.58 12l-5.29-5.29z" />
  </Svg>
);
