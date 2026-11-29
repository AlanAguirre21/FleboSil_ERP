import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { BotonPrimario } from '../../components/common/BotonPrimario'
import { CampoCodigo, LONGITUD_CODIGO } from '../../components/common/CampoCodigo'
import { CampoContrasena } from '../../components/common/CampoContrasena'
import { Icono } from '../../components/common/Icono'
import { Modal } from '../../components/common/Modal'
import { SelectorFotoPerfil } from '../../components/common/SelectorFotoPerfil'
import {
  DESCRIPCIONES_ROL,
  ETIQUETAS_ROL,
  type CambioFoto,
  type InformacionUsuarioFormulario,
  type PreferenciasCorreo,
  type Usuario,
} from '../../api/usuarios'
import {
  useActualizarMiInformacion,
  useActualizarPreferenciasCorreo,
  useUsuarioActual,
} from '../../hooks/useUsuarioActual'
import { useCuentaRegresiva } from '../../hooks/useCuentaRegresiva'
import {
  useActivarDosPasos,
  useDesactivarDosPasos,
  useDispositivosConfianza,
  useRevocarDispositivosConfianza,
  useSolicitarActivacionDosPasos,
} from '../../hooks/useDosPasos'
import styles from './InformacionUsuario.module.css'

interface ErrorGuardarInformacion {
  detail?: string
  username?: string[]
  email?: string[]
  first_name?: string[]
  last_name?: string[]
  rol_usuario?: string[]
  foto_usuario?: string[]
}

function extraerMensajeError(err: unknown): string {
  const datos =
    err && typeof err === 'object' && 'response' in err
      ? (err as { response?: { data?: ErrorGuardarInformacion } }).response?.data
      : undefined
  return (
    datos?.detail ??
    datos?.username?.[0] ??
    datos?.email?.[0] ??
    datos?.first_name?.[0] ??
    datos?.last_name?.[0] ??
    datos?.rol_usuario?.[0] ??
    datos?.foto_usuario?.[0] ??
    'No se pudo guardar la información. Intenta de nuevo.'
  )
}

const CAMPOS: (keyof InformacionUsuarioFormulario)[] = ['username', 'email', 'first_name', 'last_name', 'rol_usuario']

// Valores guardados con la misma forma que el formulario: `rol_usuario` solo
// viaja si el usuario es admin (el backend lo rechaza para operador).
function valoresDe(usuario: Usuario): InformacionUsuarioFormulario {
  return {
    username: usuario.username,
    email: usuario.email,
    first_name: usuario.first_name,
    last_name: usuario.last_name,
    ...(usuario.rol === 'admin' ? { rol_usuario: usuario.rol } : {}),
  }
}

