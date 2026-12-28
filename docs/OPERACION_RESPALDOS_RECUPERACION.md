# Operación, respaldos y recuperación de AquaConta Next

## Entorno productivo

- Aplicación: https://aquaconta-next-web-v2.onrender.com
- API: https://aquaconta-next-api-v2.onrender.com
- Base de datos: Neon PostgreSQL, rama principal \`main\`.
- No se utiliza staging ni una segunda base de datos para validar cambios.
- La base conserva una sola empresa por instalación; \`business_id\` sigue existiendo como límite interno de propiedad y seguridad.

## Estado de respaldos comprobado el 28 de diciembre de 2026

- La retención de historial de Neon está configurada en 21.600 segundos (6 horas).
- El proyecto no tiene habilitada la creación de horarios automáticos de snapshots.
- Existe un snapshot manual llamado \`aquaconta-restore-validation-2026-12-24\`.
- Se extendió su vencimiento hasta el 28 de enero de 2027 a las 16:55:13 UTC.
- Neon rechazó crear un segundo snapshot porque se alcanzó el límite de snapshots del proyecto.
- No se eliminó el snapshot existente para forzar otro respaldo.
- No se ha ejecutado una restauración destructiva sobre la rama productiva.

**Conclusión:** existe un punto de recuperación manual conservado, pero no hay respaldo automático diario habilitado. La retención de seis horas no sustituye un respaldo externo.

## Respaldo manual completo

Se incorpora \`scripts/backup-aquaconta.ps1\`.

Requisitos:
1. PostgreSQL client tools instaladas (\`pg_dump\` y \`pg_restore\`).
2. Obtener la cadena de conexión de producción desde el gestor de secretos de Neon.
3. Definirla solo en la sesión local de PowerShell:

\`\`\`powershell
$env:DATABASE_URL = "<cadena de conexión de Neon>"
.\scripts\backup-aquaconta.ps1
\`\`\`

El script:
- genera un archivo PostgreSQL en formato custom;
- guarda el archivo fuera del repositorio, en \`$HOME\\AquaContaBackups\`;
- verifica que \`pg_restore --list\` pueda leer el archivo;
- calcula SHA-256;
- no imprime la cadena de conexión;
- no restaura ni modifica la base de datos.

Después de generarlo, copia el archivo a almacenamiento externo cifrado y conserva el hash SHA-256. No guardes respaldos ni credenciales dentro de GitHub.

## Recuperación

### Verificación sin modificar producción

\`\`\`powershell
pg_restore --list "$HOME\\AquaContaBackups\\aquaconta-<fecha>.dump"
Get-FileHash "$HOME\\AquaContaBackups\\aquaconta-<fecha>.dump" -Algorithm SHA256
\`\`\`

### Recuperación desde un snapshot de Neon

Utiliza el snapshot identificado en la consola de Neon y confirma cuidadosamente la rama de destino y la hora del snapshot. Una restauración sobre la rama principal puede reemplazar datos posteriores al punto elegido.

### Recuperación desde un respaldo pg_dump

La restauración completa con \`pg_restore --clean --if-exists\` puede eliminar o reemplazar objetos existentes. No debe ejecutarse contra producción sin:
- confirmar explícitamente el archivo y la base destino;
- verificar el hash y el listado del archivo;
- detener escrituras de la aplicación;
- contar con autorización expresa para la restauración;
- comprobar después las migraciones, saldos, movimientos, préstamos, distribuciones e integración.

No se ejecuta ninguna restauración automáticamente.

## Cierre operativo pendiente

- Habilitar snapshots automáticos cuando el plan de Neon lo permita.
- Generar un nuevo snapshot manual al liberarse el límite del proyecto.
- Ejecutar y conservar un respaldo externo completo antes de cualquier migración estructural.
- Realizar una restauración controlada únicamente cuando exista autorización y una ventana de mantenimiento.
