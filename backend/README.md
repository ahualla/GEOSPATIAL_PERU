# GEOSPATIAL_PERU — Aula Virtual

Backend Flask inicial para matrículas, control de acceso, evaluaciones y certificados.

## Despliegue en Render
1. En Render, crea un Blueprint desde este repositorio y selecciona el archivo `render.yaml` de la raíz.
2. Render creará el servicio web y la base PostgreSQL definidos en el Blueprint.
3. Completa `ADMIN_EMAIL` y `ADMIN_PASSWORD` en las variables del servicio. Usa una contraseña larga y única.
4. Espera el deploy y comprueba `https://TU-SERVICIO.onrender.com/api/health`.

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
