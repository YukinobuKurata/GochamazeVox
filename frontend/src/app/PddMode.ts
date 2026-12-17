import { createContext, useContext } from 'react'

export const PddMode = createContext(false)
export function usePddMode() {
  return useContext(PddMode)
}
