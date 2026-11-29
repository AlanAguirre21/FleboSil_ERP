import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { reenviarCodigoDosPasos, type DesafioDosPasos } from '../../api/auth'
import { BotonPrimario } from '../../components/common/BotonPrimario'
import { CampoCodigo, LONGITUD_CODIGO } from '../../components/common/CampoCodigo'
import { CampoContrasena } from '../../components/common/CampoContrasena'
import { PaginaAuth } from '../../components/common/PaginaAuth'
import { useAuth } from '../../context/AuthContext'
import { useCuentaRegresiva } from '../../hooks/useCuentaRegresiva'

const MENSAJE_ERROR_PREDETERMINADO = 'Correo o contraseña incorrectos.'
const MENSAJE_ERROR_CODIGO = 'Código incorrecto o vencido.'
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
// Espera entre envíos del código; el backend aplica la misma (003).
const SEGUNDOS_REENVIO = 60

function detalleError(err: unknown): string | undefined {
  return err && typeof err === 'object' && 'response' in err
    ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
    : undefined
}

export function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [cargando, setCargando] = useState(false)
  // Segundo paso de la verificación en dos pasos (003). El desafío vive solo
  // en memoria: nunca en la URL ni en `localStorage`.
  const [desafio, setDesafio] = useState<DesafioDosPasos | null>(null)
  const [codigo, setCodigo] = useState('')
  const [confiarDispositivo, setConfiarDispositivo] = useState(false)
  const [mensaje, setMensaje] = useState('')
  const reenvio = useCuentaRegresiva(SEGUNDOS_REENVIO)
  const { login, verificarDosPasos } = useAuth()
  const navigate = useNavigate()

  async function alEnviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setError('')

    if (!email.trim()) {
      setError('Ingresa tu correo electrónico.')
      return
    }
    if (!EMAIL_REGEX.test(email)) {
      setError('Ingresa un correo electrónico válido.')
      return
    }
    if (!password) {
      setError('Ingresa tu contraseña.')
      return
    }

    setCargando(true)

    try {
      const resultado = await login(email, password)
      if (resultado?.requiereDosPasos) {
        setDesafio(resultado.desafio)
        setCodigo('')
        setMensaje('')
        reenvio.iniciar()
        return
      }
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(detalleError(err) ?? MENSAJE_ERROR_PREDETERMINADO)
    } finally {
      setCargando(false)
    }
  }

  async function alVerificar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!desafio) return
    setError('')
    setMensaje('')

    if (codigo.length !== LONGITUD_CODIGO) {
      setError('Ingresa el código de 6 dígitos.')
      return
    }

    setCargando(true)
    try {
      await verificarDosPasos(desafio.token_desafio, codigo, confiarDispositivo)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(detalleError(err) ?? MENSAJE_ERROR_CODIGO)
    } finally {
      setCargando(false)
    }
  }

  async function alReenviar() {
    if (!desafio) return
    setError('')
    setMensaje('')
    setCargando(true)
    try {
      setDesafio(await reenviarCodigoDosPasos(desafio.token_desafio))
      setCodigo('')
      setMensaje('Te enviamos un código nuevo.')
      reenvio.iniciar()
    } catch (err) {
      setError(detalleError(err) ?? 'No pudimos reenviar el código. Intenta de nuevo.')
    } finally {
      setCargando(false)
    }
  }

  function volverAlInicio() {
    setDesafio(null)
    setPassword('')
    setCodigo('')
    setConfiarDispositivo(false)
    setError('')
    setMensaje('')
  }

  if (desafio) {
    return (
      <PaginaAuth
        titulo="Verificación en dos pasos"
        subtitulo={`Enviamos un código de 6 dígitos a ${desafio.correo_enmascarado}`}
      >
        <form className="form" onSubmit={alVerificar} noValidate>
          {mensaje && (
            <p className="successMessage" role="status">
              {mensaje}
            </p>
          )}

          <CampoCodigo valor={codigo} onCambiar={setCodigo} autoFocus />

          <label className="fieldCheckbox">
            <input
              type="checkbox"
              checked={confiarDispositivo}
              onChange={(evento) => setConfiarDispositivo(evento.target.checked)}
            />
            Confiar en este dispositivo durante 30 días
          </label>

          {error && (
            <p className="errorMessage" role="alert">
              {error}
            </p>
          )}

          <BotonPrimario type="submit" disabled={cargando || codigo.length !== LONGITUD_CODIGO}>
            {cargando ? 'Verificando…' : 'Verificar'}
          </BotonPrimario>

          <button
            type="button"
            className="link linkCentered"
            onClick={alReenviar}
            disabled={cargando || reenvio.restantes > 0}
          >
            {reenvio.restantes > 0 ? `Reenviar código (${reenvio.restantes} s)` : 'Reenviar código'}
          </button>

          <button type="button" className="link linkCentered" onClick={volverAlInicio}>
            Volver al inicio de sesión
          </button>
        </form>
      </PaginaAuth>
    )
  }

  return (
    <PaginaAuth titulo="Bienvenido" subtitulo="Ingresa a tu cuenta para continuar">
      <form className="form" onSubmit={alEnviar} noValidate>
        <label className="field">
          Correo electrónico
          <input
            type="email"
            value={email}
            onChange={(evento) => setEmail(evento.target.value)}
            autoComplete="username"
            required
          />
        </label>

        <CampoContrasena
          etiqueta="Contraseña"
          valor={password}
          onCambiar={setPassword}
          autoComplete="current-password"
          required
        />

        {error && (
          <p className="errorMessage" role="alert">
            {error}
          </p>
        )}

        <BotonPrimario type="submit" disabled={cargando}>
          {cargando ? 'Ingresando…' : 'Ingresar'}
        </BotonPrimario>

        <Link to="/recuperar-contrasena" className="link linkCentered">
          ¿Olvidaste tu contraseña?
        </Link>
      </form>
    </PaginaAuth>
  )
}
