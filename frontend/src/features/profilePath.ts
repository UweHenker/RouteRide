// Monotone cubic interpolation in drawing coordinates. Control points stay within
// each pair of elevations, so smoothing cannot invent peaks or bridge gaps.
export function profilePath(points: { x: number; y: number | null; breakBefore: boolean }[]): string {
  const runs: { x: number; y: number }[][] = []
  let run: { x: number; y: number }[] = []
  for (const point of points) {
    if (point.y === null || point.breakBefore) {
      if (run.length) runs.push(run)
      run = []
    }
    if (point.y !== null) run.push({ x: point.x, y: point.y })
  }
  if (run.length) runs.push(run)
  const coord = (value: number) => Number(value.toFixed(3))
  return runs.map(points => {
    let path = `M${coord(points[0].x)},${coord(points[0].y)}`
    if (points.length === 1) return path
    const widths = points.slice(1).map((p, i) => p.x - points[i].x)
    const slopes = points.slice(1).map((p, i) => (p.y - points[i].y) / widths[i])
    const tangent = points.map((_, i) => {
      if (i === 0) return slopes[0]
      if (i === points.length - 1) return slopes[i - 1]
      const left = slopes[i - 1], right = slopes[i]
      if (left * right <= 0) return 0
      const a = 2 * widths[i] + widths[i - 1], b = widths[i] + 2 * widths[i - 1]
      return (a + b) / (a / left + b / right)
    })
    for (let i = 1; i < points.length; i++) {
      const left = points[i - 1], right = points[i], third = widths[i - 1] / 3
      path += ` C${coord(left.x + third)},${coord(left.y + third * tangent[i - 1])}`
        + ` ${coord(right.x - third)},${coord(right.y - third * tangent[i])}`
        + ` ${coord(right.x)},${coord(right.y)}`
    }
    return path
  }).join(' ')
}
