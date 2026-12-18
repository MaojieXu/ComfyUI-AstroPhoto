import { expect, it } from 'vitest'
import { parseMcpDetails } from './mcpConnection'

const running = {
  status: 'running', transport: 'streamable_http', recent_clients: [], error: null,
  url: 'http://127.0.0.1:8766/mcp',
}
const failed = { ...running, status: 'failed', url: null, error: { code: 'PORT_IN_USE', port: 8765 } }

it('rejects a stale URL and activity on a failed listener', () => {
  const snapshot = { ...failed, url: running.url, recent_clients: [{ id: 'private', state: 'connected' }] }
  expect(() => parseMcpDetails(snapshot)).toThrow()
  expect(() => parseMcpDetails({ ...running, url: running.url + '/invalid' })).toThrow()
})

it.each([1, 80, 8765, 8766, 65535])('preserves explicit port %i', port => {
  const url = 'http://127.0.0.1:' + port + '/mcp'
  expect(parseMcpDetails({ ...running, url }).url).toBe(url)
})

it.each([
  'http://127.0.0.1/mcp', 'http://127.0.0.1:0/mcp', 'http://127.0.0.1:65536/mcp',
  'http://127.0.0.1:080/mcp', 'http://localhost:8765/mcp', 'http://127.1:8765/mcp',
  'http://user@127.0.0.1:8765/mcp', 'http://127.0.0.1:8765@other/mcp',
  'https://127.0.0.1:8765/mcp', 'http://127.0.0.1:8765/%6dcp',
  'http://127.0.0.1:8765/other/../mcp', 'http://127.0.0.1:8765/mcp/',
  running.url + '?', running.url + '#', running.url + '\n', running.url + '\r\n',
  ' ' + running.url, running.url + '\t', running.url + '\nInjected text', null,
])('rejects unsafe address %j without normalizing it', url => {
  expect(() => parseMcpDetails({ ...running, url })).toThrow(TypeError)
})

it('parses active, recent and unnamed clients without inferring identity', () => {
  const last_seen = '2026-12-18T11:00:00Z'
  const recent_clients = [
    { active: true, name: '<client>', last_seen },
    { active: false, name: null, last_seen },
    { active: false, name: 'Codex', last_seen },
  ]
  expect(parseMcpDetails({ ...running, recent_clients }).recent_clients).toEqual(recent_clients)
})

it.each(['stopped', 'starting', 'stopping'])('requires inactive data for %s', status => {
  const inactive = { ...running, status, url: null }
  expect(parseMcpDetails(inactive)).toMatchObject({ status, url: null, recent_clients: [] })
  expect(() => parseMcpDetails({ ...inactive, recent_clients: [{ name: 'client', status: 'active' }] })).toThrow()
})

it('accepts a failed listener with an optional error port', () => {
  expect(parseMcpDetails(failed)).toMatchObject({ status: 'failed', url: null, error: failed.error })
  for (const error of [{ code: 'INVALID_CONFIG' }, { code: 'INVALID_CONFIG', port: null }])
    expect(parseMcpDetails({ ...failed, error }).error).toMatchObject(error)
})

it.each([
  { ...running, status: 'unknown' }, { ...running, transport: 'sse' },
  { ...running, recent_clients: undefined }, { ...running, error: undefined },
  { ...running, recent_clients: [{ name: ' ', active: true, last_seen: '2026-01-01T00:00:00Z' }] },
  { ...running, recent_clients: [{ name: 'client', status: 'idle' }] },
  { ...running, recent_clients: [{ name: 'client', active: true, last_seen: 'invalid' }] },
  { ...running, error: failed.error }, { ...failed, url: running.url },
  { ...failed, error: null }, { ...failed, error: { code: 'bad code' } },
  { ...failed, error: { code: 'PORT_IN_USE', port: 65536 } },
  { ...failed, error: { code: 'PORT_IN_USE', port: 80.5 } },
])('rejects inconsistent details %j', data => {
  expect(() => parseMcpDetails(data)).toThrow(TypeError)
})
