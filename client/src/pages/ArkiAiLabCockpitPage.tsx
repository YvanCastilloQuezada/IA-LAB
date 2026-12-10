import React, { useMemo, useState } from "react";
import "./ArkiAiLabCockpitPage.css";

type Side = "A" | "B";
type ModuleId =
  | "dashboard" | "model-lab" | "training" | "gpu-runtime"
  | "evaluation" | "memory" | "experiments" | "benchmark" | "integration";

type WorkspaceConfig = {
  gpu: string;
  runtime: string;
  model: string;
  temperature: number;
  context: number;
  maxTokens: number;
  systemPrompt: string;
};

type ChatMessage = { id: number; role: "user" | "assistant"; text: string; timestamp: string };

const modules: Array<{ id: ModuleId; label: string; short: string }> = [
  { id: "dashboard", label: "Dashboard", short: "Inicio" },
  { id: "model-lab", label: "Model Lab", short: "Modelos" },
  { id: "training", label: "Training & Fine-Tuning", short: "Training" },
  { id: "gpu-runtime", label: "GPU & Runtime", short: "GPU" },
  { id: "evaluation", label: "Evaluation Engine", short: "Evaluación" },
  { id: "memory", label: "Memory Lab", short: "Memoria" },
  { id: "experiments", label: "Experiment Management", short: "Experimentos" },
  { id: "benchmark", label: "Benchmark & Evidence", short: "Benchmark" },
  { id: "integration", label: "IA-ARE Integration", short: "Integración" },
];

const initialConfig = (): WorkspaceConfig => ({
  gpu: "", runtime: "", model: "", temperature: 0.2,
  context: 8192, maxTokens: 2048, systemPrompt: "",
});

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return <label className="ail-field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}

