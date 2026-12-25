import test from 'node:test'
import assert from 'node:assert/strict'
import { isCityOnlyDeliveryAddress } from '../src/api/addressValidation.js'

test('city-only profile addresses need street or locality details', () => {
  assert.equal(isCityOnlyDeliveryAddress(' Hyderabad ', 'hyderabad'), true)
  assert.equal(isCityOnlyDeliveryAddress('Bengaluru,', 'Bengaluru'), true)
})

test('a complete address is not mistaken for a city-only value', () => {
  assert.equal(isCityOnlyDeliveryAddress('42 Lake Road, Hyderabad', 'Hyderabad'), false)
  assert.equal(isCityOnlyDeliveryAddress('', 'Hyderabad'), false)
})
