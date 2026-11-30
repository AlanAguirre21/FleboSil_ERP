import { apiClient } from './client'

export interface TokensAuth {
  access: string
  refresh: string
}

// Desafío del segundo paso de la verificación en dos pasos (003): el backend
// no emite el JWT hasta recibir el código enviado por correo.
export interface DesafioDosPasos {
  requiere_dos_pasos: true
  token_desafio: string
  correo_enmascarado: string
}

export type RespuestaLogin = TokensAuth | DesafioDosPasos

export function esDesafioDosPasos(respuesta: RespuestaLogin): respuesta is DesafioDosPasos {
  return 'requiere_dos_pasos' in respuesta && respuesta.requiere_dos_pasos === true
}

export async function login(email: string, password: string): Promise<RespuestaLogin> {
  const { data } = await apiClient.post<RespuestaLogin>('/auth/login/', { email, password })
  return data
}

export async function verificarDosPasos(
  tokenDesafio: string,
  codigo: string,
  confiarDispositivo: boolean,
): Promise<TokensAuth> {
  const { data } = await apiClient.post<TokensAuth>('/auth/login/verificar/', {
    token_desafio: tokenDesafio,
    codigo,
    confiar_dispositivo: confiarDispositivo,
  })
  return data
}

export async function reenviarCodigoDosPasos(tokenDesafio: string): Promise<DesafioDosPasos> {
  const { data } = await apiClient.post<DesafioDosPasos>('/auth/login/reenviar-codigo/', {
    token_desafio: tokenDesafio,
  })
  return data
}

export async function solicitarRecuperacion(email: string): Promise<{ detail: string }> {
  const { data } = await apiClient.post<{ detail: string }>('/auth/recuperar/', { email })
  return data
}

export async function verificarCodigo(email: string, codigo: string): Promise<{ detail: string }> {
  const { data } = await apiClient.post<{ detail: string }>('/auth/verificar-codigo/', {
    email,
    codigo,
  })
  return data
}

export async function cambiarContrasena(
  email: string,
  password: string,
  passwordConfirmacion: string,
): Promise<TokensAuth> {
  const { data } = await apiClient.post<TokensAuth>('/auth/cambiar-contrasena/', {
    email,
    password,
    password_confirmacion: passwordConfirmacion,
  })
  return data
}
