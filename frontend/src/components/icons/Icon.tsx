import type { ReactNode } from "react";

// Inline SVG glyphs (no icon package). 24-unit grid, 1.5px stroke, currentColor.
const PATHS = {
  overview: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="1" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1" />
    </>
  ),
  model: (
    <>
      <circle cx="6" cy="6" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <circle cx="12" cy="18" r="2.5" />
      <path d="M8.2 7.3 10.8 15.8M15.8 7.3 13.2 15.8M8.5 6h7" />
    </>
  ),
  scenario: (
    <>
      <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" />
      <circle cx="16" cy="6" r="2" />
      <circle cx="10" cy="12" r="2" />
      <circle cx="18" cy="18" r="2" />
    </>
  ),
  runs: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="m10 8.5 5 3.5-5 3.5z" />
    </>
  ),
  causal: (
    <>
      <circle cx="5.5" cy="12" r="2.5" />
      <circle cx="18.5" cy="5.5" r="2.5" />
      <circle cx="18.5" cy="18.5" r="2.5" />
      <path d="M8 11 16 6.5M8 13l8 4.5" />
    </>
  ),
  decision: (
    <>
      <path d="M12 3.5v6M12 9.5 6 15M12 9.5l6 5.5" />
      <rect x="3.5" y="15" width="5" height="5" rx="1" />
      <rect x="15.5" y="15" width="5" height="5" rx="1" />
      <circle cx="12" cy="3.5" r="1" />
    </>
  ),
  keystone: (
    <>
      <path d="M12 3 20.5 8v8L12 21l-8.5-5V8z" />
      <path d="M12 8.5v4.5" />
      <circle cx="12" cy="16" r="0.6" />
    </>
  ),
  evidence: (
    <>
      <path d="M3.5 12h4l2.5-6 4 12 2.5-6h4" />
    </>
  ),
  reports: (
    <>
      <path d="M6.5 3.5h7l4 4v13h-11z" />
      <path d="M13.5 3.5v4h4M9 12h6M9 15.5h6" />
    </>
  ),
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  collapse: <path d="m14.5 7-5 5 5 5" />,
  play: <path d="M8 5.5v13l10.5-6.5z" />,
  pause: <path d="M8.5 5.5v13M15.5 5.5v13" />,
  arrow: <path d="M5 12h14m-5-5 5 5-5 5" />,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof PATHS;

interface IconProps {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 18 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}

// Brand mark: two interlocking links.
export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <rect x="2.5" y="7" width="12" height="10" rx="5" stroke="#344CFF" strokeWidth={2} />
      <rect x="9.5" y="7" width="12" height="10" rx="5" stroke="#EDEDF2" strokeWidth={2} />
    </svg>
  );
}
