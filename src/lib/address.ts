import { useCallback } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { useStored } from './hooks'

/* Tabs and filters kept in the address, so going back, reloading and sharing a link all show the same thing. */

/** Changes parts of the address in place: no new history entry, and the page doesn't scroll. Null removes a part. */
export function useAddress() {
  const [params, setParams] = useSearchParams()
  // Holds the back button's label, which would otherwise be lost.
  const { state } = useLocation()
  const change = useCallback(
    (parts: Record<string, string | null>) => {
      const next = new URLSearchParams(params)
      for (const [name, value] of Object.entries(parts)) {
        if (value == null) next.delete(name)
        else next.set(name, value)
      }
      setParams(next, { replace: true, state, preventScrollReset: true })
    },
    [params, setParams, state],
  )
  return [params, change] as const
}

/** One of a fixed set of choices. The first is the default and stays out of the address. */
export function useChoice<T extends string>(name: string, choices: readonly T[]): [T, (value: T) => void] {
  const [params, change] = useAddress()
  const value = choices.find((c) => c === params.get(name)) ?? choices[0]
  return [value, (v) => change({ [name]: v === choices[0] ? null : v })]
}

/**
 * Like `useChoice`, but remembered in this browser too. An address that names a choice wins over the remembered one.
 * `first` is used until something is remembered.
 */
export function useSavedChoice<T extends string>(name: string, stored: string, choices: readonly T[], first: string = choices[0]): [T, (value: T) => void] {
  const [params, change] = useAddress()
  const [saved, save] = useStored<string>(stored, first)
  const pick = (v: string | null) => choices.find((c) => c === v)
  return [
    pick(params.get(name)) ?? pick(saved) ?? choices[0],
    (v) => {
      save(v)
      change({ [name]: v })
    },
  ]
}
