/** FreiRad mark (#274): an F drawn as a road with its centre line, its branch ending at the yellow point of the map.
 * Decorative, the name stands next to it. public/freirad.svg is the same drawing for the browser tab. */
export default function FreiRadLogo({ large = false }: { large?: boolean }) {
  return <svg className={large ? 'app-logo app-logo-large' : 'app-logo'} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
    <rect width="48" height="48" rx="12" className="app-logo-badge" />
    <path className="app-logo-road" d="M16 38V11.5H33M16 24.5H28" />
    <path className="app-logo-stripe" d="M16 35V14" />
    <circle className="app-logo-goal" cx="31" cy="24.5" r="4.2" />
  </svg>
}
