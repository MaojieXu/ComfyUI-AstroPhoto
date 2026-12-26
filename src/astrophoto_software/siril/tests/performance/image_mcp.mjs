import { execFileSync } from 'node:child_process'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

// The suite and standalone reopen command both run from the extension root.
export function runImageMcpClient(clientScriptName, ...clientArguments) {
  const hostPythonPath = resolve('../../.venv/Scripts/python.exe')
  const clientScriptPath = fileURLToPath(new URL(clientScriptName, import.meta.url))
  execFileSync(hostPythonPath, [clientScriptPath, ...clientArguments], { stdio: 'inherit' })
}
