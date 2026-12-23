import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  BadgeDollarSign,
  BarChart3,
  BookOpen,
  ChevronDown,
  CircleHelp,
  Command,
  CreditCard,
  Fish,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  Wallet,
} from "lucide-react";
import { useEffect, useState } from "react";

const navigation = [
  {
    label: "GENERAL",
    items: [{ name: "Resumen", icon: LayoutDashboard }, { name: "Ciclos productivos", icon: Fish }],
  },
  {
    label: "FINANZAS",
    items: [
      { name: "Movimientos", icon: Activity },
      { name: "Cuentas por cobrar", icon: ArrowDownLeft },
      { name: "Cuentas por pagar", icon: ArrowUpRight },
      { name: "Caja y bancos", icon: Wallet },
      { name: "Préstamos", icon: CreditCard },
    ],
  },
  {
    label: "CONTABILIDAD",
    items: [{ name: "Comprobantes", icon: BookOpen }, { name: "Plan de cuentas", icon: Command }],
  },
  {
    label: "ANÁLISIS",
    items: [{ name: "Informes financieros", icon: BarChart3 }, { name: "Presupuestos", icon: BadgeDollarSign }],
  },
];

function App() {
  const [active, setActive] = useState("Resumen");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"loading" | "online" | "offline">("loading");
  const [databaseName, setDatabaseName] = useState<string>("");

  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL;
    if (!apiUrl) { setApiStatus("offline"); return; }
    fetch(`${apiUrl}/api/v1/health`)
      .then(async (response) => {
        if (!response.ok) throw new Error("API unavailable");
        return response.json() as Promise<{ status: string; database: string }>;
      })
      .then((data) => { setDatabaseName(data.database); setApiStatus("online"); })
      .catch(() => setApiStatus("offline"));
  }, []);

  const periodLabel = new Intl.DateTimeFormat("es-CO", { month: "long", year: "numeric", timeZone: "America/Bogota" }).format(new Date());

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Fish size={21} strokeWidth={2.2} /></div>
          <div><strong>aqua<span>conta</span></strong><small>FINANZAS PISCÍCOLAS</small></div>
        </div>
        <button className="business-switch">
          <span className="business-avatar">A</span>
          <span className="business-copy"><strong>Mi empresa</strong><small>Cuenta empresarial</small></span>
          <ChevronDown size={15} />
        </button>
        <nav>
          {navigation.map((group) => (
            <section className="nav-group" key={group.label}>
              <p>{group.label}</p>
              {group.items.map(({ name, icon: Icon }) => (
                <button key={name} className={`nav-item ${active === name ? "active" : ""}`} onClick={() => { setActive(name); setSidebarOpen(false); }}>
                  <Icon size={17} strokeWidth={1.8} /><span>{name}</span>
                </button>
              ))}
            </section>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button className="nav-item"><Settings size={17} /> <span>Configuración</span></button>
          <button className="nav-item"><CircleHelp size={17} /> <span>Centro de ayuda</span></button>
          <div className="profile">
            <div className="profile-avatar">JF</div>
            <div><strong>Administrador</strong><small>Propietario</small></div>
            <ChevronDown size={15} />
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setSidebarOpen(!sidebarOpen)} aria-label="Abrir menú"><Menu size={20} /></button>
          <div className="breadcrumb">AquaConta <span>/</span> <strong>{active}</strong></div>
          <div className="topbar-right">\n            <div className={`connection-status ${apiStatus}`}><span />{apiStatus === "online" ? `Conectado · ${databaseName}` : apiStatus === "loading" ? "Conectando..." : "API sin conexión"}</div>
            <div className="search"><Search size={16} /><span>Buscar en AquaConta</span><kbd>⌘ K</kbd></div>
            <button className="icon-button" aria-label="Actividad"><Activity size={18} /></button>
            <div className="top-avatar">JF</div>
          </div>
        </header>

        <div className="content">
          <div className="welcome-row">
            <div>
              <div className="eyebrow"><span className="live-dot" /> PANEL FINANCIERO</div>
              <h1>Resumen financiero</h1>
              <p className="subtitle">Una visión clara del dinero y el rendimiento de tu operación piscícola.</p>
            </div>
            <button className="date-filter">{periodLabel} <ChevronDown size={15} /></button>
          </div>

          <div className="notice">
            <div className="notice-icon"><Fish size={19} /></div>
            <div><strong>{apiStatus === "online" ? "La plataforma está conectada a su base de datos." : "Estamos preparando tu espacio financiero."}</strong><p>{apiStatus === "online" ? "La API y Neon responden correctamente. No se han creado movimientos ni saldos ficticios." : "La conexión con la API todavía no está disponible. Tus datos financieros se mostrarán cuando se registren en el sistema."}</p></div>
            <span className="notice-tag">CONFIGURACIÓN INICIAL</span>
          </div>

          <div className="section-heading"><div><h2>Vista general</h2><p>Indicadores del periodo seleccionado</p></div><span className="period-label">SIN MOVIMIENTOS REGISTRADOS</span></div>

          <div className="metrics-grid">
            {[
              { title: "Ingresos del periodo", value: "—", hint: "Sin datos registrados", icon: ArrowDownLeft, kind: "mint" },
              { title: "Egresos del periodo", value: "—", hint: "Sin datos registrados", icon: ArrowUpRight, kind: "rose" },
              { title: "Flujo neto de caja", value: "—", hint: "Se calcula con movimientos reales", icon: Wallet, kind: "blue" },
              { title: "Resultado del periodo", value: "—", hint: "Se calcula con causación contable", icon: BarChart3, kind: "gold" },
            ].map(({ title, value, hint, icon: Icon, kind }) => (
              <article className="metric-card" key={title}>
                <div className="metric-top"><span>{title}</span><div className={`metric-icon ${kind}`}><Icon size={18} /></div></div>
                <strong className="metric-value">{value}</strong>
                <p>{hint}</p>
              </article>
            ))}
          </div>

          <div className="lower-grid">
            <section className="panel chart-panel">
              <div className="panel-heading"><div><h2>Movimiento de dinero</h2><p>Comportamiento mensual de ingresos y egresos</p></div><button className="muted-select">Este año <ChevronDown size={14} /></button></div>
              <div className="empty-chart">
                <div className="chart-art"><BarChart3 size={27} /></div>
                <strong>Aún no hay movimientos</strong>
                <p>Cuando registres ingresos y egresos, aquí verás su evolución.</p>
              </div>
            </section>
            <section className="panel balance-panel">
              <div className="panel-heading"><div><h2>Disponibilidad</h2><p>Saldos de efectivo y bancos</p></div><Wallet size={18} className="panel-icon" /></div>
              <div className="balance-total"><span>Disponible</span><strong>— <small>COP</small></strong></div>
              <div className="balance-row"><span><i className="balance-dot cash" />Caja</span><strong>$0</strong></div>
              <div className="balance-row"><span><i className="balance-dot bank" />Bancos</span><strong>$0</strong></div>
              <div className="balance-foot">Los saldos aparecerán al configurar tus cuentas financieras.</div>
            </section>
          </div>

          <div className="footer-note"><span>© 2026 AquaConta</span><span>Gestión financiera piscícola · COP · America/Bogota</span></div>
        </div>
      </main>
    </div>
  );
}

export default App;
