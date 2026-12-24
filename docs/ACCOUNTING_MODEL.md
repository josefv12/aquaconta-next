# Modelo financiero simple de AquaConta

AquaConta es una herramienta para entender y controlar las finanzas de una piscícola. No requiere conocimientos de contabilidad.

## Conceptos visibles

- **Ingresos:** ventas de pescado y otros ingresos.
- **Gastos y costos:** alimento, alevinos, insumos de biofloc, energía, mano de obra, sanidad, mantenimiento, transporte, administración y otros.
- **Por cobrar:** ingresos registrados que todavía no se han recibido total o parcialmente.
- **Por pagar:** gastos registrados que todavía no se han pagado total o parcialmente.
- **Caja y banco:** lugares donde está el dinero disponible.
- **Préstamos:** valor recibido, saldo de capital y abonos.
- **Presupuestos:** cuánto se planea gastar por categoría, mes y ciclo.

## Reglas

- Registrar un ingreso o gasto no cambia automáticamente el saldo de caja o banco.
- Al recibir o pagar dinero se registra un movimiento real.
- El saldo pendiente es el valor original menos lo cobrado o pagado.
- Los pagos parciales conservan el saldo restante.
- Los abonos a préstamos reducen el capital pendiente. Los intereses pagados se registran como gasto independiente.
- Las compras de inventario sincronizadas desde Biofloc no se convierten automáticamente en gastos: el costo se reconoce cuando el insumo se consume.
- Las existencias de alimento e insumos visibles en AquaConta son un espejo informativo del inventario de Biofloc. No representan una segunda bodega ni generan movimientos financieros.
- La sincronización del inventario no registra pagos, compras, gastos ni costos productivos. El consumo y su costo se toman de los registros de Biofloc y no vuelven a descontarse en AquaConta.
- Los gastos generales se asignan por partes iguales a los ciclos activos en la fecha de distribución.
- Los gastos compartidos se incluyen en los informes y en el resultado de los ciclos.
- Los informes separan el resultado financiero del dinero disponible.
- Las proyecciones se mantienen separadas de los valores reales.

## No incluido

No hay códigos contables, planes de cuentas, débitos, créditos, libros mayores, comprobantes contables ni obligaciones tributarias.
