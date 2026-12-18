# GEOSPATIAL_PERU — Aula Virtual

Backend Flask inicial para matrículas, control de acceso, evaluaciones y certificados.

## Despliegue en Render
1. Crea una base de datos PostgreSQL gratuita en [Neon](https://neon.tech/). Copia la cadena de conexión **pooled** (incluye `sslmode=require`). Neon Free ofrece 1 GB por proyecto y 100 CU-horas/mes; el cómputo se suspende tras 5 minutos sin actividad, pero los datos no se eliminan por inactividad. Revisa los límites antes de matricular alumnos.
2. En Render, crea un Blueprint desde este repositorio y selecciona el archivo `render.yaml` de la raíz.
3. Cuando Render lo solicite, configura `DATABASE_URL` con la cadena pooled de Neon, `ADMIN_EMAIL` con tu correo y `ADMIN_PASSWORD` con una contraseña larga y única.
4. Render generará `JWT_SECRET_KEY` automáticamente.
5. Espera el deploy y comprueba `https://TU-SERVICIO.onrender.com/api/health`.

**Importante:** no utilices la base PostgreSQL Free de Render para datos académicos a largo plazo: las bases gratuitas de Render expiran a los 30 días. Neon Free evita ese vencimiento, aunque tiene cuotas y no sustituye copias de seguridad periódicas.

## Variables
- `DATABASE_URL`: conexión PostgreSQL (Render la inyecta).
- `JWT_SECRET_KEY`: clave JWT segura (Render la genera).
- `ADMIN_EMAIL`, `ADMIN_PASSWORD`: credenciales del primer administrador.
- `CORS_ORIGINS`: orígenes autorizados separados por comas.

## Reglas implementadas
- Nota aprobatoria: 13/20.
- Certificado: elegible 5 días calendario después de aprobar el examen.
- Desaprobado: queda bloqueado hasta que un administrador autorice un nuevo intento.
- Matrícula y acceso: el alumno solicita matrícula; un administrador valida el pago antes de habilitar el aula.
- Verificación pública de certificados mediante código único.

## API principal
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/courses`, `POST /api/enrollments`, `GET /api/my/enrollments`
- `GET /api/enrollments/{id}/lessons`, `GET /api/enrollments/{id}/exam`
- `POST /api/enrollments/{id}/exam/submit`, `GET /api/certificates/{id}`
- Administración (JWT con rol admin): `GET /api/admin/enrollments`, `POST /api/admin/enrollments/{id}/approve`, `POST /api/admin/enrollments/{id}/authorize-retake`, `POST /api/admin/lessons`, `POST /api/admin/questions`

## Importante antes de abrir matrículas
Este primer backend no procesa tarjetas ni confirma transferencias automáticamente: el pago se revisa manualmente desde administración. Tampoco incluye aún un panel visual de administración ni contenido didáctico cargado; los endpoints permiten registrar lecciones y preguntas. No publiques credenciales en GitHub.


## Evaluaciones ponderadas y recursos multimedia

La rama de actualización incorpora cuestionarios por sesión y examen final:

- Los cuestionarios de clase se registran una vez por sesión. Desaprobar uno no bloquea el avance.
- Para habilitar el examen final deben haberse enviado los cuestionarios publicados de las sesiones que tengan evaluación.
- El promedio de cuestionarios representa el 75% y la mejor nota del examen final representa el 25%.
- La nota mínima aprobatoria es 13/20 sobre la nota final ponderada.
- El examen final tiene dos intentos; se conserva la nota más alta. Si se agotan, administración puede autorizar un intento adicional.
- Los archivos de preguntas admiten PNG/JPG/WEBP, MP4, PDF, TXT, PY, R y CSV. MP4 hasta 100 MB; otros recursos hasta 25 MB. Se almacenan en S3 compatible, nunca en GitHub.
- Las respuestas correctas se mantienen en el backend y no se incluyen en los payloads del estudiante.

### Notificaciones por correo

Para avisar al administrador cuando un alumno aprueba, configura en Render:

- `SMTP_HOST`
- `SMTP_PORT` (587 por defecto)
- `SMTP_USER`
- `SMTP_PASSWORD`
- `SMTP_FROM` (opcional; por defecto usa SMTP_USER)
- `ADMIN_NOTIFICATION_EMAIL` (por defecto `proyectos.ing.ambientales@gmail.com`)

Sin SMTP configurado, el flujo académico sigue funcionando, pero el aviso no se envía y queda registrado en los logs.

### Migración

Al iniciar, la API agrega de forma aditiva las columnas nuevas de `exam_question` y `exam_attempt`; las preguntas antiguas se conservan como examen final. Antes de desplegar en producción, realiza una copia de seguridad de PostgreSQL.
