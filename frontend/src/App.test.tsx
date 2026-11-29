import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App'

const submittedSql = 'SELECT COUNT(*) AS total_orders FROM business.orders;'
const executedSql = `${submittedSql.slice(0, -1)} LIMIT 500`

const successfulResponse = {
  status: 'completed',
  workflow_completed: true,
  workflow_success: true,
  question: 'How many order records are currently in the business.orders table?',
  analysis: {
    summary: 'The business.orders table contains 2,618 order records.',
    findings: ['Total order records: 2,618.'],
    limitations: ['The count reflects the table state at query execution time.'],
    follow_up_query: '',
  },
  sql: {
    submitted: submittedSql,
    executed: executedSql,
    has_explicit_limit: false,
    applied_row_limit: 500,
  },
  data: {
    columns: ['total_orders'],
    rows: [{ total_orders: 2618 }],
    row_count: 1,
    preview_truncated: false,
  },
  verification: {
    approved: true,
    model_approved: true,
    sql_limit_provenance_valid: true,
    aggregate_count_contract_valid: true,
    deterministic_evidence_check: true,
    unsupported_claims: [],
    missing_evidence: [],
    notes: 'The deterministic evidence check and independent verifier approved the result.',
  },
  agent_trace: [
    { agent: 'supervisor', event: 'route', selected: 'planner', allowed: ['planner'] },
    { agent: 'verification_agent', event: 'verified', approved: true },
    { agent: 'finalizer', event: 'completed' },
  ],
}

function httpResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response
}

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input) => {
    if (String(input).endsWith('/api/v1/health')) {
      return httpResponse({ status: 'ok' })
    }
    return httpResponse(successfulResponse)
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('analyst workspace', () => {
  it('renders a verified result, SQL, data, and continuous agent trace numbering', async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByText('API connected')
    await user.click(screen.getByRole('button', { name: /How many order records/ }))
    await user.click(screen.getByRole('button', { name: 'Run analysis' }))

    expect(await screen.findByText('Verified result')).toBeInTheDocument()
    expect(screen.getByText('The business.orders table contains 2,618 order records.')).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '2,618' })).toBeInTheDocument()
    expect(screen.getByText('Evidence checks passed')).toBeInTheDocument()
    expect(screen.getByText('Independent model review approved')).toBeInTheDocument()
    expect(screen.getByText('SQL provenance validated')).toBeInTheDocument()
    expect(screen.getByText('Unfiltered COUNT(*) contract validated')).toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: /SQL/ }))
    expect(screen.getByText(submittedSql)).toBeInTheDocument()
    expect(screen.getByText(executedSql)).toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: /Agent trace/ }))
    expect(screen.getByText('01')).toBeInTheDocument()
    expect(screen.getByText('02')).toBeInTheDocument()
    expect(screen.getByText('03')).toBeInTheDocument()

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/analyze'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('clearly labels a completed workflow that failed verification', async () => {
    const user = userEvent.setup()
    const unverifiedResponse = {
      ...successfulResponse,
      status: 'not_verified',
      workflow_success: false,
      verification: {
        ...successfulResponse.verification,
        approved: false,
        notes: 'The verifier rejected this result.',
        unsupported_claims: ['An unsupported claim'],
      },
    }

    fetchMock.mockImplementation(async (input) => {
      if (String(input).endsWith('/api/v1/health')) {
        return httpResponse({ status: 'ok' })
      }
      return httpResponse(unverifiedResponse)
    })

    render(<App />)
    await screen.findByText("API connected")
    await user.type(
      screen.getByRole('textbox', { name: 'Your data question' }),
      'Explain the current order records.',
    )
    await user.click(screen.getByRole('button', { name: 'Run analysis' }))

    expect(await screen.findByText('Not verified')).toBeInTheDocument()
    expect(screen.getByText('Verification requires attention')).toBeInTheDocument()
    expect(screen.getByText('The verifier rejected this result.')).toBeInTheDocument()
  })

  it('shows a sanitized API error to the user', async () => {
    const user = userEvent.setup()

    fetchMock.mockImplementation(async (input) => {
      if (String(input).endsWith('/api/v1/health')) {
        return httpResponse({ status: 'ok' })
      }
      if (String(input).endsWith('/api/v1/auth/status')) {
        return httpResponse({ auth_required: false })
      }
      return httpResponse(
        { detail: 'The analysis workflow could not be completed.' },
        502,
      )
    })

    render(<App />)
    await screen.findByText("API connected")
    await user.type(
      screen.getByRole('textbox', { name: 'Your data question' }),
      'Explain the current order records.',
    )
    await user.click(screen.getByRole('button', { name: 'Run analysis' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The analysis workflow could not be completed.',
    )
  })

  it('shows when the API health endpoint is unavailable', async () => {
    fetchMock.mockImplementation(async () => httpResponse({ status: 'unavailable' }, 503))

    render(<App />)

    expect(await screen.findByRole("heading", { name: "Connection unavailable." })).toBeInTheDocument()
  })
})


