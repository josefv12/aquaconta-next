-- 0009: AquaConta management chart template (not a statutory/tax chart)
CREATE TABLE IF NOT EXISTS account_templates (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 template_version TEXT NOT NULL,
 code TEXT NOT NULL,
 name TEXT NOT NULL,
 nature TEXT NOT NULL CHECK (nature IN ('ASSET','LIABILITY','EQUITY','INCOME','COST','EXPENSE')),
 parent_code TEXT,
 allow_posting BOOLEAN NOT NULL DEFAULT TRUE,
 display_order SMALLINT NOT NULL DEFAULT 0,
 UNIQUE (template_version,code)
);

INSERT INTO account_templates(template_version,code,name,nature,parent_code,allow_posting,display_order)
VALUES
 ('AQUA-1','1','Activos','ASSET',NULL,FALSE,10),
 ('AQUA-1','11','Disponible','ASSET','1',FALSE,20),
 ('AQUA-1','1105','Caja','ASSET','11',TRUE,30),
 ('AQUA-1','1110','Bancos','ASSET','11',TRUE,40),
 ('AQUA-1','12','Cuentas por cobrar','ASSET','1',FALSE,50),
 ('AQUA-1','1205','Clientes','ASSET','12',TRUE,60),
 ('AQUA-1','13','Inventarios','ASSET','1',FALSE,70),
 ('AQUA-1','1305','Insumos de producción','ASSET','13',TRUE,80),
 ('AQUA-1','14','Anticipos y otros activos','ASSET','1',FALSE,90),
 ('AQUA-1','1405','Anticipos entregados','ASSET','14',TRUE,100),
 ('AQUA-1','2','Pasivos','LIABILITY',NULL,FALSE,110),
 ('AQUA-1','21','Cuentas por pagar','LIABILITY','2',FALSE,120),
 ('AQUA-1','2105','Proveedores','LIABILITY','21',TRUE,130),
 ('AQUA-1','22','Obligaciones financieras','LIABILITY','2',FALSE,140),
 ('AQUA-1','2205','Préstamos','LIABILITY','22',TRUE,150),
 ('AQUA-1','3','Patrimonio','EQUITY',NULL,FALSE,160),
 ('AQUA-1','31','Capital y aportes','EQUITY','3',FALSE,170),
 ('AQUA-1','3105','Aportes del propietario','EQUITY','31',TRUE,180),
 ('AQUA-1','4','Ingresos','INCOME',NULL,FALSE,190),
 ('AQUA-1','41','Ingresos operacionales','INCOME','4',FALSE,200),
 ('AQUA-1','4105','Venta de pescado','INCOME','41',TRUE,210),
 ('AQUA-1','4110','Otros ingresos operacionales','INCOME','41',TRUE,220),
 ('AQUA-1','5','Costos de producción','COST',NULL,FALSE,230),
 ('AQUA-1','51','Costos directos de producción','COST','5',FALSE,240),
 ('AQUA-1','5105','Alimento','COST','51',TRUE,250),
 ('AQUA-1','5110','Alevinos','COST','51',TRUE,260),
 ('AQUA-1','5115','Insumos de biofloc','COST','51',TRUE,270),
 ('AQUA-1','5120','Energía de producción','COST','51',TRUE,280),
 ('AQUA-1','5125','Mano de obra de producción','COST','51',TRUE,290),
 ('AQUA-1','5130','Sanidad y manejo productivo','COST','51',TRUE,300),
 ('AQUA-1','6','Gastos','EXPENSE',NULL,FALSE,310),
 ('AQUA-1','61','Gastos operativos','EXPENSE','6',FALSE,320),
 ('AQUA-1','6105','Administración','EXPENSE','61',TRUE,330),
 ('AQUA-1','6110','Mantenimiento','EXPENSE','61',TRUE,340),
 ('AQUA-1','6115','Transporte y logística','EXPENSE','61',TRUE,350),
 ('AQUA-1','6120','Comisiones y gastos bancarios','EXPENSE','61',TRUE,360),
 ('AQUA-1','6125','Intereses de obligaciones financieras','EXPENSE','61',TRUE,370)
ON CONFLICT (template_version,code) DO NOTHING;

INSERT INTO schema_migrations(version,name)
VALUES ('0009','management_chart_template')
ON CONFLICT (version) DO NOTHING;
