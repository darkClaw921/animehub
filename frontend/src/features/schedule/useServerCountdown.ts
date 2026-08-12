import { useEffect, useRef, useState } from 'react'

import type { CountdownParts } from './types'

function split(totalSec: number): CountdownParts {
  const total = Math.max(0, Math.trunc(totalSec))
  return {
    days: Math.floor(total / 86400),
    hours: Math.floor(total / 3600) % 24,
    minutes: Math.floor(total / 60) % 60,
    seconds: total % 60,
    total_sec: total,
  }
}

/**
 * Обратный отсчёт до серии.
 *
 * Часы клиента могут врать на минуты, поэтому смещение относительно сервера считается
 * один раз на каждый ответ /schedule/next, а дальше таймер тикает локально от него —
 * иначе секунды разъезжаются с тем, что показывает сервер.
 */
export function useServerCountdown(
  airsAt: string | null | undefined,
  serverTime: string | null | undefined,
): CountdownParts {
  const offsetRef = useRef(0)
  const [parts, setParts] = useState<CountdownParts>(() => split(0))

  useEffect(() => {
    if (!airsAt) {
      setParts(split(0))
      return
    }

    const target = Date.parse(airsAt)
    const server = serverTime ? Date.parse(serverTime) : Number.NaN
    offsetRef.current = Number.isNaN(server) ? 0 : server - Date.now()
    if (Number.isNaN(target)) {
      setParts(split(0))
      return
    }

    const tick = () => setParts(split((target - (Date.now() + offsetRef.current)) / 1000))
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [airsAt, serverTime])

  return parts
}
