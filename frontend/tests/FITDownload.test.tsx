import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import FITDownload from '../src/components/FITDownload'
import { importGPX, routeMediaType } from '../src/api/routes'
import { saveRoute } from '../src/api/library'
import { profile } from './profileFixture'

describe('FIT download', () => {
  it('downloads the binary response and releases the URL on unmount', async () => {
    const create = vi.fn(() => 'blob:synthetic-fit'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(new Uint8Array([14, 0]), {
      headers: { 'content-type': 'application/vnd.ant.fit' },
    })))
    const view = render(<FITDownload sessionId="test-id" />)
    fireEvent.click(screen.getByRole('button', { name: 'FIT herunterladen' }))
    await waitFor(() => expect(click).toHaveBeenCalledOnce())
    expect(click.mock.instances[0]).toHaveAttribute('download', 'routeride-test-id.fit')
    expect(create).toHaveBeenCalledOnce()
    view.unmount()
    expect(revoke).toHaveBeenCalledWith('blob:synthetic-fit')
  })
  it('keeps a useful server error in the dialog', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: { message: 'FIT-Bereich überschritten. Bitte CSV verwenden.' },
    }), { status: 409 })))
    render(<FITDownload sessionId="test-id" />)
    fireEvent.click(screen.getByRole('button', { name: 'FIT herunterladen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Bitte CSV verwenden')
    expect(screen.getByRole('button', { name: 'FIT herunterladen' })).toBeEnabled()
  })
  it('aborts the request when leaving the selected ride', async () => {
    let signal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url, init) => { signal = init.signal; return new Promise(() => {}) }))
    const view = render(<FITDownload sessionId="test-id" />)
    fireEvent.click(screen.getByRole('button', { name: 'FIT herunterladen' }))
    await waitFor(() => expect(signal).toBeDefined())
    view.unmount()
    expect(signal!.aborted).toBe(true)
  })
})

describe('FIT route requests', () => {
  it('uses FIT MIME for import and saving, and keeps the GPX MIME', async () => {
    const file = new File(['binary-fixture'], 'tour.FIT')
    expect(routeMediaType(file)).toBe('application/vnd.ant.fit')
    expect(routeMediaType(new File(['xml'], 'tour.gpx'))).toBe('application/gpx+xml')
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      name: 'FIT', stored: false, track_count: 1, segment_count: 1, point_count: 2,
      warnings: [], profile,
    })))
    vi.stubGlobal('fetch', fetch)
    await importGPX(file, new AbortController().signal)
    expect(fetch.mock.calls[0][1].headers['Content-Type']).toBe('application/vnd.ant.fit')
    fetch.mockResolvedValue(new Response(JSON.stringify({ detail: { message: 'Test rejection' } }), { status: 422 }))
    await expect(saveRoute(file, new AbortController().signal)).rejects.toThrow('Test rejection')
    expect(fetch.mock.calls[1][1].headers['Content-Type']).toBe('application/vnd.ant.fit')
  })
})
