import type { RouteProfileData } from '../api/routes'

export const MERCATOR_MAX_LATITUDE = 85.0511287798
export type Coordinate = [number, number]
export function mapGeometry(profile: RouteProfileData) {
  const reference = profile.segments.find(s => s.points.length)?.points[0].longitude_deg ?? 0
  const points: Coordinate[] = []
  let polar = false
  const segments = profile.segments.map(segment => {
    let previous = reference
    const coordinates: Coordinate[] = segment.points.map(point => {
      // Leaflet accepts unwrapped longitudes. Preserve the shortest crossing in each segment.
      const longitude = point.longitude_deg + 360 * Math.round((previous - point.longitude_deg) / 360)
      previous = longitude
      polar ||= Math.abs(point.latitude_deg) > MERCATOR_MAX_LATITUDE
      const coordinate: Coordinate = [point.latitude_deg, longitude]
      points.push(coordinate)
      return coordinate
    })
    return { coordinates, track: segment.track_index + 1, segment: segment.segment_index + 1 }
  })
  return { segments, points, polar }
}