function SelectField({ label, value, onChange, options, placeholder }: {
  label: string; value: string; onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>; placeholder: string;
}) {
  return <Field label={label}>
    <select value={value} onChange={e => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
    </select>
  </Field>;
}

function WorkspaceVariables({ side, config, update }: {
  side: Side; config: WorkspaceConfig; update: (patch: Partial<WorkspaceConfig>) => void;
}) {
  return <aside className="ail-variables">
    <header className="ail-panel-heading">
      <div className="ail-letter">{side}</div>
      <div><strong>VARIABLES {side}</strong><small>Configuración del HPU {side}</small></div>
    </header>
    <div className="ail-variable-scroll">
      <div className="ail-section-label">RECURSOS DE EJECUCIÓN</div>
      <SelectField label="GPU física" value={config.gpu} onChange={gpu => update({ gpu })}
        placeholder="Esperando descubrimiento de GPU"
        options={[]} />
      <p className="ail-hint">La lista se habilitará al conectar el servicio de descubrimiento. No se inventan dispositivos.</p>
      <SelectField label="Motor / Runtime" value={config.runtime} onChange={runtime => update({ runtime })}
        placeholder="Sin runtimes detectados" options={[]} />
      <SelectField label="Modelo" value={config.model} onChange={model => update({ model })}
        placeholder="Sin modelos vinculados" options={[]} />
      <div className="ail-section-label">PARÁMETROS DE INFERENCIA</div>
      <Field label={`Temperatura · ${config.temperature.toFixed(2)}`}>
        <input type="range" min="0" max="2" step="0.05" value={config.temperature}
          onChange={e => update({ temperature: Number(e.target.value) })} />
      </Field>
      <Field label="Contexto (tokens)">
        <input type="number" min="512" step="512" value={config.context}
          onChange={e => update({ context: Math.max(512, Number(e.target.value) || 512) })} />
      </Field>
      <Field label="Máximo de salida (tokens)">
        <input type="number" min="1" step="256" value={config.maxTokens}
          onChange={e => update({ maxTokens: Math.max(1, Number(e.target.value) || 1) })} />
      </Field>
      <Field label="Instrucción de sistema">
        <textarea rows={4} value={config.systemPrompt}
          onChange={e => update({ systemPrompt: e.target.value })}
          placeholder="Instrucciones específicas para este workspace..." />
      </Field>
      <div className="ail-status-card">
        <span className="ail-status-dot" />
        <div><strong>API no conectada</strong><small>Configuración local; ejecución deshabilitada.</small></div>
      </div>
    </div>
  </aside>;
}

function HpuWorkspace({ side, messages, topPrompt, setTopPrompt, draft, setDraft, onSend }: {
  side: Side; messages: ChatMessage[]; topPrompt: string; setTopPrompt: (value: string) => void;
  draft: string; setDraft: (value: string) => void; onSend: () => void;
}) {
  return <section className="ail-hpu">
    <header className="ail-hpu-header">
      <div><span className="ail-hpu-tag">HPU {side}</span><strong>HUMAN–PROCESSING UNIT</strong></div>
      <span className="ail-connection"><i /> API PENDIENTE</span>
    </header>
    <div className="ail-query-top">
      <label htmlFor={`top-query-${side}`}>CONSULTA / INSTRUCCIÓN SUPERIOR</label>
      <textarea id={`top-query-${side}`} rows={2} placeholder={`Define el objetivo o contexto de trabajo del HPU ${side}...`}
        value={draft} onChange={e => setDraft(e.target.value)} />
    </div>
    <div className="ail-conversation" aria-live="polite">
      {messages.length === 0 ? <div className="ail-empty">
        <div className="ail-empty-symbol">{side}</div>
        <strong>Workspace {side} preparado</strong>
        <p>Configura GPU, runtime y modelo en el panel exterior. La ejecución se habilitará cuando exista conexión con la API.</p>
      </div> : messages.map(message => <article className={`ail-message ail-message-${message.role}`} key={message.id}>
        <div className="ail-message-meta">{message.role === "user" ? "CONSULTA" : "RESPUESTA LOCAL"} · {message.timestamp}</div>
        <p>{message.text}</p>
      </article>)}
    </div>
    <footer className="ail-query-bottom">
      <label htmlFor={`bottom-query-${side}`}>NUEVA CONSULTA</label>
      <div className="ail-compose">
        <textarea id={`bottom-query-${side}`} rows={2} value={draft}
          onChange={e => setDraft(e.target.value)} placeholder="Escribe una consulta..." />
        <button type="button" onClick={onSend} disabled={!draft.trim()} title="Registrar consulta local">Registrar</button>
      </div>
      <small>El registro es local a esta sesión. No se envía a ningún modelo.</small>
    </footer>
  </section>;
}

function CopilotPanel() {
  const [draft, setDraft] = useState("");
  const [notes, setNotes] = useState<string[]>([]);
  return <aside className="ail-copilot">
    <header className="ail-panel-heading ail-copilot-heading">
      <div className="ail-copilot-mark">✳</div>
      <div><strong>COPILOTO</strong><small>Asistente de IA-LAB</small></div>
    </header>
    <div className="ail-copilot-body">
      {notes.length === 0 ? <div className="ail-copilot-empty">
        <strong>Copiloto IA-LAB</strong>
        <p>Espacio reservado para asistencia contextual sobre modelos, runtimes y experimentos.</p>
        <span>Conector de IA pendiente</span>
      </div> : notes.map((note, index) => <div className="ail-copilot-note" key={index}>{note}</div>)}
    </div>
    <form className="ail-copilot-compose" onSubmit={e => {
      e.preventDefault();
      if (!draft.trim()) return;
      setNotes(current => [...current, draft.trim()]);
      setDraft("");
    }}>
      <textarea rows={3} value={draft} onChange={e => setDraft(e.target.value)}
        placeholder="Escribe una instrucción para el copiloto..." />
      <button type="submit" disabled={!draft.trim()}>Guardar nota</button>
      <small>Notas locales; todavía no hay conexión a un modelo.</small>
    </form>
  </aside>;
}

type GpuRuntimeSectionId = "gpu-monitor" | "gpu-configuration" | "memory-rag" | "generation-optimization" | "auto-optimizer" | "profiles-calibration" | "multi-objective";

const gpuRuntimeSections: Array<{ id: GpuRuntimeSectionId; label: string }> = [
  { id: "gpu-monitor", label: "GPU Monitor" },
  { id: "gpu-configuration", label: "GPU Configuration" },
  { id: "memory-rag", label: "Memory & RAG" },
  { id: "generation-optimization", label: "Generation Optimization" },
  { id: "auto-optimizer", label: "Auto Optimizer" },
  { id: "profiles-calibration", label: "Profiles & Calibration" },
  { id: "multi-objective", label: "Multi-objective Optimization" },
];

function ModuleWorkspace({ active, gpuSection }: { active: ModuleId; gpuSection: GpuRuntimeSectionId }) {
  const content: Record<ModuleId, { title: string; description: string; items: string[] }> = {
    dashboard: { title: "Dashboard", description: "Vista de control del laboratorio IA-LAB.", items: ["Estado de la plataforma", "Experimentos recientes", "Recursos detectados", "Evidencias pendientes"] },
    "model-lab": { title: "Model Lab", description: "Inventario, artefactos, checkpoints, formatos, cuantizaciones y licencias.", items: ["Catálogo de modelos", "Integridad y SHA-256", "Versiones y checkpoints", "Compatibilidad de hardware"] },
    training: { title: "Training & Fine-Tuning", description: "Preparación de datasets, preflight, configuración y seguimiento de entrenamiento.", items: ["Modelos base", "Datasets y procedencia", "LoRA / QLoRA / Full fine-tuning", "Jobs y checkpoints"] },
    "gpu-runtime": { title: "GPU & Runtime", description: "Descubrimiento físico, registro de motores y compatibilidad de ejecución.", items: ["GPU por UUID físico", "Telemetría VRAM / temperatura / utilización", "Registro de llama.cpp y Ollama", "Asignación GPU → Runtime → Modelo"] },
    evaluation: { title: "Evaluation Engine", description: "Baterías, protocolos, harnesses, rúbricas y resultados.", items: ["Baterías versionadas", "Configuración de ejecución", "Validación de protocolo", "Resultados y regresiones"] },
    memory: { title: "Memory Lab", description: "Sistemas de memoria, indexación, recuperación y continuidad.", items: ["Fuentes y colecciones", "Estrategias de recuperación", "Pruebas de continuidad", "Métricas de recuperación"] },
    experiments: { title: "Experiment Management", description: "Gestión trazable de experimentos, campañas, comparaciones y regresiones.", items: ["Registro de experimentos", "Manifiestos y hashes", "Comparaciones A/B", "Historial y estados"] },
    benchmark: { title: "Benchmark & Evidence", description: "Medición reproducible de calidad, latencia, throughput y recursos.", items: ["Tokens por segundo", "Latencia y throughput", "Uso real de GPU / VRAM", "Paquetes de evidencia"] },
    integration: { title: "IA-ARE Integration", description: "Interoperabilidad opcional y controlada. No es una dependencia del núcleo.", items: ["Artefactos aprobados", "Contratos de intercambio", "Validación de integridad", "Registro de entregas"] },
  };
  const gpuContent: Record<GpuRuntimeSectionId, { title: string; description: string; items: string[] }> = {
    "gpu-monitor": { title: "GPU Monitor", description: "Telemetría independiente por dispositivo físico, identificado por UUID.", items: ["Identidad, modelo y UUID de cada GPU", "VRAM total, usada y disponible", "Temperatura y utilización", "Procesos y consumo por dispositivo"] },
    "gpu-configuration": { title: "GPU Configuration", description: "Configuración controlada de recursos y parámetros de ejecución.", items: ["GPU Layers y GPU Offload", "Context Size, Batch y Micro-batch", "KV Cache y tipos K/V", "Flash Attention y límites de memoria"] },
    "memory-rag": { title: "Memory & RAG", description: "Parámetros de memoria contextual y recuperación aumentada.", items: ["Embeddings y dimensiones", "Chunking y solapamiento", "Top-K, umbral y reranking", "Presupuesto de tokens y estrategia RAG"] },
    "generation-optimization": { title: "Generation Optimization", description: "Configuración y medición del rendimiento de generación.", items: ["Temperature, Top-P, Top-K y Min-P", "Repeat Penalty y Max Tokens", "Threads y CPU MoE", "Tokens/s, latencia y consumo durante generación"] },
    "auto-optimizer": { title: "Auto Optimizer", description: "Búsqueda controlada de configuraciones compatibles con el hardware y el modelo.", items: ["Diagnóstico de capacidad", "Exploración de parámetros", "Restricciones y límites de seguridad", "Comparación de configuraciones candidatas"] },
    "profiles-calibration": { title: "Profiles & Calibration", description: "Gestión de perfiles reproducibles de GPU, runtime y modelo.", items: ["Guardar y versionar perfiles", "Actualizar y restaurar configuraciones", "Calibración por GPU y runtime", "Hash y trazabilidad de configuración"] },
    "multi-objective": { title: "Multi-objective Optimization", description: "Optimización experimental con métricas y restricciones explícitas.", items: ["Tokens/s y latencia", "VRAM y contexto efectivo", "Calidad y estabilidad de salida", "Frontera de Pareto y comparación de perfiles"] },
  };
  const item = active === "gpu-runtime" ? gpuContent[gpuSection] : content[active];
  return <section className="ail-module-view">
    <div className="ail-module-kicker">IA-LAB / MÓDULO</div>
    <h1>{item.title}</h1>
    <p>{item.description}</p>
    <div className="ail-module-grid">{item.items.map((label, index) =>
      <article className="ail-module-card" key={label}>
        <span>0{index + 1}</span><strong>{label}</strong><small>Interfaz preparada · servicio pendiente de integración</small>
      </article>)}</div>
    <div className="ail-module-warning"><strong>Estado de integración: FRONTEND BASE</strong>
      <p>Esta vista no simula datos operativos. Los indicadores y acciones reales se habilitarán al conectar los servicios y contratos API de IA-LAB.</p>
    </div>
  </section>;
}

export default function ArkiAiLabCockpitPage() {
  const [activeModule, setActiveModule] = useState<ModuleId>("dashboard");
  const [configA, setConfigA] = useState<WorkspaceConfig>(initialConfig);
  const [configB, setConfigB] = useState<WorkspaceConfig>(initialConfig);
  const [topPromptA, setTopPromptA] = useState("");
  const [topPromptB, setTopPromptB] = useState("");
  const [draftA, setDraftA] = useState("");
  const [draftB, setDraftB] = useState("");
  const [messagesA, setMessagesA] = useState<ChatMessage[]>([]);
  const [messagesB, setMessagesB] = useState<ChatMessage[]>([]);
  const [showModule, setShowModule] = useState(false);\n  const [gpuSection, setGpuSection] = useState<GpuRuntimeSectionId>("gpu-monitor");

  const activeLabel = useMemo(() => modules.find(item => item.id === activeModule)?.label ?? "Dashboard", [activeModule]);
  const updateConfigA = (patch: Partial<WorkspaceConfig>) => setConfigA(current => ({ ...current, ...patch }));
  const updateConfigB = (patch: Partial<WorkspaceConfig>) => setConfigB(current => ({ ...current, ...patch }));

  const register = (side: Side) => {
    const text = side === "A" ? draftA.trim() : draftB.trim();
    if (!text) return;
    const message: ChatMessage = {
      id: Date.now(), role: "user", text,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };
    if (side === "A") { setMessagesA(current => [...current, message]); setDraftA(""); }
    else { setMessagesB(current => [...current, message]); setDraftB(""); }
  };

  return <main className="ail-app">
    <header className="ail-topbar">
      <div className="ail-brand"><div className="ail-brand-mark">AI</div><div><strong>IA-LAB</strong><small>INDEPENDENT AI RESEARCH LAB</small></div></div>
      <nav className="ail-module-nav" aria-label="Módulos IA-LAB">
        {modules.map(item => <button key={item.id} type="button"
          className={activeModule === item.id ? "active" : ""}
          aria-current={activeModule === item.id ? "page" : undefined}
          onClick={() => { setActiveModule(item.id); setShowModule(item.id !== "dashboard"); }}>
          {item.label}
        </button>)}
      </nav>
      <div className="ail-top-status"><i /> FRONTEND LOCAL</div>
    </header>

    <div className="ail-mainbar">
      <div><span>LABORATORIO CENTRAL</span><strong>{activeLabel}</strong></div>
      <div className="ail-mainbar-right"><span className="ail-pill">A / B INDEPENDIENTES</span><span className="ail-pill ail-pill-muted">API NO CONECTADA</span></div>
    </div>

    {activeModule === "gpu-runtime" && showModule && <nav className="ail-submodule-nav" aria-label="Submódulos GPU y Runtime">
      {gpuRuntimeSections.map(section => <button key={section.id} type="button"
        className={gpuSection === section.id ? "active" : ""}
        aria-current={gpuSection === section.id ? "page" : undefined}
        onClick={() => setGpuSection(section.id)}>{section.label}</button>)}
    </nav>}

    {showModule && activeModule !== "dashboard" ? <div className="ail-module-shell">
      <button type="button" className="ail-back" onClick={() => { setActiveModule("dashboard"); setShowModule(false); }}>← Volver al cockpit</button>
      <ModuleWorkspace active={activeModule} gpuSection={gpuSection} />
    </div> : <div className="ail-five-panel">
      <WorkspaceVariables side="A" config={configA} update={updateConfigA} />
      <HpuWorkspace side="A" messages={messagesA} topPrompt={topPromptA} setTopPrompt={setTopPromptA} draft={draftA} setDraft={setDraftA} onSend={() => register("A")} />
      <HpuWorkspace side="B" messages={messagesB} topPrompt={topPromptB} setTopPrompt={setTopPromptB} draft={draftB} setDraft={setDraftB} onSend={() => register("B")} />
      <WorkspaceVariables side="B" config={configB} update={updateConfigB} />
      <CopilotPanel />
    </div>}

    <footer className="ail-footer">
      <span>IA-LAB · PRODUCTO INDEPENDIENTE</span>
      <span>Sin ejecución simulada · Sin dependencia de SICL / ARKI</span>
      <span>Workspace A y B aislados</span>
    </footer>
  </main>;
}