export function InformacionUsuario() {
  const { data: usuario, isLoading } = useUsuarioActual()
  const actualizar = useActualizarMiInformacion()

  const [valores, setValores] = useState<InformacionUsuarioFormulario>({
    username: '', email: '', first_name: '', last_name: '',
  })
  const [usuarioIdCargado, setUsuarioIdCargado] = useState<number | null>(null)
  const [errorFormulario, setErrorFormulario] = useState('')
  const [confirmando, setConfirmando] = useState(false)
  const [errorConfirmacion, setErrorConfirmacion] = useState('')
  const [exito, setExito] = useState(false)
  // Fotografía: `undefined` sin cambio, archivo nuevo o `null` para quitarla.
  // Se guarda con el resto del formulario, por la misma confirmación.
  const [cambioFoto, setCambioFoto] = useState<CambioFoto | undefined>(undefined)

  const esAdmin = usuario?.rol === 'admin'

  // Precarga el formulario una sola vez, cuando `usuario` llega por primera
  // vez — ajustar estado durante el render (en vez de en un `useEffect`)
  // evita el render extra que produciría un efecto, y sigue sin pisar
  // ediciones en curso ante un refetch posterior en segundo plano.
  if (usuario && usuario.id !== usuarioIdCargado) {
    setUsuarioIdCargado(usuario.id)
    setValores(valoresDe(usuario))
  }

  const valoresGuardados = usuario ? valoresDe(usuario) : null
  const hayCambios =
    valoresGuardados !== null &&
    (cambioFoto !== undefined || CAMPOS.some((campo) => valores[campo] !== valoresGuardados[campo]))

  // Un admin que se cambia a operador pierde los módulos de admin al guardar.
  const seDegrada = esAdmin && valores.rol_usuario === 'operador'

  function actualizarCampo(campo: keyof InformacionUsuarioFormulario, valor: string) {
    setExito(false)
    setValores((v) => ({ ...v, [campo]: valor }))
  }

  function cambiarFoto(cambio: CambioFoto | undefined) {
    setExito(false)
    setCambioFoto(cambio)
  }

  function descartarCambios() {
    if (!valoresGuardados) return
    setValores(valoresGuardados)
    setCambioFoto(undefined)
    setErrorFormulario('')
    setExito(false)
  }

  function alEnviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setErrorFormulario('')

    if (!valores.username.trim() || !valores.email.trim() || !valores.first_name.trim() || !valores.last_name.trim()) {
      setErrorFormulario('Completa nombre de usuario, correo electrónico, nombre(s) y apellidos.')
      return
    }

    setErrorConfirmacion('')
    setConfirmando(true)
  }

  function cancelarConfirmacion() {
    setConfirmando(false)
  }

  async function confirmarGuardar() {
    setErrorConfirmacion('')
    try {
      // Sin cambio de fotografía, la petición es la misma de siempre.
      await actualizar.mutateAsync(cambioFoto === undefined ? valores : { ...valores, foto_usuario: cambioFoto })
      setConfirmando(false)
      setCambioFoto(undefined)
      setExito(true)
    } catch (err) {
      setErrorConfirmacion(extraerMensajeError(err))
    }
  }

  const rolGuardado = usuario?.rol ?? 'operador'
  // Para admin, la descripción sigue al valor elegido en el selector.
  const rolDescrito = esAdmin ? (valores.rol_usuario ?? rolGuardado) : rolGuardado

  return (
    <div className="page">
      <div className="pageHeader">
        <div className="pageHeading">
          <h1 className="pageTitle">Información de Usuario</h1>
          <p className="pageHint">Consulta y actualiza los datos de tu cuenta.</p>
        </div>
      </div>

      {isLoading || !usuario ? (
        <p>Cargando información…</p>
      ) : (
        <>
          <section className={styles.profileHeader} aria-label="Perfil">
            <SelectorFotoPerfil
              nombre={usuario.nombre}
              fotoGuardada={usuario.foto_usuario}
              cambio={cambioFoto}
              onCambiar={cambiarFoto}
              tono="marca"
            >
              <p className={styles.profileName}>{usuario.nombre}</p>
              <p className={styles.profileMeta}>{`@${usuario.username} · ${ETIQUETAS_ROL[usuario.rol]}`}</p>
            </SelectorFotoPerfil>
          </section>

          <form onSubmit={alEnviar} noValidate>
            <FilaAjustes titulo="Datos personales" descripcion="Tu nombre como lo ven los demás usuarios del sistema.">
              <div className="formGrid">
                <label className="field">
                  Nombre(s)
                  <input
                    type="text"
                    value={valores.first_name}
                    onChange={(evento) => actualizarCampo('first_name', evento.target.value)}
                    required
                  />
                </label>

                <label className="field">
                  Apellidos
                  <input
                    type="text"
                    value={valores.last_name}
                    onChange={(evento) => actualizarCampo('last_name', evento.target.value)}
                    placeholder="Paterno y materno"
                    required
                  />
                </label>
              </div>
            </FilaAjustes>

            <FilaAjustes titulo="Cuenta" descripcion="Los datos con los que te identificas en el sistema.">
              <div className="formGrid">
                <label className="field">
                  Nombre de usuario
                  <input
                    type="text"
                    value={valores.username}
                    onChange={(evento) => actualizarCampo('username', evento.target.value)}
                    required
                  />
                </label>

                <div className="field">
                  <label className="field">
                    Correo electrónico
                    <input
                      type="email"
                      value={valores.email}
                      onChange={(evento) => actualizarCampo('email', evento.target.value)}
                      aria-describedby="ayuda-correo"
                      required
                    />
                  </label>
                  <span id="ayuda-correo" className="fieldHint">
                    Con este correo inicias sesión y recibes el código para cambiar tu contraseña.
                  </span>
                </div>
              </div>
            </FilaAjustes>

            <FilaAjustes titulo="Seguridad" descripcion="Cómo proteges el acceso a tu cuenta.">
              <div className={styles.securityRow}>
                <div className={styles.securityText}>
                  <span className={styles.securityTitle}>Contraseña</span>
                  <span className="fieldHint">Se cambia con un código que enviamos a tu correo.</span>
                </div>
                <Link to="/recuperar-contrasena" className="link">
                  <Icono nombre="candado" tamano={14} />
                  Cambiar contraseña
                </Link>
              </div>

              <VerificacionDosPasos usuario={usuario} />
            </FilaAjustes>

            <FilaAjustes titulo="Rol y acceso" descripcion="Qué puedes hacer en el sistema según tu rol.">
              {esAdmin ? (
                <div className="field">
                  <label className="field">
                    Rol
                    <select
                      value={valores.rol_usuario}
                      onChange={(evento) => actualizarCampo('rol_usuario', evento.target.value)}
                      aria-describedby={seDegrada ? 'descripcion-rol aviso-rol' : 'descripcion-rol'}
                    >
                      <option value="admin">Administrador</option>
                      <option value="operador">Operador</option>
                    </select>
                  </label>
                  <span id="descripcion-rol" className="fieldHint">
                    {DESCRIPCIONES_ROL[rolDescrito]}
                  </span>
                  {seDegrada && (
                    <span id="aviso-rol" className="fieldWarning">
                      Al guardar perderás el acceso a Caja, Recursos Humanos, Usuarios, Contabilidad y Configuración
                      Fiscal.
                    </span>
                  )}
                </div>
              ) : (
                <div className="field">
                  Rol
                  <span className="status statusNeutral">{ETIQUETAS_ROL[rolGuardado]}</span>
                  <span className="fieldHint">{DESCRIPCIONES_ROL[rolDescrito]}</span>
                </div>
              )}

              <div className="field">
                <span>{`Módulos con acceso (${usuario.modulos.length})`}</span>
                {usuario.modulos.length === 0 ? (
                  <span className="emptyState">—</span>
                ) : (
                  <ul className={styles.moduleList}>
                    {usuario.modulos.map((modulo) => (
                      <li key={modulo.slug} className="status statusNeutral">
                        {modulo.nombre}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </FilaAjustes>

            <div className={styles.saveArea}>
              {errorFormulario && (
                <p className="errorMessage" role="alert">
                  {errorFormulario}
                </p>
              )}

              {exito && (
                <p className="successMessage" role="status">
                  Tu información se actualizó correctamente.
                </p>
              )}

              <div className={styles.saveBar}>
                <span className={styles.saveNote}>{hayCambios ? 'Tienes cambios sin guardar' : ''}</span>
                <div className={styles.saveActions}>
                  {hayCambios && (
                    <button type="button" className="actionLink" onClick={descartarCambios}>
                      Descartar cambios
                    </button>
                  )}
                  <BotonPrimario type="submit">Guardar cambios</BotonPrimario>
                </div>
              </div>
            </div>
          </form>

          {esAdmin && <AvisosCorreo usuario={usuario} />}
        </>
      )}

      <Modal titulo="¿Estás seguro?" abierto={confirmando} onCerrar={cancelarConfirmacion}>
        <p className="confirmText">
          ¿Confirmas que quieres guardar los cambios en tu información de usuario?
        </p>

        {errorConfirmacion && (
          <p className="errorMessage" role="alert">
            {errorConfirmacion}
          </p>
        )}

        <div className="formActions">
          <BotonPrimario variante="secundario" onClick={cancelarConfirmacion}>
            Cancelar
          </BotonPrimario>
          <BotonPrimario onClick={confirmarGuardar} disabled={actualizar.isPending}>
            {actualizar.isPending ? 'Guardando…' : 'Confirmar'}
          </BotonPrimario>
        </div>
      </Modal>
    </div>
  )
}

// Fila de ajustes: título y explicación a la izquierda, tarjeta a la derecha
// (mismo marcado que en Configuración Fiscal; las clases son globales).
function FilaAjustes({ titulo, descripcion, children }: { titulo: string; descripcion: string; children: ReactNode }) {
  return (
    <section className="settingsRow">
      <div className="settingsIntro">
        <h2 className="sectionTitle">{titulo}</h2>
        <p className="settingsDescription">{descripcion}</p>
      </div>
      <div className="card">{children}</div>
    </section>
  )
}

function mensajeErrorDosPasos(err: unknown, porDefecto: string): string {
  const datos =
    err && typeof err === 'object' && 'response' in err
      ? (err as { response?: { data?: { detail?: string; password?: string[]; codigo?: string[] } } }).response?.data
      : undefined
  return datos?.detail ?? datos?.password?.[0] ?? datos?.codigo?.[0] ?? porDefecto
}

function formatearFecha(fecha: string): string {
  return new Date(fecha).toLocaleDateString('es-MX', { dateStyle: 'medium' })
}

const SEGUNDOS_REENVIO = 60

// Verificación en dos pasos por correo (003, "Actualización: verificación en
// dos pasos (2FA) por correo"). Opcional: cada usuario la activa (contraseña +
// código enviado a su correo) o la desactiva (contraseña). Los modales van con
// su propio <form>; como React propaga los eventos a través del portal, cada
// envío se detiene ahí para no disparar el "Guardar cambios" del perfil.
function VerificacionDosPasos({ usuario }: { usuario: Usuario }) {
  const activo = usuario.dos_pasos_activo
  const dispositivos = useDispositivosConfianza(activo)
  const solicitar = useSolicitarActivacionDosPasos()
  const activar = useActivarDosPasos()
  const desactivar = useDesactivarDosPasos()
  const revocar = useRevocarDispositivosConfianza()
  const reenvio = useCuentaRegresiva(SEGUNDOS_REENVIO)

  const [modal, setModal] = useState<'activar' | 'desactivar' | null>(null)
  const [paso, setPaso] = useState<'contrasena' | 'codigo'>('contrasena')
  const [password, setPassword] = useState('')
  const [codigo, setCodigo] = useState('')
  const [correoEnmascarado, setCorreoEnmascarado] = useState('')
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState<{ tipo: 'exito' | 'error'; texto: string } | null>(null)

  function abrir(tipo: 'activar' | 'desactivar') {
    setModal(tipo)
    setPaso('contrasena')
    setPassword('')
    setCodigo('')
    setError('')
    setMensaje(null)
  }

  function cerrar() {
    setModal(null)
    setPassword('')
    setCodigo('')
  }

  async function enviarCodigo() {
    setError('')
    try {
      const respuesta = await solicitar.mutateAsync(password)
      setCorreoEnmascarado(respuesta.correo_enmascarado)
      setPaso('codigo')
      reenvio.iniciar()
    } catch (err) {
      setError(mensajeErrorDosPasos(err, 'No pudimos enviar el código. Intenta de nuevo.'))
    }
  }

  async function alEnviarContrasena(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    evento.stopPropagation()
    if (!password) {
      setError('Ingresa tu contraseña.')
      return
    }
    if (modal === 'activar') {
      await enviarCodigo()
      return
    }
    setError('')
    try {
      await desactivar.mutateAsync(password)
      cerrar()
      setMensaje({ tipo: 'exito', texto: 'Desactivaste la verificación en dos pasos.' })
    } catch (err) {
      setError(mensajeErrorDosPasos(err, 'No se pudo desactivar. Intenta de nuevo.'))
    }
  }

  async function alEnviarCodigo(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    evento.stopPropagation()
    if (codigo.length !== LONGITUD_CODIGO) {
      setError('Ingresa el código de 6 dígitos.')
      return
    }
    setError('')
    try {
      await activar.mutateAsync(codigo)
      cerrar()
      setMensaje({ tipo: 'exito', texto: 'Activaste la verificación en dos pasos.' })
    } catch (err) {
      setError(mensajeErrorDosPasos(err, 'Código incorrecto o vencido.'))
    }
  }

  function olvidarDispositivos() {
    setMensaje(null)
    revocar.mutate(undefined, {
      onSuccess: () => setMensaje({ tipo: 'exito', texto: 'Olvidamos todos tus dispositivos de confianza.' }),
      onError: () => setMensaje({ tipo: 'error', texto: 'No se pudieron olvidar los dispositivos. Intenta de nuevo.' }),
    })
  }

  const listaDispositivos = dispositivos.data ?? []

  return (
    <>
      {/* Mismo interruptor que "Avisos por correo", pero atado al estado
          guardado: moverlo solo abre la confirmación (contraseña, y código al
          activar); cambia cuando el backend lo confirma. */}
      <label className={styles.notificationOption}>
        <span className={styles.notificationText}>
          <span className={styles.notificationTitle}>Verificación en dos pasos</span>
          <span className="fieldHint">
            {activo
              ? `Activada: al iniciar sesión te pedimos un código que enviamos a ${usuario.email}.`
              : 'Desactivada. Actívala para pedir, además de tu contraseña, un código enviado a tu correo.'}
          </span>
        </span>
        <input
          type="checkbox"
          role="switch"
          className="switch"
          checked={activo}
          onChange={() => abrir(activo ? 'desactivar' : 'activar')}
        />
      </label>

      {activo && (
        <div className={styles.securityRow}>
          <div className={styles.securityText}>
            <span className={styles.securityTitle}>{`Dispositivos de confianza (${listaDispositivos.length})`}</span>
            {listaDispositivos.length === 0 ? (
              <span className="fieldHint">
                Ninguno. Al verificar el código puedes marcar el dispositivo para no pedirlo durante 30 días.
              </span>
            ) : (
              <ul className={styles.deviceList}>
                {listaDispositivos.map((dispositivo) => (
                  <li key={dispositivo.id} className="fieldHint">
                    {`${dispositivo.descripcion || 'Navegador'} · desde el ${formatearFecha(dispositivo.creado_en)}`}
                    {dispositivo.actual && <span className="status statusPrimary">Este dispositivo</span>}
                  </li>
                ))}
              </ul>
            )}
          </div>
          {listaDispositivos.length > 0 && (
            <button type="button" className="dangerActionLink" onClick={olvidarDispositivos} disabled={revocar.isPending}>
              Olvidar todos los dispositivos
            </button>
          )}
        </div>
      )}

      {mensaje && (
        <p className={mensaje.tipo === 'exito' ? 'successMessage' : 'errorMessage'} role={mensaje.tipo === 'exito' ? 'status' : 'alert'}>
          {mensaje.texto}
        </p>
      )}

      <Modal
        titulo={modal === 'desactivar' ? 'Desactivar verificación en dos pasos' : 'Activar verificación en dos pasos'}
        abierto={modal !== null}
        onCerrar={cerrar}
      >
        {paso === 'contrasena' ? (
          <form className="form" onSubmit={alEnviarContrasena} noValidate>
            <p className="confirmText">
              {modal === 'desactivar'
                ? 'Tu cuenta volverá a pedir solo correo y contraseña, y olvidaremos tus dispositivos de confianza. Confirma tu contraseña para continuar.'
                : `Confirma tu contraseña y te enviaremos un código a ${usuario.email} para comprobar que recibes nuestros correos.`}
            </p>
            <CampoContrasena
              etiqueta="Contraseña actual"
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
            <div className="formActions">
              <BotonPrimario type="button" variante="secundario" onClick={cerrar}>
                Cancelar
              </BotonPrimario>
              {modal === 'desactivar' ? (
                <BotonPrimario type="submit" variante="peligro" disabled={desactivar.isPending}>
                  {desactivar.isPending ? 'Desactivando…' : 'Desactivar'}
                </BotonPrimario>
              ) : (
                <BotonPrimario type="submit" disabled={solicitar.isPending}>
                  {solicitar.isPending ? 'Enviando…' : 'Enviar código'}
                </BotonPrimario>
              )}
            </div>
          </form>
        ) : (
          <form className="form" onSubmit={alEnviarCodigo} noValidate>
            <p className="confirmText">{`Enviamos un código de 6 dígitos a ${correoEnmascarado}. Vence en 10 minutos.`}</p>
            <CampoCodigo valor={codigo} onCambiar={setCodigo} autoFocus />
            {error && (
              <p className="errorMessage" role="alert">
                {error}
              </p>
            )}
            <button
              type="button"
              className="link linkCentered"
              onClick={enviarCodigo}
              disabled={solicitar.isPending || reenvio.restantes > 0}
            >
              {reenvio.restantes > 0 ? `Reenviar código (${reenvio.restantes} s)` : 'Reenviar código'}
            </button>
            <div className="formActions">
              <BotonPrimario type="button" variante="secundario" onClick={cerrar}>
                Cancelar
              </BotonPrimario>
              <BotonPrimario type="submit" disabled={activar.isPending || codigo.length !== LONGITUD_CODIGO}>
                {activar.isPending ? 'Activando…' : 'Activar'}
              </BotonPrimario>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}

const OPCIONES_AVISOS:{ campo: keyof PreferenciasCorreo; etiqueta: string; ayuda: string }[] = [
  {
    campo: 'recibe_resumen_diario',
    etiqueta: 'Resumen diario',
    ayuda: 'Todos los pendientes de la campana, cada día a las 20:00.',
  },
  {
    campo: 'recibe_alertas_criticas',
    etiqueta: 'Avisos inmediatos',
    ayuda: 'Al momento: un producto o materia prima agotados y una factura que falla al timbrar.',
  },
]

// Avisos por correo del admin (001, "Actualización: centro de notificaciones y
// avisos por correo"). Cada interruptor se guarda al cambiarlo, sin pasar por
// "Guardar cambios": es la convención de los ajustes de notificaciones.
function AvisosCorreo({ usuario }: { usuario: Usuario }) {
  const actualizar = useActualizarPreferenciasCorreo()
  const [mensaje, setMensaje] = useState<{ tipo: 'exito' | 'error'; texto: string } | null>(null)

  const cambiar = (campo: keyof PreferenciasCorreo, valor: boolean) => {
    setMensaje(null)
    actualizar.mutate(
      { [campo]: valor },
      {
        onSuccess: () => setMensaje({ tipo: 'exito', texto: 'Preferencia guardada.' }),
        onError: () => setMensaje({ tipo: 'error', texto: 'No se pudo guardar la preferencia. Inténtalo de nuevo.' }),
      },
    )
  }

  return (
    <FilaAjustes
      titulo="Avisos por correo"
      descripcion={`Se envían a ${usuario.email}. Puedes desactivar cualquiera de los dos.`}
    >
      <div className={styles.notificationOptions}>
        {OPCIONES_AVISOS.map((opcion) => (
          <label key={opcion.campo} className={styles.notificationOption}>
            <span className={styles.notificationText}>
              <span className={styles.notificationTitle}>{opcion.etiqueta}</span>
              <span className="fieldHint">{opcion.ayuda}</span>
            </span>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={usuario[opcion.campo]}
              disabled={actualizar.isPending}
              onChange={(evento) => cambiar(opcion.campo, evento.target.checked)}
            />
          </label>
        ))}
      </div>
      {mensaje && (
        <p className={mensaje.tipo === 'exito' ? 'successMessage' : 'errorMessage'} role={mensaje.tipo === 'exito' ? 'status' : 'alert'}>
          {mensaje.texto}
        </p>
      )}
    </FilaAjustes>
  )
}
