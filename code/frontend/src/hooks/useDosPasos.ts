import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  activarDosPasos,
  desactivarDosPasos,
  getDispositivosConfianza,
  revocarDispositivosConfianza,
  solicitarActivacionDosPasos,
} from '../api/usuarios'
import { CLAVE_USUARIO_ACTUAL } from './useUsuarioActual'

// Verificación en dos pasos del propio usuario (003, "Información de usuario").
// El estado activo/inactivo viaja en `useUsuarioActual` (`dos_pasos_activo`).

const CLAVE_DISPOSITIVOS = ['dispositivos-confianza']

export function useDispositivosConfianza(habilitado: boolean) {
  return useQuery({
    queryKey: CLAVE_DISPOSITIVOS,
    queryFn: getDispositivosConfianza,
    enabled: habilitado,
  })
}

export function useSolicitarActivacionDosPasos() {
  return useMutation({ mutationFn: solicitarActivacionDosPasos })
}

function useMutacionDeEstado(mutationFn: (valor: string) => Promise<void>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: CLAVE_USUARIO_ACTUAL })
      queryClient.invalidateQueries({ queryKey: CLAVE_DISPOSITIVOS })
    },
  })
}

export function useActivarDosPasos() {
  return useMutacionDeEstado(activarDosPasos)
}

export function useDesactivarDosPasos() {
  return useMutacionDeEstado(desactivarDosPasos)
}

export function useRevocarDispositivosConfianza() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: revocarDispositivosConfianza,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CLAVE_DISPOSITIVOS }),
  })
}
