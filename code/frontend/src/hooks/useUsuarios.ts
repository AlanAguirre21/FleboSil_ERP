import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  crearUsuarioCuenta,
  desactivarUsuarioCuenta,
  editarUsuarioCuenta,
  getAccesosUsuario,
  getUsuariosCuentas,
  reactivarUsuarioCuenta,
  restablecerDosPasos,
  type LimiteAccesos,
  type UsuarioCuentaFormularioEdicion,
} from '../api/usuarios'

const CLAVE_USUARIOS = ['usuarios-cuentas']

// `habilitado = false` evita pedir la lista (exclusiva de admin) desde
// pantallas que también ve el operador, como el filtro "Registrada por".
export function useUsuarios(habilitado = true) {
  return useQuery({
    queryKey: CLAVE_USUARIOS,
    queryFn: getUsuariosCuentas,
    enabled: habilitado,
  })
}

export function useCrearUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: crearUsuarioCuenta,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CLAVE_USUARIOS }),
  })
}

export function useEditarUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, datos }: { id: number; datos: UsuarioCuentaFormularioEdicion }) =>
      editarUsuarioCuenta(id, datos),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CLAVE_USUARIOS }),
  })
}

export function useDesactivarUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: desactivarUsuarioCuenta,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CLAVE_USUARIOS }),
  })
}

export function useReactivarUsuario() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: reactivarUsuarioCuenta,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CLAVE_USUARIOS }),
  })
}

// Verificación en dos pasos (003): soporte de admin para otro usuario.
export function useRestablecerDosPasos() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: restablecerDosPasos,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: CLAVE_USUARIOS })
      queryClient.invalidateQueries({ queryKey: ['usuarios-accesos'] })
    },
  })
}

export function useAccesosUsuario(usuarioId: number, limite: LimiteAccesos) {
  return useQuery({
    queryKey: ['usuarios-accesos', usuarioId, limite],
    queryFn: () => getAccesosUsuario(usuarioId, limite),
  })
}
