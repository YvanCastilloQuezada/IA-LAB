// Adapted from YvanCastilloQuezada/sicl-web@a7707cd502e1c99d4f24e3938d7708cbda8fec7d
// Original: client/src/pages/ArkiAiLabPage.tsx
// Scope: self-contained fine-tuning configuration UI; no backend job execution.
import React from "react";
import { useMemo, useState, type ReactNode } from "react";
import {
  Activity, BrainCircuit, CheckCircle2, ChevronRight,
  CircleAlert, Cpu, Database, FileCheck2, FlaskConical, Gauge,
  Layers3, LockKeyhole, Play, ShieldCheck, SlidersHorizontal
} from "lucide-react";

type WorkspaceTab = "overview" | "models" | "datasets" | "training" | "evaluation" | "registry";
type Method = "LoRA" | "QLoRA" | "FULL_FINE_TUNING";

const tabs: Array<{ id: WorkspaceTab; label: string; icon: typeof BrainCircuit }> = [
  { id: "overview", label: "Resumen", icon: Activity },
  { id: "models", label: "Modelos base", icon: BrainCircuit },
  { id: "datasets", label: "Datasets", icon: Database },
  { id: "training", label: "Afinamiento", icon: SlidersHorizontal },
  { id: "evaluation", label: "Evaluación", icon: FlaskConical },
  { id: "registry", label: "Versiones", icon: Layers3 },
];

const models = [
  {
    id: "gemma4-coder-12b",
    name: "Gemma 4 Coder 12B",
    artifact: "GGUF · cuantizado",
    role: "Modelo de inferencia identificado en el laboratorio",
    gpu: "RTX 3060 · 12 GB",
    training: "No verificado",
    note: "El archivo GGUF actual no se considera fuente entrenable. Se requiere identificar el checkpoint original compatible.",
  },
  {
    id: "gemma4-e2b",
    name: "Gemma 4 E2B",
    artifact: "GGUF · cuantizado",
    role: "Modelo ligero de inferencia identificado en el laboratorio",
    gpu: "RTX A400 · 4 GB",
    training: "No verificado",
    note: "No asumir compatibilidad de entrenamiento a partir del GGUF. Validar checkpoint, arquitectura y memoria.",
  },
  {
    id: "fluently-qwen3-coder-4b",
    name: "Fluently Qwen3 Coder 4B",
    artifact: "GGUF · cuantizado",
    role: "Artefacto adicional inventariado",
    gpu: "Asignación no verificada",
    training: "No verificado",
    note: "Pendiente de identificar pesos base y licencia antes de cualquier experimento.",
  },
];

const stages = [
  ["01", "Seleccionar modelo base", "Checkpoint, arquitectura, licencia y tokenizer"],
  ["02", "Preparar dataset", "Formato, procedencia, deduplicación y particiones"],
  ["03", "Definir método", "LoRA / QLoRA / ajuste completo según compatibilidad"],
  ["04", "Preflight", "VRAM, almacenamiento, dependencias y límites"],
  ["05", "Entrenar adaptador", "Job aislado, logs, checkpoints y cancelación segura"],
  ["06", "Evaluar regresiones", "Baseline, batería fija, métricas y revisión humana"],
  ["07", "Registrar versión", "Manifiesto, hashes, artefactos y aprobación"],
] as const;

function Pill({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "amber" | "green" | "blue" }) {
  const tones = {
    muted: "border-slate-700 bg-slate-900 text-slate-300",
    amber: "border-amber-700/60 bg-amber-950/40 text-amber-200",
    green: "border-emerald-700/60 bg-emerald-950/40 text-emerald-200",
    blue: "border-sky-700/60 bg-sky-950/40 text-sky-200",
  };
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-1 text-[10px] font-semibold tracking-wide ${tones[tone]}`}>{children}</span>;
}

function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-xl border border-[#263c50] bg-[#0c1b2a] ${className}`}>{children}</section>;
}

