# FleboSil · Enterprise Manager

Sistema de gestión empresarial (ERP) web de **FleboSil**. Reúne en un solo lugar la operación diaria de la empresa: ventas, compras, producción, inventario por sucursal, caja, catálogo, clientes y proveedores, recursos humanos y nómina, facturación electrónica (CFDI 4.0 vía PAC), contabilidad básica, reportes y usuarios con roles.

**Versión actual:** 1.0

- **Frontend:** `erp.flebosil.com` · **API:** `api.erp.flebosil.com` · **Correo:** `no-reply@notificaciones.flebosil.com`
- `flebosil.com` y `www.flebosil.com` quedan reservados para el sitio web y la tienda en línea; el DNS del dominio vive en Cloudflare.

> Aplicación de uso interno exclusivo de FleboSil: no es multiempresa, no tiene registro público de usuarios ni procesa pagos en línea.

## Contenido

- [Características principales](#características-principales)
- [Módulos](#módulos)
- [Roles y seguridad](#roles-y-seguridad)
- [Notificaciones](#notificaciones)
- [Tecnologías](#tecnologías)
- [Estructura](#estructura)
- [Desarrollo local](#desarrollo-local)
- [Pruebas y calidad](#pruebas-y-calidad)
- [Comandos de administración](#comandos-de-administración)
- [Producción](#producción)
- [Respaldos](#respaldos)
- [Reglas del dominio](#reglas-del-dominio)
- [Alcance](#alcance)
- [Licencia](#licencia)

## Características principales

- **Operación completa:** ventas con ticket en PDF, compras de producto o materia prima, producción basada en recetas e inventario por sucursal con traslados y ajustes.
- **Trazabilidad total:** cada cambio de existencias y de caja queda registrado como un movimiento; nada se edita ni se borra, se corrige con un movimiento inverso.
- **Facturación electrónica:** timbrado y cancelación de CFDI 4.0 a través de un PAC, descarga de XML y PDF, y complementos de pago.
- **Contabilidad básica:** catálogo de cuentas, libro diario generado automáticamente y balance de comprobación, listos para el contador externo.
- **Dashboard y reportes:** ganancias del día, semana y mes, ventas contra compras, productos y clientes principales.
- **Seguridad:** roles admin / operador validados en el servidor, verificación en dos pasos por correo y recuperación de contraseña con código.
- **Notificaciones:** alertas de stock y pendientes en la app, avisos inmediatos y resumen diario por correo.
- **Respaldos automáticos** semanales y cifrados, en la nube y en un equipo local.

## Módulos

| Módulo | Qué hace |
|---|---|
| Dashboard | Resumen de ganancias globales (día, semana, mes), ventas contra compras y accesos directos a nueva venta y nueva compra. |
| Ventas | Ventas por sucursal con filtros, ticket imprimible o en PDF y paso a facturación si el cliente tiene datos fiscales. |
| Compras | Compras de producto o materia prima hacia una sucursal destino, con costo unitario congelado. |
| Producción | Recetas por producto y producciones que consumen materia prima de la sucursal elegida. |
| Inventario | Existencias de productos y materia prima por sucursal, traslados, ajustes e historial de movimientos. |
| Catálogo | Productos, materia prima y categorías. |
| Terceros | Clientes (con datos fiscales opcionales) y proveedores. |
| RRHH | Empleados, departamentos, puestos, dependientes, contactos de emergencia y nómina. |
| Sucursales | Alta y edición de sucursales (unidades de inventario físico). |
| Caja | Movimientos de caja globales e ingresos o retiros manuales (solo admin). |
| Facturación | Timbrado, cancelación con motivo del SAT, XML/PDF y complementos de pago. |
| Contabilidad | Catálogo de cuentas, libro diario y balance de comprobación (solo admin). |
| Configuración fiscal | Datos fiscales de la empresa, conexión al PAC, series y folios (solo admin). |
| Reportes | Ventas, compras, productos y clientes principales, caja y facturación. |
| Usuarios | Altas, roles (admin / operador), verificación en dos pasos e historial de accesos. |
| Información de usuario | Datos y foto de perfil, contraseña, verificación en dos pasos y preferencias de avisos. |

Las sucursales solo separan el **inventario**. Caja, ganancias y personal son globales a la empresa.

## Roles y seguridad

- **Roles:** `admin` (acceso total) y `operador` (operación diaria; sin acceso a Caja, Contabilidad ni Configuración fiscal, y solo lectura en lo que administra el admin, como sucursales, empleados y usuarios). Los permisos los aplica el backend; el frontend solo oculta opciones.
- **Inicio de sesión:** correo y contraseña con JWT (access + refresh). Las cuentas las crea únicamente un administrador.
- **Verificación en dos pasos (2FA):** opcional por cuenta. Tras la contraseña se envía un código de 6 dígitos por correo (vigencia de 10 minutos, máximo 5 intentos). El navegador puede marcarse como de confianza durante 30 días. Códigos y dispositivos se guardan solo como hash HMAC (`DOS_PASOS_CLAVE`).
- **Recuperar contraseña:** código de 6 dígitos por correo, con límites de envíos e intentos por dirección.
- **Administrador protegido:** `admin@flebosil.com` siempre existe y no puede desactivarse ni perder su rol (ver [Usuario administrador](#usuario-administrador)).
- **Archivos fiscales:** los XML/PDF de facturas no tienen URL pública y la API key del PAC se guarda cifrada (`FISCAL_ENCRYPTION_KEY`).

## Notificaciones

- **Campana del header:** pendientes agrupados por tipo — stock mínimo por sucursal (productos y materia prima), ventas y compras por entregar, facturas pendientes y solicitudes de nómina.
- **Avisos inmediatos por correo** a los admins cuando se agota un producto o una materia prima, o cuando falla un timbrado.
- **Resumen diario por correo** a las 20:00 (Ciudad de México) con los pendientes del día; no se envía si no hay ninguno.
- Cada admin elige en *Información de usuario* si recibe el resumen diario y las alertas críticas.

## Tecnologías

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12, Django 6, Django REST Framework, JWT (simplejwt) |
| Base de datos | PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Query, React Router, Axios, Recharts |
| PDF y archivos | xhtml2pdf (tickets y facturas), openpyxl (carga inicial), cryptography (cifrado) |
| Pruebas | pytest + pytest-django · Vitest + React Testing Library |
| Calidad | Ruff · ESLint · TypeScript |
| Producción | Railway (backend, PostgreSQL, Volume, servicios cron) · Cloudflare Pages (frontend) · Resend (correo) · Cloudflare R2 (respaldos) |

## Estructura

```
code/
├── requirements.txt         dependencias de producción del backend
├── requirements-dev.txt     + pruebas y lint
├── .python-version          Python 3.12 (Railway)
├── backend/                 Django
│   ├── config/              settings, urls, wsgi
│   ├── core/                permisos, errores JSON, IP del cliente, PDF, correo por Resend
│   ├── apps/                una app por módulo (ventas, caja, inventario, notificaciones, …, respaldos)
│   ├── scripts/             respaldo local en Windows (PowerShell)
│   └── Dockerfile.respaldos imagen del trabajo programado de respaldos (pg_dump 16)
└── frontend/                React + Vite
    └── src/
        ├── api/             una función por endpoint
        ├── hooks/           React Query por entidad
        ├── context/         sesión del usuario
        ├── components/      comunes (Tabla, Modal, Paginacion, …) y layout (Header, Sidebar, Footer)
        ├── pages/           una carpeta por módulo
        └── index.css        tokens de diseño y clases globales
```

## Desarrollo local

### Requisitos

- Python 3.12 (por ejemplo, un entorno conda)
- PostgreSQL 16
- Node.js 22

### Backend

```bash
cd code/backend
pip install -r ../requirements-dev.txt
cp .env.example .env          # llenar SECRET_KEY, FISCAL_ENCRYPTION_KEY, DOS_PASOS_CLAVE, DB_*, ADMIN_PASSWORD
python manage.py migrate
python manage.py createcachetable
python manage.py asegurar_admin
python manage.py runserver    # http://localhost:8000
```

En `.env.example` se explica cada variable y cómo generar las claves. `SECRET_KEY`, `FISCAL_ENCRYPTION_KEY` y `DOS_PASOS_CLAVE` son obligatorias: sin ellas Django no arranca. Sin `EMAIL_HOST` ni `RESEND_API_KEY`, los correos (recuperación de contraseña, códigos de dos pasos, avisos) se imprimen en la consola.

### Frontend

```bash
cd code/frontend
npm install
cp .env.example .env          # VITE_API_URL=http://localhost:8000/api
npm run dev                   # http://localhost:5173
```

El backend acepta por defecto el origen `http://localhost:5173` (`CORS_ALLOWED_ORIGINS`).

### Usuario administrador

`admin@flebosil.com` siempre existe: `asegurar_admin` lo crea o lo restaura con la contraseña de `ADMIN_PASSWORD`. No se puede modificar ni desactivar desde la app ni desde el admin de Django; solo se pueden editar su nombre y su foto. Sus correos (códigos y avisos) llegan a `ADMIN_PROTEGIDO_CORREO_DESTINO` si está definida.

## Pruebas y calidad

```bash
# backend (code/backend)
pytest
ruff check .

# frontend (code/frontend)
npm run test
npm run lint
npx tsc -b
npm run build
```

## Comandos de administración

| Comando | Para qué |
|---|---|
| `asegurar_admin` | Crea o restaura el administrador protegido. Corre en cada despliegue. |
| `restablecer_dos_pasos <correo>` | Desactiva la verificación en dos pasos de una cuenta y olvida sus dispositivos de confianza. |
| `enviar_resumen_diario [--para <correo> …]` | Envía el resumen diario de pendientes a los admins (o solo a los correos de prueba). |
| `verificar_cancelaciones_facturacion` | Marca como canceladas las facturas cuyo plazo de 72 horas del SAT ya venció. |
| `importar_datos_iniciales --ventas <xlsx> --inventario <xlsx> --usuario <correo> [--simular]` | Carga histórica inicial en una base vacía. Todo o nada; con `--simular` deshace la carga al final. |
| `seed_movimientos` | Inserta movimientos de inventario de ejemplo en una base de desarrollo vacía. |
| `respaldar --destino r2\|local` | Respaldo cifrado de la base y rotación de los anteriores. |
| `restaurar_respaldo <archivo> --base <nombre>` | Restaura un respaldo en una base vacía. |
| `descifrar_respaldo <archivo> --salida <ruta>` | Descifra un respaldo de la base o de una factura. |
| `subir_facturas_pendientes [--descargar]` | Sube a R2 las facturas que falten, o las descarga a la carpeta local. |

Todos se corren con `python manage.py <comando>` desde `code/backend`.

## Producción

### Backend en Railway

- **Servicio:** root directory `code` (ahí están `requirements.txt` y `.python-version`; los comandos entran a `backend/`). La configuración se captura en el panel de Railway (Railway ya no lee `railway.json` en servicios nuevos). Un Volume montado en `/data` y PostgreSQL **16** en el mismo proyecto (fijar la etiqueta `:16` de la imagen: los respaldos usan `pg_dump` 16).
- **Pre-deploy command:** `sh -c 'cd backend && python manage.py migrate --noinput && python manage.py createcachetable && python manage.py asegurar_admin'`
- **Start command:** `sh -c 'cd backend && python manage.py collectstatic --noinput && python manage.py subir_facturas_pendientes && gunicorn config.wsgi --bind 0.0.0.0:$PORT --workers 2 --timeout 60 --access-logfile -'`
- **Healthcheck path:** `/salud/`. Railway espera a que responda antes de pasarle tráfico. Restart policy: on failure.
- **Variables:** las de `.env.example`, con valores de producción:
  - `DEBUG=False`
  - `ALLOWED_HOSTS=api.erp.flebosil.com`
  - `CSRF_TRUSTED_ORIGINS=https://api.erp.flebosil.com`
  - `CORS_ALLOWED_ORIGINS=https://erp.flebosil.com`
  - `URL_FRONTEND=https://erp.flebosil.com` (enlaces de los correos)
  - `NUM_PROXIES=1`
  - `DB_*` como referencias a Postgres (`${{Postgres.PGHOST}}`, …)
  - `MEDIA_ROOT`, `EMPLEADOS_FOTOS_ROOT` y `USUARIOS_FOTOS_ROOT` dentro de `/data`
  - `RESEND_API_KEY` y `DEFAULT_FROM_EMAIL`
  - `ADMIN_PASSWORD` fuerte, distinta a la local, y `ADMIN_PROTEGIDO_CORREO_DESTINO`
  - `SECRET_KEY`, `FISCAL_ENCRYPTION_KEY` y `DOS_PASOS_CLAVE` propias de producción
- **Dominio de la API:** `api.erp.flebosil.com` va en Cloudflare DNS como **DNS only** (nube gris). Es de dos niveles y el certificado gratuito de Cloudflare solo cubre uno; el certificado lo emite Railway.
- **Correo:** sale por la API HTTP de Resend, con `notificaciones.flebosil.com` verificado en Resend.

### Resumen diario (servicio cron en Railway)

Servicio aparte del mismo repositorio, con la misma configuración de build que el backend:

- **Start command:** `sh -c 'cd backend && python manage.py enviar_resumen_diario'`
- **Cron schedule:** `0 2 * * *` (02:00 UTC = 20:00 en la Ciudad de México). Restart policy never, sin healthcheck, sin dominio ni Volume.
- **Variables:** referencias a las del backend (`SECRET_KEY`, `FISCAL_ENCRYPTION_KEY`, `DOS_PASOS_CLAVE`, `DEBUG`, `DB_*`, `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL`, `URL_FRONTEND`, `ADMIN_PROTEGIDO_CORREO_DESTINO`).

### Frontend en Cloudflare Pages

- Root directory `code/frontend`, build `npm run build`, salida `dist`.
- Variable `VITE_API_URL=https://api.erp.flebosil.com/api`. Se lee al compilar: si cambia, hay que volver a desplegar.
- Dominio `erp.flebosil.com`. Pages sirve `index.html` en cualquier ruta, así que recargar `/ventas` funciona.

### Carga inicial de datos

Se corre desde un equipo local con los xlsx, que no están en el repositorio. Los `DB_*` apuntan a la conexión pública de la base de Railway, definidos solo en esa terminal y nunca en `.env`:

```bash
python manage.py importar_datos_iniciales --ventas "VENTAS 2025 - corregido.xlsx" \
  --inventario "INVENTARIO PRODUCTOS FleboSil - corregido.xlsx" --usuario admin@flebosil.com --simular
```

Si el resumen coincide, se vuelve a correr sin `--simular`.

## Respaldos

Cada **domingo a las 3:00** (hora de la Ciudad de México), la base se respalda cifrada con `RESPALDO_PASSWORD` en dos lugares:

1. **Cloudflare R2:** servicio programado de Railway con root `code`, `RAILWAY_DOCKERFILE_PATH=backend/Dockerfile.respaldos`, cron schedule `0 9 * * 0`, restart policy never y las mismas variables que el backend (incluida `DOS_PASOS_CLAVE`) más `R2_*` y `RESPALDO_AVISO_EMAIL`.
2. **Equipo local (Windows):** copiar `code/backend/.env.respaldo.example` a `.env.respaldo`, llenarlo y luego:
   ```powershell
   cd code\backend\scripts
   .\respaldar_local.ps1              # prueba manual; registro en <carpeta>\respaldos.log
   .\instalar_tarea_respaldo.ps1      # tarea semanal
   .\instalar_tarea_respaldo.ps1 -Pausar | -Reanudar | -Estado | -Ahora | -Quitar
   ```

**Qué se conserva:** los 12 respaldos semanales más recientes y el primero de cada mes durante 12 meses, en cada destino. Los XML y PDF de las facturas se copian cifrados a R2 al timbrarse y no rotan. Las fotos no se respaldan.

**Si un respaldo falla,** no se borra ninguno anterior y llega un aviso por correo.

> Guarda `RESPALDO_PASSWORD` en un gestor de contraseñas: sin ella, ningún respaldo se puede abrir.

**Restaurar** (siempre en una base nueva y vacía):

```bash
python manage.py restaurar_respaldo flebosil_AAAA-MM-DD_HHMM.dump.cifrado --base flebosil_restaurada
```

## Reglas del dominio

- **Movimientos que no se editan:** los de caja y de inventario nunca se editan ni se borran. Se corrigen con un movimiento inverso.
- **Existencias:** solo cambian a través de un movimiento de inventario (compra, venta, producción, traslado o ajuste). Las escrituras usan `select_for_update()` y `transaction.atomic()`.
- **Dinero y cantidades:** siempre `Decimal`.
- **Precios congelados:** el precio y el costo quedan fijos en el detalle de cada venta o compra.
- **Permisos y validación:** los permisos se revisan en el backend y los serializers de DRF son la única validación de entrada.
- **Errores de la API:** siempre en JSON `{"detail": "..."}`, también los 404 y 500 fuera de DRF.
- **Borrado lógico:** los catálogos se desactivan (`activo`) en vez de borrarse.
- **Secretos:** ninguna credencial va al repositorio (`.env`, `.env.respaldo`, respaldos y datos están en `.gitignore`).

## Alcance

- La emisión de CFDI depende de un PAC externo; el sistema no timbra por sí mismo.
- La contabilidad (libro diario y balance de comprobación) es un insumo para el contador externo: el sistema no genera estados financieros formales ni declaraciones fiscales.
- La caja registra efectivo y transferencias ya realizadas; no hay pagos en línea.
- La sucursal es solo una dimensión de inventario: no hay reportes de ganancias ni personal por sucursal.

## Licencia

Software propietario de uso interno de FleboSil. Todos los derechos reservados.
