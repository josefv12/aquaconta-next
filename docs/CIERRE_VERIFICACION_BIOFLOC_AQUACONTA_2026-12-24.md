# Cierre de verificación Biofloc–AquaConta — 2026-12-24

## Estado comprobado

- Commit de main: `4eae495baad9416d3da82e05e2abb0739750ab6e`.
- GitHub Actions push run #401: SUCCESS; backend y frontend concluidos.
- Render API y Web: LIVE en `4eae495`.
- Neon main: proyecto `aquaconta-next`, base `aquaconta`, branch `br-bitter-rice-bm9lr63f`; 28 migraciones aplicadas (0001–0028).
- Sincronización posterior al despliegue: ejecución `12cbf76d-7d00-4aa7-a4db-b15715d9d49c`, SUCCESS, 10 registros leídos y escritos, sin error.
- Espejo activo: 1 lote, 1 snapshot de costos, 8 registros de inventario.
- Detalle de costos recibido: 336 líneas, suma COP 1.136.837,90; coincide con `costo_directo_lote`.
- Conciliaciones de inventario Biofloc: bicarbonato 20,9400 kg, melaza 151,2500 kg, probiótico 0,3957 kg y sal marina 29,6900 kg; diferencia cero en las cuatro.
- Costos directos por mes (fechas America/Bogota): octubre COP 449.465,50; noviembre COP 285.421,20; diciembre COP 401.951,20.
- Sin gastos manuales duplicados en categorías Alimento/Alevinos/Insumos de biofloc; sin gastos productivos sin asignar en la consulta actual.
- Gastos compartidos publicados y asignados: COP 180.000 (COP 30.000 mano de obra, COP 50.000 energía, COP 100.000 energía), 100% a LT-0000-20261014.
- La sincronización actual lee lotes, detalle analítico/costos e inventario. Las categorías históricas (8) y compras (3) permanecen como snapshots anteriores y no forman parte del conjunto de 3 colecciones de esta sincronización; no afirmar que se refrescan en cada corrida.
- Saldos calculados desde movimientos registrados: caja COP 50.000; banco COP 48.055; total COP 98.055. En ambas cuentas opening_balance=0 y opening_date=2026-10-14, con first_movement=2026-10-14. El indicador configurado=true solo significa que alguien guardó ese valor, no prueba su correspondencia con extractos o conteo real.
- Existen 6 movimientos financieros (4 pagados y 2 parciales); no existen transacciones canceladas ni movimientos revertidos en el corte consultado.
- El movimiento de COP 200.000 “capital de energia” sigue clasificado como ingreso y no se reclasificó.
- Snapshot manual de recuperación `aquaconta-restore-validation-2026-12-24` verificado previamente; vence 2026-12-31 17:00 UTC. No hay programación de snapshots (schedule vacío); el intento de activarla falló porque la creación de horarios no está habilitada en este proyecto.

## Límites restantes

1. No se hicieron cambios de datos a la clasificación de COP 200.000 ni a saldos iniciales. Hace falta confirmación contra soporte/realidad.
2. No se configuró sincronización programada. Las credenciales globales de Biofloc se vinculan por `BIOFLOC_AQUACONTA_BUSINESS_ID`; el trabajo programado debe mantener aislamiento tenant y no debe ponerse a copiar datos entre empresas.
3. La prueba de sincronización productiva está confirmada a nivel de ejecución y snapshot en Neon. No se ejecutó una sesión E2E autenticada completa en el navegador; el endpoint de resumen financiero requiere token de usuario.
4. No se creó una segunda empresa real ni se hicieron operaciones de humo que alteren saldos.
5. Los snapshots automáticos no están disponibles para este proyecto; el snapshot manual debe conservarse fuera de su vencimiento mediante una política externa o una capacidad de backup distinta.
6. El campo `finanzas.costos_completos=false` de Biofloc refiere a su estado analítico/prorrateos. AquaConta evalúa su propio detalle de costo consumido. La condición que determina el resultado visible debe comprobarse con el endpoint autenticado `GET /api/v1/cycles/financial-summary` y el período correspondiente antes de llamar definitiva a cualquier utilidad.

## No se hicieron escrituras a producción durante esta verificación

Las consultas a Neon fueron SELECT/catalog. No se modificaron transacciones, saldos, categorías, compras, costos, prorrateos ni sincronizaciones. No se alteró la rama productiva ni se sustituyó un snapshot.

