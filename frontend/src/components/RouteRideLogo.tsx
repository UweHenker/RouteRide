/** RouteRide mark (#203): a bicycle on a rounded green badge; decorative, the name stands next to it. */
export default function RouteRideLogo() {
  return <svg className="app-logo" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
    <rect width="48" height="48" rx="12" className="app-logo-badge" />
    <g fill="none" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" className="app-logo-bike">
      <circle cx="14" cy="30" r="7" /><circle cx="34" cy="30" r="7" />
      <path d="M14 30 21 19H31L34 30M21 19 25 30H14M19 15H24M29 15H33L31 19" />
    </g>
  </svg>
}
