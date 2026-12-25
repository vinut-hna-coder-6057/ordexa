export function consumeSseChunk(buffer, chunk) {
  const combined = buffer + chunk
  const blocks = combined.split(/\r?\n\r?\n/)
  const remainder = blocks.pop() || ''
  const events = []
  for (const block of blocks) {
    const type = block.match(/^event:\s*(.+)$/m)?.[1]?.trim()
    const raw = block.match(/^data:\s*(.*)$/m)?.[1]
    if (!type || raw === undefined) continue
    try { events.push({ type, ...JSON.parse(raw) }) } catch { /* ignore malformed frames */ }
  }
  return { buffer: remainder, events }
}
