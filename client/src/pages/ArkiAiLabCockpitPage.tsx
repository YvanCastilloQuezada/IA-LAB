import React, { useEffect, useMemo, useState } from "react";
import { ApiError, iaLabApi, type AvailableModel, type GpuSnapshot, type RuntimeStatus, type ProjectMemoryItem } from "../lib/api";
import { redactActivityText } from "../lib/activityRedaction";
import "./ArkiAiLabCockpitPage.css";
import ProjectMemoryWorkspace from "./ProjectMemoryWorkspace";

type Side = "A" | "B";
type ModuleId =
  | "dashboard" | "model-lab" | "training" | "gpu-runtime"
  | "evaluation" | "memory" | "experiments" | "benchmark" | "integration" | "project-memory";

type WorkspaceConfig = {
  gpu: string;
  runtime: string;
  model: string;
  temperature: number;
  topP: number;
  topK: number;
  minP: number;
  repeatPenalty: number;
  context: number;
  maxTokens: number;
  systemPrompt: string;
};

type ChatMessage = { id: number; role: "user" | "assistant"; text: string; timestamp: string; telemetry?: string };

const modules: Array<{ id: ModuleId; label: string; short: string; description: string }> = [
  { id: "dashboard", label: "Dashboard", short: "Inicio", description: "Vista general del laboratorio, accesos y estado de los espacios de trabajo." },
  { id: "model-lab", label: "Model Lab", short: "Modelos", description: "Catálogo, integridad, compatibilidad y despliegue de modelos locales." },
  { id: "training", label: "Training & Fine-Tuning", short: "Training", description: "Preparación de datos, fine-tuning, trabajos de entrenamiento y exportación." },
  { id: "gpu-runtime", label: "GPU & Runtime", short: "GPU", description: "Telemetría y gestión de GPU y runtimes. La selección referencial no reasigna procesos activos." },
  { id: "evaluation", label: "Evaluation Engine", short: "Evaluación", description: "Baterías, protocolos, ejecuciones, resultados y regresión de modelos." },
  { id: "memory", label: "Memory Lab", short: "Memoria", description: "Fuentes documentales, ingestión, recuperación semántica y memoria contextual." },
  { id: "experiments", label: "Experiment Management", short: "Experimentos", description: "Registro, diseño, campañas, ejecuciones y comparación experimental." },
  { id: "benchmark", label: "Benchmark & Evidence", short: "Benchmark", description: "Medición de rendimiento, recursos, calidad y evidencia reproducible." },
  { id: "integration", label: "IA-ARE Integration", short: "Integración", description: "Contratos, artefactos aprobados, validación y entrega hacia IA-ARE." },
  { id: "project-memory", label: "Project Director", short: "Dirección", description: "Dirección y control del proyecto: WBS, cronograma, agentes, sesiones, GPUs, actividad técnica, desviaciones, decisiones y evidencias." },
];

