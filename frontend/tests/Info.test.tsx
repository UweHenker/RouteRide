import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession } from '../src/api/sessions'
import { programVersion } from '../src/features/programVersion'
import { runningSession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(() => new Promise(() => {})),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))
function Panel() { return <TrainingPanel candidate={null} feed={useLiveSession()} /> }

beforeEach(() => { vi.mocked(currentSession).mockReset().mockResolvedValue(null) })

describe('name and info (#274)', () => {
  const origin = 'Rando, gesprochen „Ran-do“, ist die französische Kurzform von randonnée. Das Wort bezeichnet einen längeren Ausflug oder eine Tour, zu Fuß oder mit dem Rad. Im Langstreckenradsport steckt dieselbe Wortfamilie in Randonneur. So heißen auch die Radfahrer, die bei Brevets lange Strecken innerhalb eines Zeitlimits zurücklegen.'

  it('shows logo, name, build version, origin and idea from the main menu', async () => {
    render(<Panel />)
    const menu = screen.getByRole('navigation', { name: 'Hauptmenü' })
    const button = within(menu).getByRole('button', { name: 'Info' })
    button.focus()
    fireEvent.click(button)
    const dialog = await screen.findByRole('dialog', { name: 'Info' })
    expect(dialog.querySelector('.app-logo-large')).toBeInTheDocument()
    expect(within(dialog).getByText('Rando', { selector: '.info-name' })).toBeInTheDocument()
    expect(within(dialog).getByText(`Version ${programVersion}`)).toBeInTheDocument()
    const text = dialog.textContent!.replace(/\s+/g, ' ')
    expect(text).toContain(origin)
    expect(text).toContain('Deine Strecken auf der Rolle.')
    expect(text).toContain('So kannst du deine eigene 200er-Runde auch dann fahren, wenn du lieber drinnen bleibst.')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Info schließen' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })
  it('closes with Escape and is available during a ride', async () => {
    vi.mocked(currentSession).mockResolvedValue(runningSession)
    render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    fireEvent.click(screen.getByRole('button', { name: 'Info' }))
    fireEvent(await screen.findByRole('dialog', { name: 'Info' }), new Event('cancel', { cancelable: true }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument()
  })
})

describe('order of the live values (#275)', () => {
  const tiles = (container: HTMLElement) => [...container.querySelectorAll('.live-metrics > div')]
  it('puts speed first and power second, each with its own value and unit', async () => {
    vi.mocked(currentSession).mockResolvedValue({ ...runningSession, power_w: 187, speed_mps: 10, sample_age_s: 0 })
    const { container } = render(<Panel />)
    await screen.findByText('Training läuft', { exact: true })
    expect(tiles(container).slice(0, 2).map(tile => tile.querySelector('dt')!.textContent)).toEqual(['Geschwindigkeit', 'Leistung'])
    expect(tiles(container)[0]).toHaveTextContent(/36,0\s*km\/h/)
    expect(tiles(container)[1]).toHaveTextContent(/187\s*W/)
  })
  it('keeps the order when values are missing', async () => {
    const { container } = render(<Panel />)
    await waitFor(() => expect(currentSession).toHaveBeenCalled())
    expect(tiles(container)[0]).toHaveTextContent('GeschwindigkeitUnbekannt')
    expect(tiles(container)[1]).toHaveTextContent('LeistungUnbekannt')
  })
})
