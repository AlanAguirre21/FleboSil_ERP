import { useEffect, useState } from 'react'

// Segundos restantes para volver a permitir una acción, ej. "Reenviar código"
// (003): `iniciar()` arranca la cuenta y `restantes` baja de uno en uno hasta 0.
// El límite real lo aplica el backend; esto solo lo refleja en pantalla.
export function useCuentaRegresiva(segundos: number) {
  const [restantes, setRestantes] = useState(0)

  useEffect(() => {
    if (restantes <= 0) return
    const id = window.setTimeout(() => setRestantes((r) => r - 1), 1000)
    return () => window.clearTimeout(id)
  }, [restantes])

  return { restantes, iniciar: () => setRestantes(segundos) }
}
