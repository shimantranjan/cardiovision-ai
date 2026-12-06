import { describe, expect, it, vi } from 'vitest'
import { displayCount, formatAuc, formatDateTime, percent, request, validateFile } from './api'

describe('image upload validation', () => {
  it('accepts PNG and JPG images', () => {
    expect(validateFile(new File(['small'], 'image.png', { type: 'image/png' }))).toBe('')
    expect(validateFile(new File(['small'], 'image.JPG', { type: 'image/jpeg' }))).toBe('')
  })
  it('rejects other formats and empty images', () => {
    expect(validateFile(new File(['text'], 'abc.txt', { type: 'text/plain' }))).toMatch(/PNG/)
    expect(validateFile(new File([], 'image.jpg', { type: 'image/jpeg' }))).toMatch(/10 MB/)
  })
})

describe('API client', () => {
  it('propagates an API validation message', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Unreadable image' }), { status: 422 }),
    )
    await expect(request('/predictions', { method: 'POST' })).rejects.toThrow('Unreadable image')
    expect(fetch.mock.calls[0][0]).toBe('/api/v1/predictions')
    fetch.mockRestore()
  })
  it('distinguishes observed zero values from unavailable values', () => {
    expect(displayCount(0)).toBe('0')
    expect(displayCount()).toBe('—')
    expect(percent(0.25)).toBe('25.0%')
    expect(formatAuc(0.70494)).toBe('0.705')
    expect(formatDateTime('not a timestamp')).toBe('—')
  })
  it('keeps structured API validation messages and status codes', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(
      JSON.stringify({ detail: [{ loc: ['body', 'epochs'], msg: 'Input should be greater than or equal to 1' }] }),
      { status: 422 },
    ))
    try {
      await expect(request('/training/jobs', { method: 'POST' })).rejects.toMatchObject({
        message: 'Input should be greater than or equal to 1', status: 422,
      })
    } finally {
      fetch.mockRestore()
    }
  })
  it('supports deleting a prediction without attempting to parse a response body', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(null, { status: 204 }))
    try {
      await expect(request<void>('/predictions/example', { method: 'DELETE' })).resolves.toBeUndefined()
    } finally {
      fetch.mockRestore()
    }
  })
})
