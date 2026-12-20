import { signStyle } from '../features/placeSigns'

/** National place-name sign without a post, shown on the live map to the left of the rider (#194). */
export default function PlaceSign({ name, country }: { name: string; country: string | null }) {
  const style = signStyle(country)
  return <div className="place-sign" role="status" aria-label={`Ortseinfahrt: ${name}`} title={style.label}
    style={{ background: style.background }}>
    <span className="place-sign-frame" style={{ borderColor: style.frame, color: style.text }}>{name}</span>
  </div>
}
