import test from 'node:test'
import assert from 'node:assert/strict'
import { markRunningTracesFailed, mergeToolTrace } from '../src/api/toolTrace.js'

test('duplicate stream delivery with the same tool call ID updates one trace', () => {
  let traces = mergeToolTrace([], {
    type: 'tool_start', call_id: 'run-1', name: 'get_menu', summary: 'restaurant R001',
  })
  traces = mergeToolTrace(traces, {
    type: 'tool_start', call_id: 'run-1', name: 'get_menu', summary: 'restaurant R001',
  })
  traces = mergeToolTrace(traces, {
    type: 'tool_result', call_id: 'run-1', name: 'get_menu', status: 'completed', summary: 'Loaded 4 menu items',
  })
  assert.equal(traces.length, 1)
  assert.equal(traces[0].status, 'completed')
})

test('separate calls to the same tool remain visible and keep their own results', () => {
  let traces = mergeToolTrace([], { type: 'tool_start', call_id: 'run-1', name: 'view_cart' })
  traces = mergeToolTrace(traces, { type: 'tool_start', call_id: 'run-2', name: 'view_cart' })
  traces = mergeToolTrace(traces, { type: 'tool_result', call_id: 'run-1', name: 'view_cart', status: 'completed' })
  traces = mergeToolTrace(traces, { type: 'tool_result', call_id: 'run-2', name: 'view_cart', status: 'failed' })
  assert.deepEqual(traces.map((trace) => [trace.call_id, trace.status]), [
    ['run-1', 'completed'], ['run-2', 'failed'],
  ])
})

test('interrupted streams leave running calls visibly failed and can start a new turn', () => {
  const interrupted = markRunningTracesFailed([
    { call_id: 'run-1', name: 'preview_order', status: 'running' },
    { call_id: 'run-2', name: 'get_menu', status: 'completed' },
  ])
  assert.equal(interrupted[0].status, 'failed')
  assert.match(interrupted[0].summary, /interrupted/i)
  assert.equal(interrupted[1].status, 'completed')
  const recovered = mergeToolTrace(interrupted, {
    type: 'tool_start', call_id: 'run-3', name: 'view_cart',
  })
  assert.equal(recovered.at(-1).status, 'running')
})
