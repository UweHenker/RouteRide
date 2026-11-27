import { createContext, useContext } from 'react'
export const AccessContext = createContext({ canControl: true })
export const useAccess = () => useContext(AccessContext)
