# Modelo contable y financiero

## Bases

AquaConta Next mantiene separadas tres dimensiones:

1. **Causación:** reconoce ingresos, costos, gastos, activos y obligaciones cuando se generan.
2. **Tesorería:** registra cobros y pagos cuando el dinero entra o sale de caja/bancos.
3. **Producción:** recibe referencias de ciclos y estanques desde Biofloc ERP, que sigue siendo el dueño de esos datos.

## Comprobantes

- Cada comprobante pertenece a una empresa y a un periodo contable abierto.
- Los débitos y créditos deben ser iguales.
- Cada línea afecta una cuenta contable y puede relacionarse con un tercero, ciclo y estanque.
- Un comprobante contabilizado es inmutable.
- Las correcciones se hacen mediante un nuevo comprobante de reversión; no se altera el original.

## Cartera

Una venta a crédito reconoce el ingreso y crea una cuenta por cobrar. No aumenta caja ni bancos hasta registrar el recaudo. El recaudo se aplica a uno o varios documentos y afecta la disponibilidad.

## Proveedores e inventario

Una compra puede originar una cuenta por pagar y aumentar inventario. La compra no se trata automáticamente como costo de producción: el costo se reconoce cuando el insumo se consume y Biofloc informa esa aplicación.

## Costos piscícolas

- Costos directos: se asocian al ciclo correspondiente.
- Gastos generales: se distribuyen por partes iguales entre los ciclos activos en la fecha de asignación.
- Gastos de estanque: se distribuyen solamente entre ciclos activos del mismo estanque.
- Los centavos se asignan de forma determinista para que el total distribuido coincida exactamente con el documento original.
- Las distribuciones contabilizadas se conservan como historial; no se recalculan por cambios posteriores en los ciclos activos.

## Reportes

- Mayor contable: detalle de comprobantes y líneas contabilizadas.
- Balance mensual por cuenta: saldo normal según naturaleza de la cuenta.
- Flujo de caja: cobros y desembolsos, no ingresos y gastos por causación.
- Resultado por ciclo y mes: ingresos, costos de producción, gastos operativos y resultado.
- Proyección: supuestos futuros separados de valores reales; nunca se mezclan con la contabilidad contabilizada.

## Auditoría

Los cambios en terceros, cuentas, caja/bancos, comprobantes, documentos financieros, pagos, préstamos, presupuestos y distribuciones generan eventos de auditoría append-only.
