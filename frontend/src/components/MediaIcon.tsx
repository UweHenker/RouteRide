export default function MediaIcon({ kind }: { kind: 'play' | 'pause' | 'stop' }) {
  return <svg viewBox="0 0 24 24" className="media-icon" aria-hidden="true">
    {kind === 'play' && <polygon points="6,3 21,12 6,21" fill="currentColor" />}
    {kind === 'pause' && <><rect x="5" y="3" width="5" height="18" fill="currentColor" /><rect x="14" y="3" width="5" height="18" fill="currentColor" /></>}
    {kind === 'stop' && <rect x="3" y="3" width="18" height="18" fill="currentColor" />}
  </svg>
}
