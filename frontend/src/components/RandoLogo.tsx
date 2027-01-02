/** Rando mark (#274): an R drawn as a road with its centre line, ending at the yellow point of the map.
 * Decorative, the name stands next to it. public/rando.svg is the same drawing for the browser tab. */
export default function RandoLogo({ large = false }: { large?: boolean }) {
  return <svg className={large ? 'app-logo app-logo-large' : 'app-logo'} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
    <rect width="48" height="48" rx="12" className="app-logo-badge" />
    <path className="app-logo-road" d="M14 37V12H25.5A7.75 7.75 0 0 1 25.5 27.5H14M24 27.5 34 37" />
    <path className="app-logo-stripe" d="M14 33V15" />
    <circle className="app-logo-goal" cx="34" cy="37" r="4.2" />
  </svg>
}
