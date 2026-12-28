import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import { isRecord } from '@/api/errors'
import { readImportTask, readReceipt } from '../nodeRender'
import { isLibrarySink, required, type Args } from './graph'

export async function submitWorkflowJob(app: ComfyApp, args: Args, verifyWorkflowVersion: () => void) {
  const { workflow, output: executionGraph } = await app.graphToPrompt()
  verifyWorkflowVersion()
  const hasLibraryOutput = Object.values(executionGraph).some(operation => isLibrarySink(operation.class_type))
  if (args.allow_library_write !== true && hasLibraryOutput)
    throw new Error('LIBRARY_WRITE_REQUIRES_APPROVAL')
  const submissionResponse = await app.api.fetchApi('/prompt', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt_id: args.prompt_id, client_id: app.api.clientId, prompt: executionGraph,
      extra_data: { extra_pnginfo: { workflow } } }),
  })
  if (!submissionResponse.ok) throw new Error(submissionResponse.status === 400 ? 'PROMPT_REJECTED' : 'RESULT_UNCONFIRMED')
  const submission: unknown = await submissionResponse.json()
  if (!isRecord(submission) || submission.prompt_id !== args.prompt_id) throw new Error('RESULT_UNCONFIRMED')
  return { ok: true, data: { status: 'queued', library_output: hasLibraryOutput } }
}

export async function readWorkflowJob(app: ComfyApp, args: Args, cancelRequested: boolean) {
  const promptId = String(required(args.prompt_id, 'MISSING_JOB_ID'))
  const jobPath = '/jobs/' + encodeURIComponent(promptId)
  const cancellation = cancelRequested ? await app.api.fetchApi(jobPath + '/cancel', { method: 'POST' }) : undefined
  const cancelResponse: unknown = cancellation?.ok && await cancellation.json()
  const cancellationDispatched = isRecord(cancelResponse) && cancelResponse.cancelled === true
  const jobResponse = await app.api.fetchApi(jobPath)
  if (!jobResponse.ok) return { ok: false, error: 'RESULT_UNCONFIRMED', data: { cancel_requested: cancellationDispatched } }
  const job: unknown = await jobResponse.json()
  if (!isRecord(job) || job.id !== promptId) throw new Error('RESULT_UNCONFIRMED')
  const jobStatus = job.status === 'pending' ? 'queued' : job.status === 'in_progress' ? 'running' : job.status
  const outputs = []
  const imports = []
  if (jobStatus === 'completed' || jobStatus === 'cancelled' || jobStatus === 'failed') {
    const history = await app.api.fetchApi('/history/' + encodeURIComponent(promptId))
    const historyEntries: unknown = history.ok && await history.json()
    const jobHistory = isRecord(historyEntries) && historyEntries[promptId]
    if (!isRecord(jobHistory) || !isRecord(jobHistory.outputs)) throw new Error('RESULT_UNCONFIRMED')
    for (const [nodeId, nodeOutput] of Object.entries(jobHistory.outputs)) {
      const receipt = readReceipt(nodeOutput)
      const task = readImportTask(nodeOutput)
      if (task) imports.push(task.id)
      if (receipt) outputs.push({ node_id: nodeId, generation: receipt.generation, ports: receipt.ports, kind: receipt.kind })
      else if (isRecord(nodeOutput) && Array.isArray(nodeOutput.images)) outputs.push({ node_id: nodeId, images: nodeOutput.images.length })
    }
  }
  return { ok: true, data: { status: jobStatus, imports, outputs,
    ...(cancelRequested ? { cancel_requested: cancellationDispatched } : {}),
    ...(jobStatus === 'failed' ? { failure: 'HOST_EXECUTION_FAILED' } : {}) } }
}
