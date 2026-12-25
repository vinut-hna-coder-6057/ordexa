function normalizeAddress(value) {
  return String(value || '')
    .normalize('NFKC')
    .toLocaleLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
    .replace(/\s+/g, ' ')
}

export function isCityOnlyDeliveryAddress(address, city) {
  const normalizedAddress = normalizeAddress(address)
  return Boolean(normalizedAddress && normalizedAddress === normalizeAddress(city))
}
