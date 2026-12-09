import React, { useState } from "react";
import {
  Activity, BookOpen, Box, Calculator, Database, Download, FileText,
  HardHat, Layers, Shield, UserRound, Sparkles, Send,
} from "lucide-react";
import AiLabCopilotPanel from "./ai-lab/AiLabCopilotPanel";
import { useCalibrationState } from "./ai-lab/calibration/useCalibrationState";
import {
  ParameterPanel, Conversation, type Mode,
} from "./ai-lab/calibration/CalibrationPrimitives";

export default function ArkiAiLabCockpitPage() {
  const state = useCalibrationState();
  const {
    modelA, setModelA, modelB, setModelB,
    paramsA, paramsB, mode, prompt, setPrompt,
    messagesA, messagesB, batteryA, batteryB,
    batteryErrorA, batteryErrorB,
    leftCollapsed, setLeftCollapsed,
    rightCollapsed, setRightCollapsed,
    notice, updateParamsA, updateParamsB,
    changeMode, loadMarkdown, registerPrompt,
  } = state;

  const [tooltipText, setTooltipText] = useState<string | null>(
    "IA-LAB • Laboratorio Central de Inteligencia Artificial"
  );
  const [copilotDraft, setCopilotDraft] = useState("");
  const [activeModule, setActiveModule] = useState("dashboard");

  const labModules = [
    {
      id: "dashboard",
      label: "Dashboard",
      description: "Panel general del laboratorio IA-LAB.",
      icon: Activity,
    },
    {
      id: "model-lab",
      label: "Model Lab",
      description: "Inventario, checkpoints, formatos, cuantizaciones y versiones.",
      icon: Box,
    },
    {
      id: "training",
      label: "Training & Fine-Tuning",
      description: "Entrenamiento, ajuste fino y experimentación con datasets.",
      icon: Layers,
    },
    {
      id: "gpu-runtime",
      label: "GPU & Runtime",
      description: "Calibración de parámetros, memoria, contexto y rendimiento.",
      icon: Calculator,
    },
    {
      id: "evaluation",
      label: "Evaluation Engine",
      description: "Baterías, protocolos y evaluación generalizada.",
      icon: BookOpen,
    },
    {
      id: "memory",
      label: "Memory Lab",
      description: "Experimentación con memoria a largo plazo.",
      icon: Database,
    },
    {
      id: "experiments",
      label: "Experiment Management",
      description: "Experimentos, campañas, comparaciones y regresiones.",
      icon: FileText,
    },
    {
      id: "benchmark",
      label: "Benchmark & Evidence",
      description: "Métricas, resultados, evidencias y certificación.",
      icon: Shield,
    },
    {
      id: "ia-are",
      label: "IA-ARE Integration",
      description: "Entrega controlada de capacidades validadas a IA-ARE.",
      icon: Download,
    },
  ];

  return (
    <main aria-label="IA-LAB Cockpit"
      className="flex h-screen w-full flex-col overflow-hidden bg-[#061522] text-[#d7e8f2]">
      {/* BARRA SUPERIOR: TOOLTIPS + MENU */}
        <div className="w-full flex-shrink-0 z-[100] relative">
{/* BARRA DE TOOLTIPS */}
        <div className="w-full flex-shrink-0 flex items-center justify-center bg-[#0f172a] border-b border-[#1e293b] h-[28px] px-4 z-[110] relative">
          <div className="flex items-center gap-2">
            {tooltipText ? (
              <>
                <div className="bg-[#38bdf8] rounded-full p-0.5"><svg className="w-2.5 h-2.5 text-black" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg></div>
                <span className="text-[#f0a35b] text-[15px] font-normal tracking-wide uppercase">{tooltipText}</span>
              </>
            ) : (
              <span className="text-[#64748b] text-[10px] font-mono uppercase tracking-widest">ARKI • Command Center</span>
            )}
          </div>
        </div>

        {/* MENÚ HORIZONTAL SUPERIOR */}
        <div className="flex items-center gap-1 border-b border-[#1e293b] bg-[#0f172a] h-[41px] px-2 whitespace-nowrap relative z-[100] overflow-x-auto overflow-y-visible">
          {/* INSTALACIÓN Y PERFIL */}
          <div className="relative flex-shrink-0 flex items-center gap-1 border-r border-[#1e293b] pr-2 mr-1">
            <button
              type="button"
              onMouseEnter={() => setTooltipText("Instalar IA-LAB como aplicación web.")}
              title="Instalar IA-LAB"
              className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg transition text-[11px] text-[#e2e8f0] hover:bg-[#f0a35b] hover:text-black hover:font-bold"
              onClick={() => window.dispatchEvent(new Event("arki:pwa-install"))}
            >
              <Download size={12} color="#38bdf8" />
              Install
            </button>

            <button
              type="button"
              onMouseEnter={() => setTooltipText("Perfil y avatar del usuario.")}
              title="Avatar"
              className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg transition text-[11px] text-[#e2e8f0] hover:bg-[#f0a35b] hover:text-black hover:font-bold"
            >
              <UserRound size={12} color="#a78bfa" />
              Avatar
            </button>
          </div>

          {/* NAVEGACIÓN PROPIA DE IA-LAB */}
          {labModules.map((module) => {
            const Icon = module.icon;
            const selected = activeModule === module.id;

            return (
              <button
                key={module.id}
                type="button"
                aria-pressed={selected}
                onClick={() => {
                  setActiveModule(module.id);
                  setTooltipText(module.description);
                }}
                onMouseEnter={() => setTooltipText(module.description)}
                title={module.description}
                className={`flex-shrink-0 flex items-center gap-1.5 px-2 py-1.5 rounded-lg transition text-[10px] ${
                  selected
                    ? "bg-[#f0a35b] text-black font-bold"
                    : "text-[#e2e8f0] hover:bg-[#1e293b]"
                }`}
              >
                <Icon
                  size={12}
                  className={selected ? "text-black" : "text-[#38bdf8]"}
                />
                {module.label}
              </button>
            );
          })}
        </div>


        </div>
        

      <div className="flex-1 min-h-0 flex overflow-hidden w-full relative">
        <aside className="w-[200px] flex-shrink-0 border-r border-[#1e293b] flex flex-col bg-[#0f172a] overflow-hidden">
          <div className="flex items-center gap-2 border-b border-[#1e293b] h-[41px] px-2 flex-shrink-0">
            <div className="w-7 h-7 rounded bg-[#f0a35b] flex items-center justify-center font-bold text-black text-sm">A</div>
            <span className="font-bold tracking-widest text-sm">ARKI <span className="text-[10px] text-[#f0a35b]">v2.0</span></span>
          </div>
          <div className="min-h-0 flex-1 overflow-hidden">
            <ParameterPanel side="A" model={modelA} setModel={setModelA}
              params={paramsA} setParams={updateParamsA}
              collapsed={leftCollapsed} onToggle={() => setLeftCollapsed(!leftCollapsed)} />
          </div>
          <div className="p-3 border-t border-[#1e293b] text-[11px] text-[#64748b] flex-shrink-0">
            <p>GPU A · Estado no verificado</p><p>Core: SICL</p>
          </div>
        </aside>

        <div className="flex-1 min-w-0 flex flex-col overflow-hidden">
          <div className="flex-1 min-h-0 flex overflow-visible relative z-0 items-start">
            <section className="flex-1 min-w-0 h-full flex flex-col overflow-hidden border-r border-[#1e293b] bg-[#0a0f16]">
              <div className="h-[38px] flex-shrink-0 flex items-center gap-2 px-3 border-b border-[#1e293b] bg-[#0f172a]">
                <span className="text-[10px] font-bold">PROMPT A/B</span>
                <input aria-label="Prompt compartido A/B" value={prompt}
                  onChange={e => setPrompt(e.target.value)}
                  placeholder="Instrucción común para ambos modelos..."
                  className="flex-1 min-w-0 bg-[#091725] border border-[#30465d] rounded px-2 py-1 text-[10px] text-white" />
                <select aria-label="Modo de comparación" value={mode}
                  onChange={e => changeMode(e.target.value as Mode)}
                  className="bg-[#091725] border border-[#30465d] rounded px-2 py-1 text-[10px]">
                  <option value="controlled">Controlado</option>
                  <option value="optimized">Independiente</option>
                </select>
                <button type="button" onClick={registerPrompt}
                  className="flex items-center gap-1 rounded border border-sky-700 px-2 py-1 text-[10px] text-sky-200">
                  <Send size={11}/> Registrar
                </button>
              </div>
              {notice && <div role="status" className="flex-shrink-0 px-3 py-1 text-[10px] text-amber-200 bg-amber-950/30 border-b border-amber-900/40">{notice}</div>}
              <div className="flex flex-1 min-h-0 overflow-hidden">
                <div className="flex-1 min-w-0 min-h-0 overflow-hidden border-r border-[#1e293b]">
                  <Conversation side="A" messages={messagesA} battery={batteryA}
                    batteryError={batteryErrorA} onBatteryFile={file => void loadMarkdown("A", file)} />
                </div>
                <div className="flex-1 min-w-0 min-h-0 overflow-hidden">
                  <Conversation side="B" messages={messagesB} battery={batteryB}
                    batteryError={batteryErrorB} onBatteryFile={file => void loadMarkdown("B", file)} />
                </div>
              </div>
            </section>

            <aside className="w-[200px] flex-shrink-0 border-r border-[#1e293b] bg-[#0f172a] flex flex-col h-[80%] mt-0 overflow-hidden">
              <div className="p-3 border-b border-[#1e293b] flex items-center justify-between flex-shrink-0">
                <span className="text-xs font-bold">CORRECCIONES</span><Sparkles size={14} className="text-[#f0a35b]"/>
              </div>
              <div className="min-h-0 flex-1 overflow-hidden">
                <ParameterPanel side="B" model={modelB} setModel={setModelB}
                  params={mode === "controlled" ? paramsA : paramsB} setParams={updateParamsB}
                  collapsed={rightCollapsed} onToggle={() => setRightCollapsed(!rightCollapsed)} />
              </div>
            </aside>

            <aside className="w-[200px] flex-shrink-0 bg-[#0f172a] flex flex-col h-[80%] mt-0 overflow-hidden">
              <div className="p-3 border-b border-[#1e293b] flex items-center justify-between flex-shrink-0">
                <span className="text-xs font-bold">COPILOTO</span><Sparkles size={14} className="text-[#f0a35b]"/>
              </div>
              <div className="flex-1 min-h-0 overflow-hidden"><AiLabCopilotPanel /></div>
            </aside>
          </div>
        </div>
      </div>

      <div className="fixed bottom-0 right-0 w-[400px] max-w-[400px] h-[20vh] z-[1000] border border-[#1e293b] bg-[#0f172a] p-2">
        <textarea aria-label="Borrador para Copiloto IA-LAB"
          value={copilotDraft} onChange={e => setCopilotDraft(e.target.value)}
          placeholder="Describe lo que quieres construir..."
          className="h-full w-full resize-none rounded-md bg-[#111d2e] border border-[#30465d] p-3 pr-10 text-xs text-white placeholder:text-slate-500" />
        <span className="absolute bottom-3 right-4 text-[9px] text-slate-500">Borrador local</span>
      </div>
    </main>
  );
}
