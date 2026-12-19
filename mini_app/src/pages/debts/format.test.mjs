// Самопроверка format.ts встроенным запуском тестов Node (типы Node 24 снимает сам):
//   node --test src/pages/debts/format.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { fmtAmount, sortCurrencies, daysUntil, plural, parseAmount, hasThirdDigit, isoDay } from './format.ts'

const nbsp = s => s.replace(/ /g, ' ') // ru-RU ставит неразрывный пробел между разрядами

test('сумма без округления до целых, до двух знаков', () => {
  assert.equal(fmtAmount(12.5), '12,5')
  assert.equal(fmtAmount(62.5), '62,5')
  assert.equal(fmtAmount(0.07), '0,07')
  assert.equal(fmtAmount(1500000), nbsp('1 500 000'))
  assert.equal(fmtAmount(2000), nbsp('2 000'))
})

test('порядок валют: UZS, USD, RUB, затем прочие', () => {
  assert.deepEqual(sortCurrencies(['RUB', 'EUR', 'USD', 'UZS']), ['UZS', 'USD', 'RUB', 'EUR'])
  assert.deepEqual(sortCurrencies(['KZT', 'EUR']), ['EUR', 'KZT'])
  assert.deepEqual(sortCurrencies([]), [])
})

test('дни до срока по календарю, время в строке не важно', () => {
  const today = new Date(2026, 11, 19, 23, 30) // поздний вечер не сдвигает день
  assert.equal(daysUntil('2026-12-19T00:00:00', today), 0)
  assert.equal(daysUntil('2026-12-22T00:00:00', today), 3)
  assert.equal(daysUntil('2026-12-17', today), -2)
  assert.equal(daysUntil('2027-01-20T00:00:00', today), 32) // через границу года
})

test('склонение', () => {
  const day = n => plural(n, 'день', 'дня', 'дней')
  assert.deepEqual([1, 2, 4, 5, 11, 12, 14, 21, 22, 25, 101, 111].map(day),
    ['день', 'дня', 'дня', 'дней', 'дней', 'дней', 'дней', 'день', 'дня', 'дней', 'день', 'дней'])
})

test('сумма из поля: запятая принимается, не больше двух знаков', () => {
  assert.equal(parseAmount('200000'), 200000)
  assert.equal(parseAmount('12,5'), 12.5)
  assert.equal(parseAmount(' 1 500 000 '), 1500000)
  assert.equal(parseAmount('0'), 0)
  assert.equal(parseAmount('1,234'), null)
  assert.equal(parseAmount(''), null)
  assert.equal(parseAmount('-5'), null)
  assert.equal(hasThirdDigit('1,234'), true)
  assert.equal(hasThirdDigit('1,23'), false)
})

test('дата через n дней по местному календарю, через конец месяца и года', () => {
  const today = new Date(2026, 11, 28)
  assert.equal(isoDay(0, today), '2026-12-28')
  assert.equal(isoDay(7, today), '2027-01-04')
  assert.equal(isoDay(30, new Date(2027, 0, 31)), '2027-03-02')
})
