import styles from './CampoCodigo.module.css'

export const LONGITUD_CODIGO = 6

interface CampoCodigoProps {
  valor: string
  onCambiar: (valor: string) => void
  etiqueta?: string
  autoFocus?: boolean
}

// Campo del código de 6 dígitos que enviamos por correo (recuperar
// contraseña, 004, y verificación en dos pasos, 003). Solo deja dígitos y
// acepta pegar el código completo aunque venga con espacios o guiones (por
// eso no usa `maxLength`, que recortaría el texto pegado antes de limpiarlo).
export function CampoCodigo({ valor, onCambiar, etiqueta = 'Código de 6 dígitos', autoFocus }: CampoCodigoProps) {
  return (
    <label className="field">
      {etiqueta}
      <input
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        className={styles.codeInput}
        value={valor}
        onChange={(evento) => onCambiar(evento.target.value.replace(/\D/g, '').slice(0, LONGITUD_CODIGO))}
        autoFocus={autoFocus}
        required
      />
    </label>
  )
}