const initialConfig = (): WorkspaceConfig => ({
  gpu: "", runtime: "", model: "", temperature: 0.2,
  topP: 0.95, topK: 40, minP: 0.05, repeatPenalty: 1.0,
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

function WorkspaceVariables({ side, config, update, gpus, runtimes, models, apiError }: {
  side: Side; config: WorkspaceConfig; update: (patch: Partial<WorkspaceConfig>) => void;
  gpus: GpuSnapshot | null; runtimes: RuntimeStatus[]; models: AvailableModel[]; apiError: string | null;
}) {
  const runtimeOptions = runtimes.filter(runtime => runtime.enabled && runtime.healthy)
    .map(runtime => ({ value: runtime.id, label: runtime.label }));
  const modelOptions = models.filter(model => model.runtime_id === config.runtime)
    .map(model => ({ value: model.id, label: model.id }));
  const gpuOptions = (gpus?.devices ?? []).map(gpu => ({ value: gpu.uuid, label: gpu.name }));
  return <aside className="ail-variables">
    <header className="ail-panel-heading">
      <div className="ail-letter">{side}</div>
      <div><strong>VARIABLES {side}</strong><small>Configuración del HPU {side}</small></div>
    </header>
    <div className="ail-variable-scroll">
      <div className="ail-section-label">RECURSOS DE EJECUCIÓN</div>
      <SelectField label="GPU objetivo (referencial)" value={config.gpu} onChange={gpu => update({ gpu })}
        placeholder={gpus?.available ? "Seleccionar GPU" : "GPU no disponible"} options={gpuOptions} />
      <SelectField label="Motor / Runtime" value={config.runtime} onChange={runtime => {
        const next = runtimes.find(item => item.id === runtime);
        update({ runtime, model: "", gpu: next?.gpu_uuid ?? config.gpu });
      }} placeholder="Sin runtimes saludables" options={runtimeOptions} />
      <SelectField label="Modelo" value={config.model} onChange={model => update({ model })}
        placeholder="Seleccionar modelo" options={modelOptions} />
      {config.runtime && runtimes.find(item => item.id === config.runtime)?.gpu_uuid &&
        <p className="ail-hint">GPU declarada: {runtimes.find(item => item.id === config.runtime)?.gpu_uuid}</p>}
      {config.runtime && <><p className="ail-hint">Estado GPU: {runtimes.find(item => item.id === config.runtime)?.gpu_assignment_status} · GPU observada: {runtimes.find(item => item.id === config.runtime)?.observed_gpu_uuid ?? "N/A"} · PID listener: {runtimes.find(item => item.id === config.runtime)?.listener_pid ?? "N/A"} · PID compute: {runtimes.find(item => item.id === config.runtime)?.gpu_process_pid ?? "N/A"}</p><p className="ail-hint">Procesos en árbol: {runtimes.find(item => item.id === config.runtime)?.runtime_processes?.length ?? 0} · Evidencia: {runtimes.find(item => item.id === config.runtime)?.gpu_assignment_reason ?? "Sin discrepancias detectadas"} · Fuente: {runtimes.find(item => item.id === config.runtime)?.gpu_assignment_source ?? "N/A"} · Captura: {runtimes.find(item => item.id === config.runtime)?.gpu_assignment_observed_at ?? "N/A"}</p></>}
      {config.runtime && <p className="ail-hint">La selección de GPU en el HPU es referencial; no reasigna la GPU de un runtime ya iniciado.</p>}
      <div className="ail-section-label">PARÁMETROS DE INFERENCIA</div>
      <Field label={`Temperatura · ${config.temperature.toFixed(2)}`}>
        <input type="range" min="0" max="2" step="0.05" value={config.temperature}
          onChange={e => update({ temperature: Number(e.target.value) })} />
      </Field>
      <Field label={`Top-P · ${config.topP.toFixed(2)}`}>
        <input type="range" min="0.01" max="1" step="0.01" value={config.topP}
          onChange={e => update({ topP: Number(e.target.value) })} />
      </Field>
      <Field label="Top-K" hint="0 desactiva el límite Top-K en llama.cpp.">
        <input type="number" min="0" max="1000" step="1" value={config.topK}
          onChange={e => update({ topK: Math.min(1000, Math.max(0, Math.trunc(Number(e.target.value) || 0))) })} />
      </Field>
      <Field label={`Min-P · ${config.minP.toFixed(2)}`}>
        <input type="range" min="0" max="1" step="0.01" value={config.minP}
          onChange={e => update({ minP: Number(e.target.value) })} />
      </Field>
      <Field label={`Repeat Penalty · ${config.repeatPenalty.toFixed(2)}`}>
        <input type="number" min="0.01" max="2" step="0.01" value={config.repeatPenalty}
          onChange={e => update({ repeatPenalty: Math.min(2, Math.max(0.01, Number(e.target.value) || 1)) })} />
      </Field>
      <Field label="Contexto (tokens)" hint="Capacidad de contexto configurada al iniciar el runtime; no se modifica por solicitud.">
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
        <div><strong>{apiError ? "API / DESCUBRIMIENTO CON ERROR" : "DESCUBRIMIENTO ACTIVO"}</strong>
          <small>{apiError ?? `${gpuOptions.length} GPU · ${runtimeOptions.length} runtimes saludables · ${modelOptions.length} modelos para este HPU`}</small></div>
      </div>
    </div>
  </aside>;
}

function HpuWorkspace({ side, config, messages, topPrompt, setTopPrompt, draft, setDraft, onSend, sending, error, connected, workItems, workItemId, onWorkItemChange }: {
  side: Side; config: WorkspaceConfig; messages: ChatMessage[];
  topPrompt: string; setTopPrompt: (value: string) => void;
  draft: string; setDraft: (value: string) => void; onSend: () => void;
  sending: boolean; error: string | null; connected: boolean;
  workItems: ProjectMemoryItem[]; workItemId: string; onWorkItemChange: (value: string) => void;
}) {
  const ready = Boolean(config.runtime && config.model);
  return <section className="ail-hpu">
    <header className="ail-hpu-header">
      <div><span className="ail-hpu-tag">HPU {side}</span><strong>HUMAN–PROCESSING UNIT</strong></div>
      <span className="ail-connection"><i /> {connected ? "API DISPONIBLE" : "API NO DISPONIBLE"}</span>
    </header>
    <div className="ail-query-top">
      <label htmlFor={`top-query-${side}`}>CONSULTA / INSTRUCCIÓN SUPERIOR</label>
      <textarea id={`top-query-${side}`} rows={2} placeholder={`Instrucción persistente para el HPU ${side}...`}
        value={topPrompt} onChange={e => setTopPrompt(e.target.value)} />
    </div>
    <div className="ail-conversation" aria-live="polite">
      {messages.length === 0 ? <div className="ail-empty">
        <div className="ail-empty-symbol">{side}</div>
        <strong>Workspace {side} preparado</strong>
        <p>Selecciona GPU, runtime y modelo. Las consultas se enviarán al runtime configurado para este HPU.</p>
      </div> : messages.map(message => <article className={`ail-message ail-message-${message.role}`} key={message.id}>
        <div className="ail-message-meta">{message.role === "user" ? "CONSULTA" : "RESPUESTA DEL MODELO"} · {message.timestamp}</div>
        <p>{message.text}</p>
        {message.telemetry && <small className="ail-message-telemetry">{message.telemetry}</small>}
      </article>)}
      {error && <div className="ail-gpu-alert"><strong>ERROR DE INFERENCIA</strong><p>{error}</p></div>}
      {sending && <div className="ail-message"><div className="ail-message-meta">HPU {side}</div><p>Esperando respuesta del runtime...</p></div>}
    </div>
    <footer className="ail-query-bottom">
      <label htmlFor={`work-item-${side}`}>ACTIVIDAD DEL CRONOGRAMA</label>
      <select id={`work-item-${side}`} value={workItemId} onChange={e=>onWorkItemChange(e.target.value)}>
        <option value="">Sin actividad vinculada</option>
        {workItems.map(item=><option key={item.item_id} value={item.item_id}>{item.module_id} / {item.section_id} — {item.task}</option>)}
      </select>
      <label htmlFor={`bottom-query-${side}`}>NUEVA CONSULTA · {config.runtime || "SIN RUNTIME"} · {config.model || "SIN MODELO"}</label>
      <div className="ail-compose">
        <textarea id={`bottom-query-${side}`} rows={2} value={draft}
          onChange={e => setDraft(e.target.value)} placeholder="Escribe una consulta..." />
        <button type="button" onClick={onSend} disabled={!draft.trim() || !ready || sending}
          title={!ready ? "Selecciona runtime y modelo" : "Enviar al modelo"}>{sending ? "Enviando…" : "Enviar"}</button>
      </div>
      <small>{ready ? "Inferencia real habilitada mediante IA-LAB API." : "Selecciona un runtime saludable y un modelo para habilitar inferencia."}</small>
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

type ModuleSection = { id: string; label: string; title: string; description: string; items: string[] };

const moduleSections: Partial<Record<ModuleId, ModuleSection[]>> = {
  "model-lab": [
    { id:"catalog", label:"Model Catalog", title:"Model Catalog", description:"Inventario central de modelos locales y sus metadatos verificables.", items:["Catálogo y fichas técnicas","Arquitectura, parámetros y contexto","Formato, cuantización y tamaño","Origen, licencia y procedencia"] },
    { id:"artifacts", label:"Artifacts & Integrity", title:"Artifacts & Integrity", description:"Control de archivos, integridad y trazabilidad de artefactos.", items:["Rutas y almacenamiento","SHA-256 y verificación","Detección de duplicados","Estado de descarga e integridad"] },
    { id:"versions", label:"Versions & Checkpoints", title:"Versions & Checkpoints", description:"Versionado de modelos, variantes y checkpoints.", items:["Versiones y revisiones","Checkpoints y adaptadores","Relación base–derivado","Historial de cambios"] },
    { id:"compatibility", label:"Hardware Compatibility", title:"Hardware Compatibility", description:"Evaluación de compatibilidad antes de cargar un modelo.", items:["Requisitos de VRAM","Compatibilidad GPU / CPU","Contexto máximo y cuantización","Preflight de carga"] },
    { id:"deployment", label:"Model Deployment", title:"Model Deployment", description:"Preparación controlada de un modelo para su uso en un runtime.", items:["Selección de artefacto","Destino runtime","Parámetros de carga","Validación posterior a carga"] },
  ],
  training: [
    { id:"datasets", label:"Datasets", title:"Datasets & Provenance", description:"Registro, inspección y preparación de conjuntos de datos.", items:["Importación y formatos","Procedencia y licencias","Limpieza y deduplicación","Versionado y particiones"] },
    { id:"preflight", label:"Training Preflight", title:"Training Preflight", description:"Comprobaciones previas de datos, modelo, hardware y dependencias.", items:["Validación de dataset","Modelo base y tokenizer","Estimación de VRAM y almacenamiento","Dependencias y configuración"] },
    { id:"methods", label:"Fine-Tuning Methods", title:"Fine-Tuning Methods", description:"Definición de estrategias de ajuste y sus parámetros.", items:["LoRA y QLoRA","Full fine-tuning","Hiperparámetros y scheduler","Precisión, optimizador y acumulación"] },
    { id:"jobs", label:"Training Jobs", title:"Training Jobs", description:"Creación y seguimiento trazable de trabajos de entrenamiento.", items:["Cola y estado de jobs","Logs y métricas por época","Pausar / reanudar / cancelar","Errores y recuperación"] },
    { id:"checkpoints", label:"Checkpoints & Export", title:"Checkpoints & Export", description:"Gestión de checkpoints y preparación de modelos resultantes.", items:["Guardar y validar checkpoints","Evaluación intermedia","Exportación y conversión","Registro del modelo derivado"] },
  ],
  "gpu-runtime": [
    { id:"gpu-monitor", label:"GPU Monitor", title:"GPU Monitor", description:"Telemetría independiente por dispositivo físico, identificado por UUID.", items:["Identidad, modelo y UUID de cada GPU","VRAM total, usada y disponible","Temperatura y utilización","Procesos y consumo por dispositivo"] },
    { id:"gpu-configuration", label:"GPU Configuration", title:"GPU Configuration", description:"Configuración controlada de recursos y parámetros de ejecución.", items:["GPU Layers y GPU Offload","Context Size, Batch y Micro-batch","KV Cache y tipos K/V","Flash Attention y límites de memoria"] },
    { id:"memory-rag", label:"Memory & RAG", title:"Memory & RAG", description:"Parámetros de memoria contextual y recuperación aumentada.", items:["Embeddings y dimensiones","Chunking y solapamiento","Top-K, umbral y reranking","Presupuesto de tokens y estrategia RAG"] },
    { id:"generation-optimization", label:"Generation Optimization", title:"Generation Optimization", description:"Configuración y medición del rendimiento de generación.", items:["Temperature, Top-P, Top-K y Min-P","Repeat Penalty y Max Tokens","Threads y CPU MoE","Tokens/s, latencia y consumo durante generación"] },
    { id:"auto-optimizer", label:"Auto Optimizer", title:"Auto Optimizer", description:"Búsqueda controlada de configuraciones compatibles con el hardware y el modelo.", items:["Diagnóstico de capacidad","Exploración de parámetros","Restricciones y límites de seguridad","Comparación de configuraciones candidatas"] },
    { id:"profiles-calibration", label:"Profiles & Calibration", title:"Profiles & Calibration", description:"Gestión de perfiles reproducibles de GPU, runtime y modelo.", items:["Guardar y versionar perfiles","Actualizar y restaurar configuraciones","Calibración por GPU y runtime","Hash y trazabilidad de configuración"] },
    { id:"multi-objective", label:"Multi-objective Optimization", title:"Multi-objective Optimization", description:"Optimización experimental con métricas y restricciones explícitas.", items:["Tokens/s y latencia","VRAM y contexto efectivo","Calidad y estabilidad de salida","Frontera de Pareto y comparación de perfiles"] },
  ],
  evaluation: [
    { id:"batteries", label:"Batteries & Datasets", title:"Batteries & Datasets", description:"Administración de baterías de evaluación versionadas.", items:["Catálogo de baterías","Preguntas, casos y etiquetas","Hash y control de versiones","Cobertura y criterios de inclusión"] },
    { id:"protocols", label:"Protocols & Rubrics", title:"Protocols & Rubrics", description:"Definición del protocolo experimental y criterios de puntuación.", items:["Dimensiones de evaluación","Rúbricas y escalas","Reglas de ejecución","Criterios de validez"] },
    { id:"execution", label:"Evaluation Runs", title:"Evaluation Runs", description:"Configuración y ejecución reproducible de evaluaciones.", items:["Modelo, runtime y parámetros","Límites de contexto y tokens","Progreso, logs y errores","Reanudación y control de ejecución"] },
    { id:"results", label:"Results & Analysis", title:"Results & Analysis", description:"Análisis de resultados por pregunta, dimensión y modelo.", items:["Puntuaciones y desglose","Respuestas y trazas","Comparación entre modelos","Análisis de fallos y casos límite"] },
    { id:"regression", label:"Regression", title:"Regression & Acceptance", description:"Control de regresiones y criterios de aceptación.", items:["Comparación contra baseline","Detección de regresiones","Umbrales de aceptación","Informe de aprobación / rechazo"] },
  ],
  memory: [
    { id:"sources", label:"Sources & Collections", title:"Sources & Collections", description:"Registro de fuentes y colecciones de conocimiento.", items:["Archivos y fuentes admitidas","Colecciones y namespaces","Procedencia y permisos","Versionado e indexación"] },
    { id:"ingestion", label:"Ingestion & Chunking", title:"Ingestion & Chunking", description:"Pipeline de preparación e indexación de documentos.", items:["Extracción y normalización","Chunking y solapamiento","Metadatos y filtros","Errores y reindexación"] },
    { id:"retrieval", label:"Retrieval Strategies", title:"Retrieval Strategies", description:"Configuración de búsqueda semántica e híbrida.", items:["Embeddings y vector store","Búsqueda semántica / híbrida","Top-K y umbrales","Reranking y filtros"] },
    { id:"continuity", label:"Continuity & Memory", title:"Continuity & Memory", description:"Persistencia y recuperación de contexto entre sesiones.", items:["Memoria de trabajo y persistente","Normalización y deduplicación","Continuidad de conversaciones","Políticas de retención"] },
    { id:"memory-tests", label:"Memory Evaluation", title:"Memory Evaluation", description:"Medición de precisión y calidad de recuperación.", items:["Recall y precision","Pertinencia y grounding","Pruebas de continuidad","Casos de recuperación fallida"] },
  ],
  experiments: [
    { id:"registry", label:"Experiment Registry", title:"Experiment Registry", description:"Registro central de experimentos y sus estados.", items:["Alta y descripción","Objetivo e hipótesis","Responsables y etiquetas","Estado y ciclo de vida"] },
    { id:"campaigns", label:"Campaigns", title:"Campaigns & Snapshots", description:"Agrupación de ejecuciones con configuración congelada.", items:["Campañas y lotes","Campaign Snapshot","Configuración inmutable","Reanudación y cierre"] },
    { id:"design", label:"Experiment Design", title:"Experiment Design", description:"Diseño de comparaciones controladas y variables.", items:["Variables independientes","Baseline y grupos A/B","Repeticiones y semillas","Criterios de comparación"] },
    { id:"tracking", label:"Runs & Tracking", title:"Runs & Tracking", description:"Seguimiento de ejecuciones y sus artefactos.", items:["Registro de cada run","Parámetros efectivos","Logs, métricas y artefactos","Relación con modelo y hardware"] },
    { id:"comparison", label:"Compare & Regressions", title:"Compare & Regressions", description:"Comparación histórica y detección de cambios.", items:["Comparación entre runs","Diferencias de configuración","Tendencias y regresiones","Reproducibilidad"] },
  ],
  benchmark: [
    { id:"performance", label:"Performance Benchmark", title:"Performance Benchmark", description:"Medición de rendimiento de inferencia y generación.", items:["Tokens/s de entrada y salida","Time to First Token","Latencia total y por token","Throughput concurrente"] },
    { id:"resources", label:"Resource Benchmark", title:"Resource Benchmark", description:"Medición de consumo de recursos durante pruebas.", items:["VRAM y RAM","Utilización GPU / CPU","Temperatura y potencia disponible","Picos y estabilidad"] },
    { id:"quality", label:"Quality Benchmark", title:"Quality Benchmark", description:"Medición de calidad junto al rendimiento.", items:["Exactitud y rúbricas","Consistencia de respuestas","Calidad por dimensión","Trade-off calidad / velocidad"] },
    { id:"suites", label:"Benchmark Suites", title:"Benchmark Suites", description:"Definición de suites repetibles y comparables.", items:["Perfiles de carga","Prompts y escenarios","Concurrencia y duración","Repeticiones y control ambiental"] },
    { id:"evidence", label:"Evidence Packages", title:"Evidence Packages", description:"Consolidación de resultados verificables.", items:["Manifiestos y hashes","Logs y métricas originales","Entorno y versiones","Informe reproducible"] },
  ],
  "project-memory": [
    { id:"overview", label:"Centro de dirección", title:"Centro de dirección", description:"Situación global del proyecto, frentes activos, bloqueos y decisiones que requieren intervención.", items:["Estado general y avance","Actividades en curso","Desviaciones y bloqueos","Próximas decisiones"] },
    { id:"structure", label:"WBS / Estructura", title:"WBS / Estructura del proyecto", description:"Descomposición jerárquica del proyecto en módulos, submódulos, actividades y entregables.", items:["Jerarquía del laboratorio","Módulos y submódulos","Actividades y subactividades","Entregables y criterios de aceptación"] },
    { id:"roadmap", label:"Actividades y avance", title:"Actividades y avance", description:"Estado de ejecución, responsable, progreso, prioridad y siguiente acción.", items:["Estados de ejecución","Responsables humanos y agentes","Prioridades y bloqueos","Siguiente acción autorizada"] },
    { id:"schedule", label:"Cronograma / Gantt", title:"Cronograma / Gantt", description:"Planificación temporal, duraciones, dependencias, hitos y comparación entre línea base y avance real.", items:["Fechas y duraciones","Dependencias y ruta crítica","Hitos y entregables","Planificado frente a real"] },
    { id:"activity", label:"Actividad en vivo", title:"Actividad en vivo", description:"Observación de conversaciones instrumentadas, sesiones de agentes, comandos y cambios locales. No se declara en vivo hasta conectar sus fuentes.", items:["Conversaciones y decisiones","Sesiones y acciones de agentes","Cambios locales sin commit","Desviaciones respecto de la tarea"] },
    { id:"resources", label:"Agentes y GPUs", title:"Agentes y GPUs", description:"Relación observable entre proyecto, actividad, agente, sesión, modelo, proceso y GPU física.", items:["Agentes y sesiones","Modelos y runtimes","GPU por UUID y procesos","Asignación y consumo de recursos"] },
    { id:"decisions", label:"Decisiones", title:"Registro de decisiones", description:"Decisiones vigentes, razones, alternativas y cambios de criterio.", items:["Decisiones aprobadas","Justificación","Alternativas descartadas","Historial de decisiones"] },
    { id:"evidence", label:"Evidencias", title:"Evidencias y trazabilidad", description:"Evidencias observadas y verificadas: archivos, diffs, pruebas, commits, PR, CI e informes.", items:["Cambios y diffs locales","Pruebas y resultados CI","Commits y pull requests","Criterios de verificación y aceptación"] },
    { id:"continuity", label:"Continuidad e integridad", title:"Continuidad e integridad", description:"Punto de reanudación, historial auditable, persistencia y recuperación segura del trabajo.", items:["Último punto válido","Puntos de recuperación","Historial de eventos","Persistencia y consistencia"] },
  ],
  integration: [
    { id:"contracts", label:"Exchange Contracts", title:"Exchange Contracts", description:"Contratos explícitos para intercambio con IA-ARE.", items:["Esquemas de entrada y salida","Versionado de contratos","Validación de payloads","Compatibilidad hacia atrás"] },
    { id:"artifacts", label:"Approved Artifacts", title:"Approved Artifacts", description:"Selección de artefactos autorizados para intercambio.", items:["Modelos y resultados aprobados","Evidencias asociadas","Hashes y procedencia","Lista de exclusión"] },
    { id:"validation", label:"Integrity Validation", title:"Integrity Validation", description:"Verificación de integridad antes y después del intercambio.", items:["Validación de esquema","SHA-256 y consistencia","Reglas de aceptación","Registro de incidencias"] },
    { id:"delivery", label:"Delivery & Audit", title:"Delivery & Audit", description:"Trazabilidad de entregas entre sistemas.", items:["Paquetes de entrega","Registro de recepción","Historial y auditoría","Rechazo y reintento controlado"] },
  ],
};

function GpuMonitorWorkspace() {
  const [snapshot, setSnapshot] = useState<GpuSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = await iaLabApi.gpus();
        if (!active) return;
        setSnapshot(result);
        setError(null);
      } catch (cause) {
        if (!active) return;
        setError(cause instanceof ApiError
          ? (cause.status === 0 ? "No se pudo conectar con IA-LAB API." : cause.message)
          : "Error inesperado consultando telemetría GPU.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    const timer = window.setInterval(() => { void load(); }, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [refreshKey]);

  const capturedAt = snapshot?.captured_at
    ? new Date(snapshot.captured_at).toLocaleString()
    : "Sin captura disponible";
  const mib = (value: number | null) => value === null ? "N/D" : `${value.toLocaleString()} MiB`;
  const percent = (used: number | null, total: number | null) =>
    used === null || total === null || total <= 0 ? null : Math.min(100, Math.max(0, used / total * 100));

  return <section className="ail-module-view ail-gpu-monitor">
    <div className="ail-gpu-toolbar">
      <div><div className="ail-module-kicker">SYSTEM / HARDWARE TELEMETRY</div>
        <h1>GPU Monitor</h1>
        <p>Fuente canónica: lectura directa de nvidia-smi en el host donde se ejecuta IA-LAB API.</p>
      </div>
      <button type="button" onClick={() => { setLoading(true); setRefreshKey(key => key + 1); }}>Actualizar</button>
    </div>
    <div className="ail-gpu-source">
      <span className={snapshot?.available ? "ail-gpu-indicator online" : "ail-gpu-indicator"} />
      <strong>{loading && !snapshot ? "Consultando host…" : snapshot?.available ? "TELEMETRÍA DISPONIBLE" : "TELEMETRÍA NO DISPONIBLE"}</strong>
      <span>Fuente: {snapshot?.source ?? "nvidia-smi"}</span>
      <span>Captura: {capturedAt}</span>
      {snapshot?.available && <span>{snapshot.devices.length} dispositivo(s)</span>}
    </div>
    {error && <div className="ail-gpu-alert"><strong>Error de conexión</strong><p>{error}</p></div>}
    {snapshot && !snapshot.available && <div className="ail-gpu-alert"><strong>Host sin telemetría NVIDIA disponible</strong><p>{snapshot.reason ?? "La fuente no devolvió información."}</p></div>}
    {snapshot?.available && snapshot.devices.length === 0 &&
      <div className="ail-gpu-alert"><strong>No se detectaron GPU NVIDIA</strong><p>La fuente respondió correctamente, pero no reportó dispositivos.</p></div>}
    {snapshot?.available && snapshot.devices.length > 0 && <div className="ail-gpu-device-grid">
      {snapshot.devices.map(device => {
        const usage = percent(device.memory_used_mib, device.memory_total_mib);
        return <article className="ail-gpu-device" key={device.uuid}>
          <header><div><span>DISPOSITIVO FÍSICO</span><h2>{device.name}</h2></div>
            <span className="ail-gpu-live">DETECTADA</span></header>
          <div className="ail-gpu-uuid">{device.uuid}</div>
          <div className="ail-gpu-metrics">
            <div><span>VRAM USADA</span><strong>{mib(device.memory_used_mib)}</strong></div>
            <div><span>VRAM LIBRE</span><strong>{mib(device.memory_free_mib)}</strong></div>
            <div><span>VRAM TOTAL</span><strong>{mib(device.memory_total_mib)}</strong></div>
            <div><span>UTILIZACIÓN</span><strong>{device.utilization_percent === null ? "N/D" : `${device.utilization_percent}%`}</strong></div>
            <div><span>TEMPERATURA</span><strong>{device.temperature_c === null ? "N/D" : `${device.temperature_c} °C`}</strong></div>
            <div><span>DRIVER</span><strong>{device.driver_version ?? "N/D"}</strong></div>
            <div><span>ESTADO P</span><strong>{device.performance_state ?? "N/D"}</strong></div>
            <div><span>POTENCIA</span><strong>{device.power_draw_w === null ? "N/D" : `${device.power_draw_w} W`}</strong></div>
            <div><span>VENTILADOR</span><strong>{device.fan_percent === null ? "N/D" : `${device.fan_percent}%`}</strong></div>
            <div><span>PCIe</span><strong>{device.pcie_link_generation === null || device.pcie_link_width === null ? "N/D" : `Gen${device.pcie_link_generation} ×${device.pcie_link_width}`}</strong></div>
            <div><span>GRAPHICS / SM</span><strong>{device.graphics_clock_mhz === null || device.sm_clock_mhz === null ? "N/D" : `${device.graphics_clock_mhz} / ${device.sm_clock_mhz} MHz`}</strong></div>
            <div><span>MEMORY CLOCK</span><strong>{device.memory_clock_mhz === null ? "N/D" : `${device.memory_clock_mhz} MHz`}</strong></div>
          </div>
          <div className="ail-gpu-memory-bar" aria-label="Uso de memoria GPU">
            <span style={{ width: usage === null ? "0%" : `${usage}%` }} />
          </div>
          <small>{usage === null ? "Porcentaje de memoria no calculable con la lectura actual." : `${usage.toFixed(1)}% de VRAM ocupada`}</small>
          <div className="ail-gpu-integrity"><strong>PROCESOS COMPUTE</strong>
            {!device.processes_available
              ? <p>Inventario de procesos no disponible{snapshot.processes_reason ? `: ${snapshot.processes_reason}` : "."}</p>
              : device.processes.length === 0
                ? <p>Sin procesos compute reportados.</p>
                : <div className="ail-gpu-process-list">{device.processes.map((process, index) =>
                    <div key={`${process.pid ?? "pid"}-${index}`}>
                      <span>{process.name ?? "Proceso sin nombre"} · PID {process.pid ?? "N/D"}</span>
                      <strong>{process.memory_used_mib === null ? "N/D" : `${process.memory_used_mib.toLocaleString()} MiB`}</strong>
                    </div>)}</div>}
          </div>
        </article>;
      })}
    </div>}
    {!snapshot && !error && loading && <div className="ail-gpu-alert">Esperando la primera lectura de la API.</div>}
    <div className="ail-gpu-integrity"><strong>REGLAS DE INTEGRIDAD</strong>
      <ul><li>Cada dispositivo se identifica por UUID, no por índice CUDA.</li>
        <li>La VRAM de GPU distintas nunca se suma.</li>
        <li>Los valores N/D indican métricas no reportadas por el controlador.</li>
        <li>Actualización automática cada 5 segundos mientras esta vista está abierta.</li></ul>
    </div>
  </section>;
}

function ModuleWorkspace({ active, sectionId }: { active: ModuleId; sectionId: string }) {
  const section = moduleSections[active]?.find(item => item.id === sectionId) ?? moduleSections[active]?.[0];
  if (active === "gpu-runtime" && section?.id === "gpu-monitor") return <GpuMonitorWorkspace />;
  if (!section) return <section className="ail-module-view"><h1>Dashboard</h1><p>Vista general del laboratorio IA-LAB.</p></section>;
  return <section className="ail-module-view">
    <div className="ail-module-kicker">IA-LAB / {active.toUpperCase().replace("-", " ")}</div>
    <h1>{section.title}</h1>
    <p>{section.description}</p>
    <div className="ail-module-grid">{section.items.map((label, index) =>
      <article className="ail-module-card" key={label}>
        <span>0{index + 1}</span><strong>{label}</strong><small>Alcance funcional previsto · implementación pendiente</small>
      </article>)}</div>
    <div className="ail-module-warning"><strong>ESTADO: MAPA FUNCIONAL</strong>
      <p>Esta pantalla define el alcance del submódulo. No representa una función operativa ni genera datos simulados. Cada capacidad requerirá contrato de servicio, implementación y pruebas de aceptación.</p>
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
  const [gpuSnapshot, setGpuSnapshot] = useState<GpuSnapshot | null>(null);
  const [runtimeList, setRuntimeList] = useState<RuntimeStatus[]>([]);
  const [modelList, setModelList] = useState<AvailableModel[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);
  const [apiConnected, setApiConnected] = useState(false);
  const [sendingA, setSendingA] = useState(false);
  const [sendingB, setSendingB] = useState(false);
  const [errorA, setErrorA] = useState<string | null>(null);
  const [errorB, setErrorB] = useState<string | null>(null);
  const [workItems, setWorkItems] = useState<ProjectMemoryItem[]>([]);
  const [workItemA, setWorkItemA] = useState("");
  const [workItemB, setWorkItemB] = useState("");
  const [sessionA] = useState(() => `hpu-a-${Date.now()}-${Math.random().toString(36).slice(2,8)}`);
  const [sessionB] = useState(() => `hpu-b-${Date.now()}-${Math.random().toString(36).slice(2,8)}`);

  const [showModule, setShowModule] = useState(false);
  const [activeSection, setActiveSection] = useState("gpu-monitor");

  const activeModuleMeta = useMemo(() => modules.find(item => item.id === activeModule), [activeModule]);
  const activeSectionMeta = useMemo(() => moduleSections[activeModule]?.find(item => item.id === activeSection), [activeModule, activeSection]);
  const activeLabel = activeModuleMeta?.label ?? "Dashboard";
  const updateConfigA = (patch: Partial<WorkspaceConfig>) => setConfigA(current => ({ ...current, ...patch }));
  const updateConfigB = (patch: Partial<WorkspaceConfig>) => setConfigB(current => ({ ...current, ...patch }));

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      const [gpuResult, runtimeResult, modelResult, projectResult] = await Promise.allSettled([
        iaLabApi.gpus(), iaLabApi.runtimes(), iaLabApi.models(), iaLabApi.projectMemory(),
      ]);
      if (!active) return;
      const failures: string[] = [];
      if (gpuResult.status === "fulfilled") setGpuSnapshot(gpuResult.value);
      else failures.push(`GPU: ${gpuResult.reason instanceof Error ? gpuResult.reason.message : "error"}`);
      if (runtimeResult.status === "fulfilled") setRuntimeList(runtimeResult.value.runtimes);
      else failures.push(`Runtimes: ${runtimeResult.reason instanceof Error ? runtimeResult.reason.message : "error"}`);
      if (modelResult.status === "fulfilled") setModelList(modelResult.value.models);
      else failures.push(`Modelos: ${modelResult.reason instanceof Error ? modelResult.reason.message : "error"}`);
      if (projectResult.status === "fulfilled") setWorkItems(projectResult.value.items);
      else failures.push(`Project Director: ${projectResult.reason instanceof Error ? projectResult.reason.message : "error"}`);
      const connected = runtimeResult.status === "fulfilled" || gpuResult.status === "fulfilled";
      setApiConnected(connected);
      setApiError(failures.length === 3 ? failures.join(" · ") : null);
    };
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, 10000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const sendToRuntime = async (side: Side) => {
    const config = side === "A" ? configA : configB;
    const draft = side === "A" ? draftA.trim() : draftB.trim();
    if (!draft || !config.runtime || !config.model) return;
    const setSending = side === "A" ? setSendingA : setSendingB;
    const setError = side === "A" ? setErrorA : setErrorB;
    const setMessages = side === "A" ? setMessagesA : setMessagesB;
    const setDraft = side === "A" ? setDraftA : setDraftB;
    const currentMessages = side === "A" ? messagesA : messagesB;
    const sessionId = side === "A" ? sessionA : sessionB;
    const workItemId = side === "A" ? workItemA : workItemB;
    const runtime = runtimeList.find(item => item.id === config.runtime);
    const observedGpuUuid = runtime?.gpu_assignment_status === "matched" ? runtime.observed_gpu_uuid : null;
    const recordActivity = async (event: {
      event_type: string; source: string; summary: string; actor_type: string;
      actor_id: string; session_id: string; runtime_id: string; model_id: string;
      gpu_uuid: string | null; payload: Record<string, unknown>;
    }) => {
      try { await iaLabApi.appendProjectActivityEvent({ ...event, work_item_id: workItemId || null,
        process_pid: runtime?.gpu_process_pid ?? null, confidence: observedGpuUuid ? 1 : 0.65 }); }
      catch { /* Activity logging must not break inference; ingestion errors remain non-blocking. */ }
    };
    setSending(true);
    setError(null);
    const timestamp = () => new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const userMessage: ChatMessage = { id: Date.now(), role: "user", text: draft, timestamp: timestamp() };
    setMessages(current => [...current, userMessage]);
    setDraft("");
    await recordActivity({
      event_type: "chat_message", source: "hpu_chat", summary: `HPU ${side} · consulta: ${redactActivityText(draft).slice(0, 500)}`,
      actor_type: "human", actor_id: "workspace-user", session_id: sessionId,
      runtime_id: config.runtime, model_id: config.model, gpu_uuid: observedGpuUuid,
      payload: { role: "user", content: redactActivityText(draft).slice(0, 8000), truncated: draft.length > 8000 },
    });
    const assignedItem = workItems.find(item => item.item_id === workItemId);
    if (assignedItem && ["not_started", "planned"].includes(assignedItem.status)) {
      const today = new Date().toISOString().slice(0, 10);
      try { await iaLabApi.updateProjectMemoryItem(workItemId, { status: "in_progress", actual_start: today }); }
      catch { /* Progress tracking must not block the model request. */ }
    }
    try {
      const messages = [
        ...(config.systemPrompt.trim() ? [{ role: "system" as const, content: config.systemPrompt.trim() }] : []),
        ...(side === "A" ? topPromptA : topPromptB).trim()
          ? [{ role: "system" as const, content: (side === "A" ? topPromptA : topPromptB).trim() }] : [],
        ...currentMessages.map(message => ({ role: message.role, content: message.text })),
        { role: "user" as const, content: draft },
      ];
      const result = await iaLabApi.chat({
        runtime_id: config.runtime, model: config.model, messages,
        temperature: config.temperature, top_p: config.topP, top_k: config.topK,
        min_p: config.minP, repeat_penalty: config.repeatPenalty, max_tokens: config.maxTokens,
      });
      const payload = result.response as {
        choices?: Array<{ message?: { content?: unknown }; finish_reason?: unknown }>;
        usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number };
        timings?: { predicted_per_second?: number; predicted_n?: number; prompt_n?: number };
      };
      const answer = payload.choices?.[0]?.message?.content;
      const finishReason = typeof payload.choices?.[0]?.finish_reason === "string"
        ? payload.choices[0].finish_reason : "n/d";
      if (typeof answer !== "string" || !answer.trim()) {
        const reasoning = payload.choices?.[0]?.message &&
          typeof (payload.choices[0].message as { reasoning_content?: unknown }).reasoning_content === "string"
          ? " reasoning_content presente" : " sin reasoning_content";
        const usageSummary = payload.usage?.total_tokens !== undefined
          ? " · tokens totales: " + payload.usage.total_tokens : "";
        throw new Error(
          "El runtime respondió sin contenido final (finish_reason=" + finishReason + ";" + reasoning + usageSummary + "). Aumenta el máximo de salida si el presupuesto se agotó durante el razonamiento."
        );
      }
      const usage = payload.usage;
      const timings = payload.timings;
      const telemetryParts = [
        `finish: ${finishReason}`,
        usage?.total_tokens !== undefined ? `tokens: ${usage.total_tokens}` : null,
        timings?.predicted_per_second !== undefined
          ? `generación: ${timings.predicted_per_second.toFixed(1)} tok/s` : null,
      ].filter(Boolean);
      const telemetry = telemetryParts.join(" · ");
      setMessages(current => [...current, {
        id: Date.now() + 1, role: "assistant", text: answer, timestamp: timestamp(),
        ...(telemetry ? { telemetry } : {}),
      }]);
      await recordActivity({
        event_type: "chat_message", source: "hpu_chat", summary: `HPU ${side} · respuesta: ${redactActivityText(answer).slice(0, 500)}`,
        actor_type: "model", actor_id: config.model, session_id: sessionId,
        runtime_id: config.runtime, model_id: config.model, gpu_uuid: observedGpuUuid,
        payload: { role: "assistant", content: redactActivityText(answer).slice(0, 8000), truncated: answer.length > 8000, finish_reason: finishReason, usage: usage ?? null, timings: timings ?? null },
      });
    } catch (error) {
      const message = error instanceof ApiError
        ? `${error.message} (HTTP ${error.status || "sin conexión"})`
        : error instanceof Error ? error.message : "Error desconocido durante la inferencia";
      setError(message);
      const safeMessage = redactActivityText(message);
      await recordActivity({
        event_type: "chat_error", source: "hpu_chat", summary: `HPU ${side} · error de inferencia: ${safeMessage.slice(0, 400)}`,
        actor_type: "runtime", actor_id: config.runtime, session_id: sessionId,
        runtime_id: config.runtime, model_id: config.model, gpu_uuid: observedGpuUuid,
        payload: { error: safeMessage.slice(0, 2000) },
      });
    } finally {
      setSending(false);
    }
  };


  return <main className="ail-app">
    <header className="ail-topbar">
      <div className="ail-brand"><div className="ail-brand-mark">AI</div><div><strong>IA-LAB</strong><small>INDEPENDENT AI RESEARCH LAB</small></div></div>
      <nav className="ail-module-nav" aria-label="Módulos IA-LAB">
        {modules.map(item => <button key={item.id} type="button"
          title={item.description}
          className={activeModule === item.id ? "active" : ""}
          aria-current={activeModule === item.id ? "page" : undefined}
          onClick={() => { setActiveModule(item.id); setShowModule(item.id !== "dashboard"); setActiveSection(moduleSections[item.id]?.[0]?.id ?? ""); }}>
          {item.label}
        </button>)}
      </nav>
      <div className="ail-top-status"><i /> FRONTEND LOCAL</div>
    </header>

    <div className="ail-mainbar">
      <div><span>LABORATORIO CENTRAL</span><strong>{activeLabel}</strong></div>
      <div className="ail-mainbar-right"><span className="ail-pill">A / B INDEPENDIENTES</span><span className="ail-pill ail-pill-muted">API: ESTADO POR MÓDULO</span></div>
    </div>

    <div className="ail-context-tooltip"><span>DESCRIPCIÓN DEL MÓDULO</span><strong>{activeLabel}</strong><p>{activeModuleMeta?.description}</p>{activeSectionMeta && <><span>SUBMÓDULO ACTIVO · {activeSectionMeta.label}</span><p>{activeSectionMeta.description}</p></>}</div>

    {showModule && moduleSections[activeModule] && <nav className="ail-submodule-nav" aria-label={`Submódulos de ${activeLabel}`}>
      {moduleSections[activeModule]!.map(section => <button key={section.id} type="button"
        className={activeSection === section.id ? "active" : ""}
        aria-current={activeSection === section.id ? "page" : undefined}
        title={section.description}
        onClick={() => setActiveSection(section.id)}>{section.label}</button>)}
    </nav>}

    {showModule && activeModule === "project-memory" ? <div className="ail-module-shell"><button type="button" className="ail-back" onClick={() => { setActiveModule("dashboard"); setShowModule(false); }}>← Volver al cockpit</button><ProjectMemoryWorkspace /></div> : showModule && activeModule !== "dashboard" ? <div className="ail-module-shell">
      <button type="button" className="ail-back" onClick={() => { setActiveModule("dashboard"); setShowModule(false); }}>← Volver al cockpit</button>
      <ModuleWorkspace active={activeModule} sectionId={activeSection} />
    </div> : <div className="ail-five-panel">
      <WorkspaceVariables side="A" config={configA} update={updateConfigA} gpus={gpuSnapshot} runtimes={runtimeList} models={modelList} apiError={apiError} />
      <HpuWorkspace side="A" config={configA} messages={messagesA} topPrompt={topPromptA} setTopPrompt={setTopPromptA} draft={draftA} setDraft={setDraftA} onSend={() => void sendToRuntime("A")} sending={sendingA} error={errorA} connected={apiConnected} workItems={workItems} workItemId={workItemA} onWorkItemChange={setWorkItemA} />
      <HpuWorkspace side="B" config={configB} messages={messagesB} topPrompt={topPromptB} setTopPrompt={setTopPromptB} draft={draftB} setDraft={setDraftB} onSend={() => void sendToRuntime("B")} sending={sendingB} error={errorB} connected={apiConnected} workItems={workItems} workItemId={workItemB} onWorkItemChange={setWorkItemB} />
      <WorkspaceVariables side="B" config={configB} update={updateConfigB} gpus={gpuSnapshot} runtimes={runtimeList} models={modelList} apiError={apiError} />
      <CopilotPanel />
    </div>}

    <footer className="ail-footer">
      <span>IA-LAB · PRODUCTO INDEPENDIENTE</span>
      <span>Sin ejecución simulada · Sin dependencia de SICL / ARKI</span>
      <span>Workspace A y B aislados</span>
    </footer>
  </main>;
}