export default function TrainingFineTuningPage() {
  const [tab, setTab] = useState<WorkspaceTab>("overview");
  const [selectedModel, setSelectedModel] = useState(models[0].id);
  const [method, setMethod] = useState<Method>("QLoRA");
  const [rank, setRank] = useState(16);
  const [epochs, setEpochs] = useState(2);
  const [learningRate, setLearningRate] = useState("0.0002");
  const [datasetName, setDatasetName] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [notice, setNotice] = useState("");

  const activeModel = useMemo(
    () => models.find((model) => model.id === selectedModel) ?? models[0],
    [selectedModel],
  );

  const prepare = () => {
    if (!datasetName.trim()) {
      setNotice("Falta seleccionar un dataset. No se ha creado ni ejecutado ningún trabajo.");
      return;
    }
    if (!acknowledged) {
      setNotice("Debes confirmar que el dataset tiene procedencia, permisos y particiones documentadas.");
      return;
    }
    setNotice("Preconfiguración local validada como borrador. No se ha enviado ningún job ni se ha iniciado entrenamiento.");
  };

  return (
    <main className="min-h-screen bg-[#07121e] px-4 py-6 text-[#e8f1f8] md:px-7">
      <div className="mx-auto max-w-[1580px]">
        <header className="mb-6 flex flex-wrap items-start justify-between gap-4 border-b border-[#263c50] pb-5">
          <div>
            <div className="mb-2 flex items-center gap-2 text-[10px] font-bold uppercase tracking-[.22em] text-sky-300">
              <span>IA-LAB · Training & Fine-Tuning</span><ChevronRight className="h-3 w-3"/><span>Inteligencia artificial</span>
            </div>
            <div className="flex items-center gap-3">
              <div className="rounded-xl border border-sky-800 bg-sky-950/60 p-3"><BrainCircuit className="h-6 w-6 text-sky-300"/></div>
              <div>
                <h1 className="text-2xl font-bold tracking-tight md:text-3xl">Afinamiento de modelos IA</h1>
                <p className="mt-1 text-sm text-slate-400">Model Fine-Tuning · adaptación, evaluación y versionamiento gobernado</p>
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone="amber">EJECUCIÓN BLOQUEADA</Pill>
            <Pill>CERO DEUDA</Pill>
          </div>
        </header>

        <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: "Modelos inventariados", value: "3", detail: "Artefactos detectados en inventario", icon: BrainCircuit },
            { label: "Datasets aprobados", value: "—", detail: "No conectados a un registro", icon: Database },
            { label: "Jobs de entrenamiento", value: "—", detail: "No existe bridge verificado", icon: Activity },
            { label: "Versiones promovidas", value: "—", detail: "Requiere evaluación y aprobación", icon: ShieldCheck },
          ].map((item) => {
            const Icon = item.icon;
            return <Panel key={item.label} className="p-4"><div className="flex items-center justify-between"><span className="text-[10px] font-bold uppercase tracking-[.14em] text-slate-400">{item.label}</span><Icon className="h-4 w-4 text-sky-300"/></div><div className="mt-3 text-2xl font-semibold">{item.value}</div><p className="mt-1 text-[11px] text-slate-500">{item.detail}</p></Panel>;
          })}
        </div>

        <nav aria-label="Secciones de afinamiento" className="mb-6 flex gap-2 overflow-x-auto pb-1">
          {tabs.map((item) => {
            const Icon = item.icon;
            return <button key={item.id} type="button" onClick={() => { setTab(item.id); setNotice(""); }} aria-current={tab === item.id ? "page" : undefined} className={`inline-flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2.5 text-xs font-semibold transition ${tab === item.id ? "border-sky-500 bg-sky-950/70 text-white" : "border-[#263c50] bg-[#0c1b2a] text-slate-400 hover:border-slate-500 hover:text-white"}`}><Icon className="h-4 w-4"/>{item.label}</button>;
          })}
        </nav>

        {tab === "overview" && <div className="grid gap-5 xl:grid-cols-[1.35fr_.85fr]">
          <Panel className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><div className="text-[10px] font-bold tracking-[.18em] text-sky-300">CICLO DE VIDA</div><h2 className="mt-2 text-lg font-semibold">Pipeline de afinamiento</h2><p className="mt-1 text-xs text-slate-400">Flujo propuesto; cada etapa requiere evidencia antes de habilitar la siguiente.</p></div><Pill tone="blue">7 ETAPAS</Pill></div>
            <div className="mt-5 space-y-3">{stages.map(([number, title, detail], index) => <div key={number} className="flex items-center gap-3 rounded-lg border border-[#263c50] bg-[#091725] p-3"><span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-950 text-xs font-bold text-sky-300">{number}</span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{title}</div><div className="mt-0.5 text-[11px] text-slate-500">{detail}</div></div><Pill>{index === 0 ? "INVENTARIO" : "PENDIENTE"}</Pill></div>)}</div>
          </Panel>
          <div className="space-y-5">
            <Panel className="p-5"><div className="flex items-center gap-2"><LockKeyhole className="h-4 w-4 text-amber-300"/><h2 className="text-sm font-semibold">Gobernanza del entrenamiento</h2></div><ul className="mt-4 space-y-3 text-xs leading-5 text-slate-300"><li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300"/>Dataset con origen, licencia, hash y particiones.</li><li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300"/>Separación entre modelo base, adaptador y modelo publicado.</li><li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300"/>Baseline y regresión antes de cualquier promoción.</li><li className="flex gap-2"><CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300"/>Sin ejecución ni promoción automática.</li></ul></Panel>
            <Panel className="p-5"><div className="flex items-center gap-2"><Gauge className="h-4 w-4 text-sky-300"/><h2 className="text-sm font-semibold">Infraestructura detectada en inspección</h2></div><div className="mt-4 space-y-3 text-xs"><div className="flex justify-between gap-3"><span className="text-slate-400">RTX 3060</span><span>12 GB · nodo independiente</span></div><div className="flex justify-between gap-3"><span className="text-slate-400">RTX A400</span><span>4 GB · nodo independiente</span></div><div className="flex justify-between gap-3"><span className="text-slate-400">Entrenamiento</span><Pill tone="amber">NO VERIFICADO</Pill></div><p className="border-t border-[#263c50] pt-3 leading-5 text-slate-500">La detección histórica de GPU y servidores de inferencia no demuestra disponibilidad de VRAM ni compatibilidad de entrenamiento en este momento.</p></div></Panel>
          </div>
        </div>}

        {tab === "models" && <Panel className="p-5"><div className="mb-4"><h2 className="text-lg font-semibold">Registro de modelos base</h2><p className="mt-1 text-xs text-slate-400">Inventario observado en el laboratorio. No equivale a checkpoints entrenables.</p></div><div className="space-y-3">{models.map((model) => <article key={model.id} className="rounded-lg border border-[#263c50] bg-[#091725] p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold">{model.name}</h3><p className="mt-1 text-xs text-slate-500">{model.artifact} · {model.role}</p></div><Pill tone="amber">ENTRENAMIENTO NO VERIFICADO</Pill></div><div className="mt-3 grid gap-2 text-xs sm:grid-cols-2"><div><span className="text-slate-500">GPU observada:</span> {model.gpu}</div><div><span className="text-slate-500">Compatibilidad:</span> {model.training}</div></div><p className="mt-3 text-xs leading-5 text-amber-100/80">{model.note}</p></article>)}</div></Panel>}

        {tab === "datasets" && <div className="grid gap-5 xl:grid-cols-[1fr_1fr]"><Panel className="p-5"><h2 className="text-lg font-semibold">Gestión de datasets</h2><p className="mt-1 text-xs text-slate-400">Un dataset de afinamiento debe ser versionado y auditable.</p><div className="mt-5 space-y-3">{["Identidad y hash SHA-256","Origen y licencia de uso","Esquema y validación de registros","Deduplicación y control de contaminación","Particiones train / validation / test","Datos sensibles y política de retención"].map((label) => <div key={label} className="flex items-center gap-2 rounded-lg border border-[#263c50] bg-[#091725] p-3 text-xs"><FileCheck2 className="h-4 w-4 shrink-0 text-sky-300"/><span>{label}</span></div>)}</div></Panel><Panel className="p-5"><div className="flex items-center gap-2"><Database className="h-5 w-5 text-sky-300"/><h2 className="font-semibold">Registro conectado</h2></div><div className="mt-5 rounded-lg border border-dashed border-slate-700 p-8 text-center"><Database className="mx-auto h-8 w-8 text-slate-600"/><p className="mt-3 text-sm font-semibold">No hay un registro de datasets conectado</p><p className="mt-2 text-xs leading-5 text-slate-500">La interfaz no inventa datasets ni muestra cantidades ficticias. La integración requerirá un servicio de catálogo y validación.</p></div></Panel></div>}

        {tab === "training" && <div className="grid gap-5 xl:grid-cols-[1.1fr_.9fr]">
          <Panel className="p-5"><div className="flex items-center gap-2"><SlidersHorizontal className="h-5 w-5 text-sky-300"/><h2 className="text-lg font-semibold">Diseñador de afinamiento</h2></div><p className="mt-1 text-xs text-slate-400">Preconfiguración visual local. No ejecuta entrenamiento.</p>
            <div className="mt-5 space-y-4">
              <label className="block text-xs font-semibold">Modelo base<select value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} className="mt-2 w-full rounded-lg border border-[#38536b] bg-[#091725] px-3 py-3 text-sm text-white">{models.map((model) => <option key={model.id} value={model.id}>{model.name}</option>)}</select></label>
              <label className="block text-xs font-semibold">Método<select value={method} onChange={(event) => setMethod(event.target.value as Method)} className="mt-2 w-full rounded-lg border border-[#38536b] bg-[#091725] px-3 py-3 text-sm text-white"><option value="QLoRA">QLoRA — adaptador con cuantización</option><option value="LoRA">LoRA — adaptador</option><option value="FULL_FINE_TUNING">Full fine-tuning — alto consumo</option></select></label>
              <label className="block text-xs font-semibold">Dataset / versión<input value={datasetName} onChange={(event) => setDatasetName(event.target.value)} placeholder="Ej. arki-instruct-v001" className="mt-2 w-full rounded-lg border border-[#38536b] bg-[#091725] px-3 py-3 text-sm text-white placeholder:text-slate-600"/></label>
              <div className="grid gap-4 sm:grid-cols-2"><label className="text-xs font-semibold">LoRA rank: {rank}<input type="range" min="4" max="64" step="4" value={rank} onChange={(event) => setRank(Number(event.target.value))} className="mt-3 w-full accent-sky-400" disabled={method === "FULL_FINE_TUNING"}/></label><label className="text-xs font-semibold">Épocas: {epochs}<input type="range" min="1" max="5" value={epochs} onChange={(event) => setEpochs(Number(event.target.value))} className="mt-3 w-full accent-sky-400"/></label></div>
              <label className="block text-xs font-semibold">Learning rate<input value={learningRate} onChange={(event) => setLearningRate(event.target.value)} inputMode="decimal" className="mt-2 w-full rounded-lg border border-[#38536b] bg-[#091725] px-3 py-3 text-sm text-white"/></label>
              <label className="flex items-start gap-3 rounded-lg border border-[#263c50] bg-[#091725] p-3 text-xs leading-5 text-slate-300"><input type="checkbox" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} className="mt-1 accent-sky-400"/>Confirmo que la procedencia, licencia, calidad y particiones del dataset han sido revisadas.</label>
              <button type="button" onClick={prepare} className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-sky-500 bg-sky-900/60 px-4 py-3 text-sm font-semibold text-white hover:bg-sky-800"><Play className="h-4 w-4"/>Validar borrador de configuración</button>
              {notice && <div role="status" className="rounded-lg border border-amber-700/60 bg-amber-950/30 p-3 text-xs leading-5 text-amber-100">{notice}</div>}
            </div>
          </Panel>
          <div className="space-y-5"><Panel className="p-5"><div className="flex items-center gap-2"><Cpu className="h-5 w-5 text-sky-300"/><h2 className="font-semibold">Preflight requerido</h2></div><div className="mt-4 space-y-3 text-xs">{[["Checkpoint entrenable","No verificado"],["Arquitectura y tokenizer","No verificado"],["VRAM libre y estimación","No verificado"],["Dependencias de entrenamiento","No verificadas"],["Dataset y licencia","Pendiente de selección"],["Directorio de salida aislado","No configurado"]].map(([label, value]) => <div key={label} className="flex justify-between gap-3 border-b border-[#263c50] pb-2"><span className="text-slate-400">{label}</span><Pill tone="amber">{value.toUpperCase()}</Pill></div>)}</div></Panel><Panel className="p-5"><div className="flex items-center gap-2"><CircleAlert className="h-5 w-5 text-amber-300"/><h2 className="font-semibold">Bloqueo de seguridad</h2></div><p className="mt-3 text-xs leading-5 text-slate-300">El modelo seleccionado es un artefacto GGUF cuantizado. La interfaz no lo trata como checkpoint entrenable. Antes de habilitar un job se requiere localizar los pesos base compatibles, validar arquitectura y calcular memoria.</p><Pill tone="amber">NO SE PUEDE ENTRENAR TODAVÍA</Pill></Panel></div>
        </div>}

        {tab === "evaluation" && <div className="grid gap-5 xl:grid-cols-2"><Panel className="p-5"><div className="flex items-center gap-2"><FlaskConical className="h-5 w-5 text-sky-300"/><h2 className="text-lg font-semibold">Evaluación antes / después</h2></div><p className="mt-2 text-xs leading-5 text-slate-400">Comparar el modelo base y el adaptado con idénticas preguntas, parámetros y criterios. Mantener separadas las pruebas de entrenamiento y la evaluación oficial.</p><div className="mt-5 grid grid-cols-2 gap-3"><div className="rounded-lg border border-[#263c50] bg-[#091725] p-4"><div className="text-[10px] uppercase text-slate-500">Baseline</div><div className="mt-2 font-semibold">No conectado</div></div><div className="rounded-lg border border-[#263c50] bg-[#091725] p-4"><div className="text-[10px] uppercase text-slate-500">Adaptado</div><div className="mt-2 font-semibold">No existe</div></div></div></Panel><Panel className="p-5"><h2 className="font-semibold">Criterios de aceptación</h2><ul className="mt-4 space-y-3 text-xs leading-5 text-slate-300">{["Métrica objetivo mejora frente al baseline","Sin regresiones críticas en tareas generales","Reproducibilidad y hashes completos","Evaluación adversarial y revisión humana","Evidencia persistida antes de promoción"].map((item) => <li key={item} className="flex gap-2"><ShieldCheck className="h-4 w-4 shrink-0 text-sky-300"/>{item}</li>)}</ul></Panel></div>}

        {tab === "registry" && <Panel className="p-5"><div className="flex items-center gap-2"><Layers3 className="h-5 w-5 text-sky-300"/><h2 className="text-lg font-semibold">Registro de adaptadores y versiones</h2></div><p className="mt-2 text-xs text-slate-400">Cada resultado debe conservar relación con modelo base, dataset, configuración, ejecución y evaluación.</p><div className="mt-5 overflow-x-auto"><table className="w-full min-w-[680px] text-left text-xs"><thead className="text-[10px] uppercase tracking-wider text-slate-500"><tr>{["Versión","Base","Adaptador","Dataset","Evaluación","Estado"].map((heading) => <th key={heading} className="border-b border-[#263c50] px-3 py-3">{heading}</th>)}</tr></thead><tbody><tr><td colSpan={6} className="px-3 py-12 text-center text-slate-500">Sin versiones registradas. No se muestran artefactos hipotéticos.</td></tr></tbody></table></div></Panel>}

        <footer className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-[#263c50] pt-4 text-[10px] uppercase tracking-wider text-slate-600"><span>IA-LAB · MODEL FINE-TUNING</span><span>NO EVIDENCE = NO GREEN</span><span>Diseño de control · Sin ejecución conectada</span></footer>
      </div>
    </main>
  );
}