it('sends General SQL mode to the API when explicitly selected', async () => {
    const user = userEvent.setup()
    render(<App />)
    await screen.findByText("API connected")

    await user.type(
      screen.getByRole('textbox', { name: 'Your data question' }),
      'Compare Q2 and Q3 2026 sales by customer segment.',
    )

    const automaticButton = screen.getByRole('button', { name: 'Automatic' })
    const generalSqlButton = screen.getByRole('button', { name: 'General SQL' })

    expect(automaticButton).toHaveAttribute('aria-pressed', 'true')
    expect(generalSqlButton).toHaveAttribute('aria-pressed', 'false')

    await user.click(generalSqlButton)
    expect(generalSqlButton).toHaveAttribute('aria-pressed', 'true')

    await user.click(screen.getByRole('button', { name: 'Run analysis' }))
    expect(await screen.findByText('Verified result')).toBeInTheDocument()

    const analysisCall = fetchMock.mock.calls.find(([input]) =>
      String(input).endsWith('/api/v1/analyze'),
    )
    expect(analysisCall).toBeDefined()
    expect(JSON.parse(String(analysisCall?.[1]?.body))).toMatchObject({
      question: 'Compare Q2 and Q3 2026 sales by customer segment.',
      force_general_sql: true,
    })
  })

it("shows protected login and sends Basic authentication to analysis", async () => {
  const user = userEvent.setup()
  fetchMock.mockImplementation(async (input) => {
    const url = String(input)
    if (url.endsWith("/api/v1/auth/status")) {
      return httpResponse({ auth_required: true })
    }
    if (url.endsWith("/api/v1/auth/login")) {
      return httpResponse({ authenticated: true, auth_required: true })
    }
    if (url.endsWith("/api/v1/health")) {
      return httpResponse({ status: "ok" })
    }
    return httpResponse(successfulResponse)
  })

  render(<App />)
  expect(await screen.findByRole("heading", { name: "Welcome back." }))
    .toBeInTheDocument()

  await user.type(screen.getByRole("textbox", { name: "Username" }), "demo-user")
  await user.type(screen.getByLabelText("Password"), "demo-password")
  await user.click(screen.getByRole("button", { name: "Sign in" }))
  await screen.findByText("API connected")

  await user.type(
    screen.getByRole("textbox", { name: "Your data question" }),
    "How many orders are in the database?",
  )
  await user.click(screen.getByRole("button", { name: "Run analysis" }))
  expect(await screen.findByText("Verified result")).toBeInTheDocument()

  const expected = `Basic ${btoa("demo-user:demo-password")}`
  const loginCall = fetchMock.mock.calls.find(([input]) =>
    String(input).endsWith("/api/v1/auth/login"),
  )
  expect(loginCall?.[1]?.headers).toMatchObject({ Authorization: expected })

  const analysisCall = fetchMock.mock.calls.find(([input]) =>
    String(input).endsWith("/api/v1/analyze"),
  )
  expect(analysisCall?.[1]?.headers).toMatchObject({ Authorization: expected })

  await user.click(screen.getByRole("button", { name: "Sign out" }))
  expect(await screen.findByRole("heading", { name: "Welcome back." }))
    .toBeInTheDocument()
})
