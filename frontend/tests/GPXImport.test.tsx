import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { profile } from './profileFixture'
import GPXImport from '../src/components/GPXImport'
import { importGPX, MAX_GPX_BYTES } from '../src/api/routes'
import { savedRoute } from './libraryFixture'

const summary = {
  profile, name: 'Meine Teststrecke', track_count: 1, segment_count: 2, point_count: 4, stored: false,
  warnings: [{ code: 'missing_elevation', message: 'Höhen fehlen und bleiben unbekannt.', count: 1 }],
}

function selectFile(file = new File(['<gpx/>'], 'test.gpx')) {
  fireEvent.change(screen.getByLabelText('GPX-/FIT-Datei auswählen'), { target: { files: [file] } })
  return file
}

describe('GPX import', () => {
  it('saves only after a click and refreshes the library, including duplicate feedback', async () => {
    const onSaved = vi.fn()
    const fetchMock = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => summary })
      .mockResolvedValue({ ok: true, json: async () => ({ route: savedRoute, created: false }) })
    vi.stubGlobal('fetch', fetchMock)
    render(<GPXImport onSaved={onSaved} />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    const button = await screen.findByRole('button', { name: 'In Bibliothek speichern' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    fireEvent.click(button)
    expect(await screen.findByText(/bereits in der Bibliothek gespeichert/)).toBeInTheDocument()
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(button).toBeDisabled()
  })

  it('keeps the imported profile and allows retry after a save failure', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => summary })
      .mockRejectedValueOnce(new Error('Datenträger nicht verfügbar.'))
      .mockResolvedValue({ ok: true, json: async () => ({ route: savedRoute, created: true }) })
    vi.stubGlobal('fetch', fetchMock)
    render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    const button = await screen.findByRole('button', { name: 'In Bibliothek speichern' })
    fireEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent('Datenträger nicht verfügbar.')
    expect(screen.getByText('Datei erfolgreich eingelesen.')).toBeInTheDocument()
    fireEvent.click(button)
    expect(await screen.findByText('Strecke in der Bibliothek gespeichert.')).toBeInTheDocument()
  })

  it('requires a file and shows the import summary and warnings', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => summary })
    vi.stubGlobal('fetch', fetchMock)
    render(<GPXImport />)
    expect(screen.getByRole('button', { name: 'Datei einlesen' })).toBeDisabled()
    const file = selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    expect(await screen.findByText('Meine Teststrecke')).toBeInTheDocument()
    expect(screen.getByText('Datei erfolgreich eingelesen.')).toBeInTheDocument()
    expect(screen.getByText(/Höhen fehlen und bleiben unbekannt/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'In Bibliothek speichern' })).toBeEnabled()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/routes', expect.objectContaining({
      method: 'POST', headers: { 'Content-Type': 'application/gpx+xml' }, body: file,
    }))
  })

  it('reports a server error and allows retry', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce({
      ok: false, json: async () => ({ detail: { code: 'invalid_xml', message: 'Ungültiges XML.' } }),
    }).mockResolvedValue({ ok: true, json: async () => summary }))
    render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Ungültiges XML.')
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    expect(await screen.findByText('Meine Teststrecke')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('clears a previous result when a different file is selected', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => summary }))
    render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    await screen.findByText('Meine Teststrecke')
    selectFile(new File(['bad'], 'another.gpx'))
    expect(screen.queryByText('Meine Teststrecke')).not.toBeInTheDocument()
  })

  it('rejects oversized files before sending and does not mislabel success', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    render(<GPXImport />)
    const oversized = new File(['x'], 'big.gpx')
    Object.defineProperty(oversized, 'size', { value: MAX_GPX_BYTES + 1 })
    selectFile(oversized)
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('20 MiB')
    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.queryByText('Datei erfolgreich eingelesen.')).not.toBeInTheDocument()
  })

  it('shows a network failure and keeps the file for another attempt', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Netzwerk nicht erreichbar.')))
    render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Netzwerk nicht erreichbar')
    expect(screen.getByRole('button', { name: 'Datei einlesen' })).toBeEnabled()
  })

  it('disables selection during upload and aborts the request on unmount', async () => {
    const fetchMock = vi.fn<typeof fetch>(() => new Promise<Response>(() => {}))
    vi.stubGlobal('fetch', fetchMock)
    const { unmount } = render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Wird eingelesen …' })).toBeDisabled())
    expect(screen.getByLabelText('GPX-/FIT-Datei auswählen')).toBeDisabled()
    const signal = fetchMock.mock.calls[0][1]?.signal
    unmount()
    expect(signal?.aborted).toBe(true)
  })

  it('rejects an invalid successful response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ name: 'Bad', stored: false }),
    }))
    await expect(importGPX(new File(['x'], 'x.gpx'), new AbortController().signal))
      .rejects.toThrow('Ungültige Importantwort')
  })
  it('collapses the manual preview during a session while allowing explicit inspection', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => summary }))
    const { container, rerender } = render(<GPXImport />)
    selectFile()
    fireEvent.click(screen.getByRole('button', { name: 'Datei einlesen' }))
    await screen.findByText('Meine Teststrecke')
    expect(container.querySelector('details')).toHaveAttribute('open')
    rerender(<GPXImport trainingActive />)
    expect(container.querySelector('details')).not.toHaveAttribute('open')
    fireEvent.click(screen.getByText('Importvorschau (manuell)'))
    expect(container.querySelector('details')).toHaveAttribute('open')
  })
})
