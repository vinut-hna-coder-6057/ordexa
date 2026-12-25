export function mergeToolTrace(traces, event) {
  const callId = event.call_id
  const index = callId
    ? traces.findIndex((trace) => trace.call_id === callId)
    : event.type === 'tool_result'
      ? traces.map((trace) => trace.name).lastIndexOf(event.name)
      : -1

  if (event.type === 'tool_start') {
    const next = { ...event, status: 'running' }
    if (index < 0) return [...traces, next]
    const updated = [...traces]
    updated[index] = { ...updated[index], ...next, status: 'running' }
    return updated
  }

  if (event.type !== 'tool_result') return traces
  const next = { ...event, status: event.status === 'failed' ? 'failed' : 'completed' }
  if (index < 0) return [...traces, next]
  const updated = [...traces]
  updated[index] = { ...updated[index], ...next }
  return updated
}

export function markRunningTracesFailed(traces) {
  return traces.map((trace) => trace.status === 'running'
    ? { ...trace, status: 'failed', summary: 'Response interrupted before this action completed.' }
    : trace)
}
