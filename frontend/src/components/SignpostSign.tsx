import { ARROW_GLYPHS, ARROW_LABELS, signpostStyle, type SignpostEntry } from '../features/signposts'

/** National road signpost of the junction ahead, without a post, above the place-name sign (ADR 0055). */
export default function SignpostSign({ entry, country }: { entry: SignpostEntry; country: string | null }) {
  const style = signpostStyle(country, entry.motorway)
  const label = `Wegweiser ${ARROW_LABELS[entry.arrow]}: ${entry.destinations.join(', ')}`
    + (entry.refs.length ? ` (${entry.refs.join(', ')})` : '')
  return <div className="signpost-sign" role="status" aria-label={label} title={style.label}
    style={{ background: style.background, color: style.text, borderColor: style.frame }}>
    <span className="signpost-arrow" aria-hidden="true">{ARROW_GLYPHS[entry.arrow]}</span>
    <span className="signpost-destinations">
      {entry.destinations.map(name => <span key={name}>{name}</span>)}
    </span>
    {entry.refs.length > 0 && <span className="signpost-refs" style={{ borderColor: style.text }}>{entry.refs.join(' ')}</span>}
  </div>
}
