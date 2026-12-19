import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import GearControls from '../src/components/GearControls'
import { readySession, pausedSession } from './trainingFixture'

describe('gear display without on-screen shift buttons (#173)', () => {
  it.each([readySession, pausedSession, { ...pausedSession, state: 'finished' as const }])('shows the gear and no shift buttons', session => {
    render(<GearControls session={session} stale={false} />)
    expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Gang 12 / 24')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
  it('shows unknown for stale values', () => {
    render(<GearControls session={readySession} stale />)
    expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Unbekannt')
    expect(screen.queryByText(/Automatik in/)).not.toBeInTheDocument()
  })
})
