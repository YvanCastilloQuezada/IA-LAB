import React, { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, iaLabApi, type ProjectMemorySnapshot, type ProjectMemoryItem, type ProjectSchedule, type ProjectScheduleBaseline, type ProjectScheduleVariance, type ReplanProposal } from "../lib/api";
import "./ProjectMemoryWorkspace.css";

const sections = [
  { id:"overview", label:"Centro de dirección", description:"Situación del proyecto, frentes activos, bloqueos y decisiones pendientes. Los indicadores se calculan solo con datos disponibles." },
  { id:"structure", label:"WBS / Estructura", description:"Árbol canónico de módulos, submódulos, actividades, subactividades y entregables." },
  { id:"roadmap", label:"Actividades y avance", description:"Estado de ejecución, progreso registrado, responsable y siguiente acción de cada actividad." },
  { id:"schedule", label:"Cronograma / Gantt", description:"Fechas, duraciones, dependencias, hitos y línea base. La vista Gantt se habilitará cuando esos campos estén persistidos." },
  { id:"activity", label:"Actividad en vivo", description:"Conversaciones instrumentadas, sesiones de agentes, comandos y cambios locales. Las fuentes aún deben conectarse." },
  { id:"resources", label:"Agentes y GPUs", description:"Relación entre actividad, agente, sesión, modelo, proceso y GPU física identificada por UUID." },
  { id:"decisions", label:"Decisiones", description:"Registro de decisiones vigentes, su justificación y las alternativas descartadas." },
  { id:"evidence", label:"Evidencias", description:"Cambios locales, diffs, pruebas, commits, PR, CI e informes. Observar actividad no equivale a verificar un resultado." },
  { id:"continuity", label:"Continuidad e integridad", description:"Punto de reanudación, historial auditable, persistencia y recuperación segura del trabajo." },
] as const;

const statuses = [
  ["not_started","No iniciada"],["planned","Planificada"],["in_progress","En curso"],
  ["blocked","Bloqueada"],["implemented","Implementada"],["verified","Verificada"],
  ["accepted","Aceptada"],["discarded","Descartada"],
] as const;

export default function ProjectMemoryWorkspace() {
  const [snapshot,setSnapshot]=useState<ProjectMemorySnapshot|null>(null);
  const [schedule,setSchedule]=useState<ProjectSchedule|null>(null);
  const [baselines,setBaselines]=useState<ProjectScheduleBaseline[]>([]);
  const [variance,setVariance]=useState<ProjectScheduleVariance|null>(null);
  const [proposal,setProposal]=useState<ReplanProposal|null>(null);
  const [proposalRationale,setProposalRationale]=useState("");
  const [selectedBaseline,setSelectedBaseline]=useState("");
  const [baselineName,setBaselineName]=useState("");
  const [baselineNote,setBaselineNote]=useState("");
  const [baselineNotice,setBaselineNotice]=useState("");
  const [active,setActive]=useState<string>("overview");
  const [selected,setSelected]=useState<string>("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [draft,setDraft]=useState<Partial<ProjectMemoryItem>>({});
  const [filter,setFilter]=useState("all");

  const load=async()=>{
    try { const [result,calculatedSchedule,baselineResult]=await Promise.all([iaLabApi.projectMemory(),iaLabApi.projectSchedule(),iaLabApi.projectScheduleBaselines()]); setSnapshot(result); setSchedule(calculatedSchedule); setBaselines(baselineResult.baselines); setError(""); }
    catch(e){setError(e instanceof ApiError?e.message:"No se pudo cargar la memoria persistente.");}
  };
  useEffect(()=>{void load();const timer=window.setInterval(()=>{void load();},5000);return ()=>window.clearInterval(timer);},[]);
  const lastGpuProcesses=useRef<Record<string,string>>({});
  useEffect(()=>{
    let active=true;
    const observe=async()=>{
      const [gpuResult,runtimeResult]=await Promise.allSettled([iaLabApi.gpus(),iaLabApi.runtimes()]);
      if(!active||gpuResult.status!=="fulfilled"||runtimeResult.status!=="fulfilled"||!gpuResult.value.available)return;
      const runtimes=runtimeResult.value.runtimes;
      for(const device of gpuResult.value.devices){
        if(!device.processes_available)continue;
        const processSignature=device.processes.map(item=>`${item.pid??"?"}:${item.name??"unknown"}`).sort().join("|");
        if(lastGpuProcesses.current[device.uuid]===processSignature)continue;
        lastGpuProcesses.current[device.uuid]=processSignature;
        const correlations=runtimes.filter(runtime=>runtime.gpu_assignment_status==="matched"&&runtime.observed_gpu_uuid===device.uuid);
        const processNames=device.processes.map(item=>`${item.name??"proceso"} (PID ${item.pid??"N/D"})`);
        const summary=processNames.length?processNames.join(", "):"Sin procesos compute observados";
        try{
          await iaLabApi.appendProjectActivityEvent({
            event_type:"gpu_process_snapshot",source:"nvidia_smi",summary:`${device.name}: ${summary}`,
            work_item_id:null,actor_type:"observer",actor_id:"gpu-process-monitor",
            session_id:null,runtime_id:correlations.length===1?correlations[0].id:null,
            model_id:null,process_pid:device.processes.length===1?device.processes[0].pid:null,
            gpu_uuid:device.uuid,confidence:1,
            payload:{captured_at:gpuResult.value.captured_at,gpu_name:device.name,
              processes:device.processes,runtime_correlations:correlations.map(runtime=>({
                runtime_id:runtime.id,listener_pid:runtime.listener_pid,gpu_process_pid:runtime.gpu_process_pid,
                status:runtime.gpu_assignment_status,model_ids:runtime.models,
              }))},
          });
        }catch{/* Telemetry persistence must not interrupt the workspace. */}
      }
    };
    void observe();
    const timer=window.setInterval(()=>{void observe();},15000);
    return ()=>{active=false;window.clearInterval(timer);};
  },[]);
  const items=snapshot?.items??[];
  const selectedItem=items.find(item=>item.item_id===selected)??null;
  useEffect(()=>{if(selectedItem)setDraft({
    status:selectedItem.status,notes:selectedItem.notes,next_action:selectedItem.next_action,
    evidence:selectedItem.evidence,decision:selectedItem.decision,objective:selectedItem.objective,
    work_description:selectedItem.work_description,expected_outcome:selectedItem.expected_outcome,
    acceptance_criteria:selectedItem.acceptance_criteria,maturity:selectedItem.maturity,
    owner_type:selectedItem.owner_type,owner_id:selectedItem.owner_id,priority:selectedItem.priority,
    planned_start:selectedItem.planned_start,planned_finish:selectedItem.planned_finish,
    duration_days:selectedItem.duration_days,dependencies:selectedItem.dependencies,milestone:selectedItem.milestone,
  });},[selected]);
  const grouped=useMemo(()=>snapshot?.modules.map(module=>({...module,sections:module.sections.map(section=>({...section,items:items.filter(item=>item.module_id===module.id&&item.section_id===section.id)}))}))??[],[snapshot,items]);
  const totals=useMemo(()=>statuses.map(([key,label])=>({key,label,count:items.filter(item=>item.status===key).length})),[items]);
  const save=async()=>{
    if(!selectedItem)return;
    setBusy(true);
    try {await iaLabApi.updateProjectMemoryItem(selectedItem.item_id,draft);await load();}
    catch(e){setError(e instanceof Error?e.message:"No se pudo guardar la tarea.");}
    finally{setBusy(false);}
  };
  const createBaseline=async()=>{ if(!baselineName.trim())return; setBusy(true); try{ const created=await iaLabApi.createProjectScheduleBaseline({name:baselineName.trim(),note:baselineNote.trim()}); setBaselineName("");setBaselineNote("");setSelectedBaseline(created.baseline_id); setBaselineNotice("Línea base congelada: "+created.item_count+" actividades incluidas y "+created.excluded_item_count+" fuera de alcance."); await load(); setVariance(await iaLabApi.projectScheduleVariance(created.baseline_id)); }catch(e){setError(e instanceof ApiError?e.message:"No se pudo congelar la línea base.");} finally{setBusy(false);} };
  const loadVariance=async(baselineId:string)=>{ setSelectedBaseline(baselineId);setVariance(null);if(!baselineId)return;try{setVariance(await iaLabApi.projectScheduleVariance(baselineId));}catch(e){setError(e instanceof ApiError?e.message:"No se pudo comparar la línea base.");} };
  const createProposal=async()=>{if(!selectedBaseline)return;setBusy(true);try{const created=await iaLabApi.createReplanProposal(selectedBaseline);setProposal(created);setProposalRationale("");}catch(e){setError(e instanceof ApiError?e.message:"No se pudo generar el análisis de dirección.");}finally{setBusy(false);}};
  const decideProposal=async(decision:"approved"|"rejected")=>{if(!proposal)return;setBusy(true);try{await iaLabApi.decideReplanProposal(proposal.proposal_id,decision,proposalRationale);setProposal(await iaLabApi.getReplanProposal(proposal.proposal_id));}catch(e){setError(e instanceof ApiError?e.message:"No se pudo registrar la decisión.");}finally{setBusy(false);}};
  const activeDescription=sections.find(item=>item.id===active)?.description??"";
  const visibleItems=items.filter(item=>filter==="all"||item.status===filter);
  const activityEvents=snapshot?.activity_events??[];
  const plannedItems=items.filter(item=>item.planned_start&&item.planned_finish&&new Date(item.planned_finish).getTime()>=new Date(item.planned_start).getTime());
  const timelineStart=plannedItems.length?Math.min(...plannedItems.map(item=>new Date(item.planned_start).getTime())):0;
  const timelineEnd=plannedItems.length?Math.max(...plannedItems.map(item=>new Date(item.planned_finish).getTime())):0;
  const timelineSpan=Math.max(1,timelineEnd-timelineStart);
  return <section className="ail-module-view ail-project-memory">
    <div className="ail-memory-heading">
      <div><div className="ail-module-kicker">IA-LAB / PROJECT DIRECTOR</div><h1>Dirección y control del proyecto</h1>
        <p>WBS, cronograma, avance, agentes, GPUs, actividad técnica, decisiones y evidencias en una fuente persistente.</p></div>
      <button type="button" onClick={()=>void load()} disabled={busy}>Actualizar memoria</button>
    </div>
    <div className="ail-memory-principle"><strong>REGLA DE DIRECCIÓN</strong><span>La actividad observada actualiza el seguimiento; la evidencia valida resultados. Un commit no equivale a completar una actividad y una GPU no equivale a un agente.</span></div>
    <div className="ail-memory-stats">{totals.map(item=><div key={item.key}><strong>{item.count}</strong><span>{item.label}</span></div>)}</div>
    <nav className="ail-memory-tabs" aria-label="Secciones de dirección del proyecto">
      {sections.map(section=><button type="button" key={section.id} className={active===section.id?"active":""} onClick={()=>setActive(section.id)} title={section.description}>{section.label}</button>)}
    </nav>
    <div className="ail-memory-context"><span>SECCIÓN ACTIVA</span><strong>{sections.find(item=>item.id===active)?.label}</strong><p>{activeDescription}</p></div>
    {error&&<div className="ail-memory-error">{error}</div>}
    {!snapshot&&!error&&<div className="ail-memory-empty">Cargando registro persistente…</div>}
    {snapshot&&active==="overview"&&<div className="ail-memory-records"><h2>Situación del proyecto</h2><p>Registro WBS, planificación básica y libro de eventos persistentes. La captura automática de conversaciones y procesos aún requiere conectar agentes y fuentes instrumentadas.</p><article><strong>Base disponible</strong><p>{items.length} actividades · {snapshot.events.length} cambios de estado · {activityEvents.length} eventos operativos registrados.</p></article><article><strong>Planificación</strong><p>{plannedItems.length} actividades con fechas planificadas · {items.filter(item=>item.owner_type!=="unassigned").length} con responsable asignado · {items.filter(item=>item.milestone).length} hitos.</p></article><article><strong>Regla de avance</strong><p>El Director puede registrar hechos observados y proponer cambios. Verificación, aceptación, replanificación y acciones destructivas requieren criterios y autorización.</p></article></div>}
    {snapshot&&active==="structure"&&<div className="ail-memory-tree">
      {grouped.map(module=><details key={module.id} open><summary><strong>{module.title}</strong><small>{module.description}</small></summary>
        {module.sections.map(section=><details key={section.id}><summary><strong>{section.title}</strong><small>{section.description}</small></summary>
          <ul>{section.items.map(item=><li key={item.item_id}><button type="button" onClick={()=>{setSelected(item.item_id);setActive("roadmap");}}>{item.task}</button><span>{statuses.find(s=>s[0]===item.status)?.[1]??item.status}</span></li>)}</ul>
        </details>)}
      </details>)}
    </div>}
    {snapshot&&active==="roadmap"&&<div className="ail-memory-work">
      <div className="ail-memory-list"><div className="ail-memory-filter"><strong>TAREAS DEL PROYECTO</strong><select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">Todos los estados</option>{statuses.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></div>
        {visibleItems.map(item=><button type="button" key={item.item_id} className={selected===item.item_id?"selected":""} onClick={()=>setSelected(item.item_id)}>
          <strong>{item.task}</strong><small>{item.module_id} / {item.section_id}</small><span>{statuses.find(s=>s[0]===item.status)?.[1]??item.status}</span>
        </button>)}
      </div>
      <div className="ail-memory-editor">{selectedItem?<><div className="ail-memory-editor-head"><span>REGISTRO DE TAREA</span><h2>{selectedItem.task}</h2><small>Actualizado: {new Date(selectedItem.updated_at).toLocaleString()}</small></div>
        <label>Objetivo<textarea rows={2} value={draft.objective??""} onChange={e=>setDraft(v=>({...v,objective:e.target.value}))} placeholder="Qué debe lograr esta actividad."/></label>
        <label>Trabajo previsto<textarea rows={3} value={draft.work_description??""} onChange={e=>setDraft(v=>({...v,work_description:e.target.value}))} placeholder="Alcance y trabajo que debe realizarse."/></label>
        <label>Resultado esperado<textarea rows={2} value={draft.expected_outcome??""} onChange={e=>setDraft(v=>({...v,expected_outcome:e.target.value}))} placeholder="Entregable o resultado observable."/></label>
        <label>Criterios de aceptación (uno por línea)<textarea rows={3} value={(draft.acceptance_criteria??[]).join("\n")} onChange={e=>setDraft(v=>({...v,acceptance_criteria:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean)}))} placeholder="Condiciones verificables para aceptar."/></label>
        <label>Madurez<select value={draft.maturity??"initial"} onChange={e=>setDraft(v=>({...v,maturity:e.target.value as ProjectMemoryItem["maturity"]}))}>{[["initial","Inicial"],["basic","Básica"],["intermediate","Intermedia"],["advanced","Avanzada"],["strengthened","Fortalecida"],["integrated","Integrada"],["consolidated","Consolidada"]].map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
        <div className="ail-memory-form-grid">
          <label>Responsable<select value={draft.owner_type??"unassigned"} onChange={e=>setDraft(v=>({...v,owner_type:e.target.value as ProjectMemoryItem["owner_type"]}))}>{[["unassigned","Sin asignar"],["human","Persona"],["agent","Agente"],["team","Equipo"]].map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
          <label>Identificador del responsable<input value={draft.owner_id??""} onChange={e=>setDraft(v=>({...v,owner_id:e.target.value}))} placeholder="agent-id / nombre / equipo"/></label>
          <label>Prioridad (1–5)<input type="number" min="1" max="5" value={draft.priority??3} onChange={e=>setDraft(v=>({...v,priority:Number(e.target.value)}))}/></label>
          <label>Duración (días)<input type="number" min="0" value={draft.duration_days??""} onChange={e=>setDraft(v=>({...v,duration_days:e.target.value===""?null:Number(e.target.value)}))}/></label>
          <label>Inicio planificado<input type="date" value={draft.planned_start??""} onChange={e=>setDraft(v=>({...v,planned_start:e.target.value}))}/></label>
          <label>Fin planificado<input type="date" value={draft.planned_finish??""} onChange={e=>setDraft(v=>({...v,planned_finish:e.target.value}))}/></label>
          <label>Inicio real<input type="date" value={draft.actual_start??""} onChange={e=>setDraft(v=>({...v,actual_start:e.target.value}))}/></label>
          <label>Fin real<input type="date" value={draft.actual_finish??""} onChange={e=>setDraft(v=>({...v,actual_finish:e.target.value}))}/></label>
        </div>
        <label>Dependencias (un ID de actividad por línea)<textarea rows={2} value={(draft.dependencies??[]).join("\n")} onChange={e=>setDraft(v=>({...v,dependencies:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean)}))} placeholder="module/section/task-index"/></label>
        <label className="ail-memory-check"><input type="checkbox" checked={Boolean(draft.milestone)} onChange={e=>setDraft(v=>({...v,milestone:e.target.checked}))}/> Hito del proyecto</label>
        <label>Estado<select value={draft.status??selectedItem.status} onChange={e=>setDraft(v=>({...v,status:e.target.value}))}>{statuses.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
        <label>Notas y progreso<textarea rows={5} value={draft.notes??""} onChange={e=>setDraft(v=>({...v,notes:e.target.value}))} placeholder="Qué se hizo, qué se comprobó y qué falta."/></label>
        <label>Siguiente acción<textarea rows={3} value={draft.next_action??""} onChange={e=>setDraft(v=>({...v,next_action:e.target.value}))} placeholder="Acción concreta para continuar."/></label>
        <label>Evidencias (una referencia por línea)<textarea rows={3} value={(draft.evidence??[]).join("\n")} onChange={e=>setDraft(v=>({...v,evidence:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean)}))} placeholder="Commit SHA, URL de PR, ruta de informe, prueba…"/></label>
        <label>Decisión vigente<textarea rows={2} value={draft.decision??""} onChange={e=>setDraft(v=>({...v,decision:e.target.value}))} placeholder="Decisión tomada y criterio."/></label>
        {draft.status==="verified"&&!(draft.evidence??[]).length&&<p className="ail-memory-warning">No se recomienda marcar como verificada sin al menos una referencia de evidencia.</p>}
        <button type="button" onClick={()=>void save()} disabled={busy||((draft.status==="verified"||draft.status==="accepted")&&!(draft.evidence??[]).length)||(draft.status==="accepted"&&selectedItem.status!=="verified"&&selectedItem.status!=="accepted")}>{busy?"Guardando…":"Guardar estado y registrar historial"}</button>
      </>:<div className="ail-memory-empty">Selecciona una tarea para registrar su avance, evidencia y siguiente acción.</div>}</div>
    </div>}
    {snapshot&&active==="schedule"&&<div className="ail-memory-records"><h2>Cronograma planificado</h2><p>La ruta crítica se calcula con CPM sobre dependencias y duraciones en días calendario inclusivos. Si falta una duración, el sistema bloquea el cálculo global: no inventa estimaciones.</p><article><strong>{schedule?.complete?"Ruta crítica calculada":"Cálculo incompleto"}</strong><p>{schedule?.message??"Calculando cronograma…"}</p>{schedule?.complete?<p>Duración total: {schedule.project_duration_days} días calendario · Actividades críticas: {schedule.critical_items.length}.<br/>Ruta crítica representativa: {schedule.critical_path.map(id=>items.find(item=>item.item_id===id)?.task??id).join(" → ")}.</p>:<p>Actividades activas sin duración: {schedule?.missing_duration_items.length??"—"} · Dependencias inválidas: {schedule?.invalid_dependencies.length??"—"}.</p>}</article><article><strong>Línea base aprobada</strong><p>La línea base conserva una instantánea inmutable de fechas, duraciones, dependencias, hitos y responsables. La línea base cubre las actividades activas que ya tienen ambas fechas planificadas; las demás quedan explícitamente fuera de esa versión.</p><div className="ail-memory-editor"><label>Nombre de la línea base<input value={baselineName} onChange={event=>setBaselineName(event.target.value)} placeholder="Ej. Plan aprobado v1" maxLength={120}/></label><label>Nota de aprobación<input value={baselineNote} onChange={event=>setBaselineNote(event.target.value)} placeholder="Acta, versión o referencia de aprobación" maxLength={1000}/></label><button type="button" onClick={()=>void createBaseline()} disabled={busy||!baselineName.trim()||!items.some(item=>item.status!=="discarded"&&item.planned_start&&item.planned_finish)}>Congelar línea base</button></div><small>El registro no cambia el cronograma operativo. No hay edición ni eliminación de líneas base desde esta interfaz.</small>{baselineNotice&&<p role="status">{baselineNotice}</p>}</article><article><strong>Comparar contra línea base</strong><select value={selectedBaseline} onChange={event=>void loadVariance(event.target.value)}><option value="">Selecciona una línea base</option>{baselines.map(base=><option key={base.baseline_id} value={base.baseline_id}>{base.name} · {new Date(base.created_at).toLocaleString()} · SHA-256 {base.snapshot_sha256.slice(0,12)}</option>)}</select>{variance&&<><p>Comparación: {variance.baseline_name} · Corte: {variance.as_of}</p><div className="ail-memory-stats">{Object.entries(variance.counts).map(([key,value])=><div key={key}><strong>{value}</strong><span>{key.replaceAll("_"," ")}</span></div>)}</div><p>{variance.message}</p>{variance.items.map(row=><article key={row.item_id}><strong>{row.task}{row.milestone?" · HITO":""}</strong><small>Estado: {row.state} · Base: {row.baseline_start??"—"} → {row.baseline_finish??"—"} · Real: {row.actual_start??"—"} → {row.actual_finish??"—"}</small><small>Desviación inicio: {row.start_variance_days===null?"Sin dato":row.start_variance_days+" días"} · Desviación fin: {row.finish_variance_days===null?"Sin dato":row.finish_variance_days+" días"}</small></article>)}</>}</article><article><strong>Dirección inteligente y reprogramación controlada</strong><p>Genera un análisis desde la línea base seleccionada. Detecta retrasos observables y actividades sucesoras; no modifica fechas.</p><button type="button" onClick={()=>void createProposal()} disabled={busy||!selectedBaseline}>{busy?"Analizando…":"Analizar desviaciones y generar propuesta"}</button>{proposal&&<div className="ail-memory-editor"><p><strong>Propuesta {proposal.proposal_id.slice(0,8)}</strong> · Corte {proposal.as_of} · SHA-256 {proposal.snapshot_sha256.slice(0,12)}</p><p>{proposal.analysis.delayed_trigger_count} retrasos directos · {proposal.analysis.impacted_item_count} actividades afectadas · Ruta crítica afectada: {proposal.analysis.critical_path_affected?"Sí":"No"}</p><p>{proposal.decision_boundary}</p>{proposal.impacted_items.map(item=><article key={item.item_id}><strong>{item.task}{item.critical_at_baseline?" · CRÍTICA EN LÍNEA BASE":""}</strong><small>{item.state} · {item.trigger?"Desviación directa":"Impacto por dependencia"} · {item.baseline_start} → {item.baseline_finish}</small>{item.observable_facts.map(fact=><p key={fact}>{fact}</p>)}{item.unknowns.map(unknown=><small key={unknown}>Dato pendiente: {unknown}</small>)}</article>)}<strong>Recomendaciones</strong><ul>{proposal.recommendations.map(item=><li key={item}>{item}</li>)}</ul><strong>Escenario de reprogramación</strong><p>Fechas candidatas: no calculables con la información disponible.</p><ul>{proposal.rescheduling_scenarios[0]?.missing_inputs.map(item=><li key={item}>{item}</li>)}</ul><label>Justificación de decisión<textarea rows={2} value={proposalRationale} onChange={event=>setProposalRationale(event.target.value)} placeholder="Criterio de aprobación o rechazo."/></label><p>Decisión: {typeof proposal.decision==="string"?proposal.decision:proposal.decision.decision}</p>{(typeof proposal.decision==="string"?proposal.decision:proposal.decision.decision)==="pending"&&<div className="ail-memory-form-grid"><button type="button" onClick={()=>void decideProposal("approved")} disabled={busy||proposalRationale.trim().length<3}>Aprobar análisis (no aplica fechas)</button><button type="button" onClick={()=>void decideProposal("rejected")} disabled={busy||proposalRationale.trim().length<3}>Rechazar análisis</button></div>}</div>}</article>{schedule&&!schedule.complete&&schedule.missing_duration_items.length>0&&<article><strong>Duraciones pendientes</strong><ul>{schedule.missing_duration_items.slice(0,30).map(id=><li key={id}>{items.find(item=>item.item_id===id)?.task??id}</li>)}</ul>{schedule.missing_duration_items.length>30&&<small>Se muestran 30 de {schedule.missing_duration_items.length} actividades.</small>}</article>}{schedule?.invalid_dependencies.map(item=><article key={item.item_id}><strong>{items.find(entry=>entry.item_id===item.item_id)?.task??item.item_id}</strong><p>{item.detail}</p></article>)}{schedule?.complete&&schedule.items.map(metric=>{const item=items.find(entry=>entry.item_id===metric.item_id);return <article key={metric.item_id}><strong>{item?.task??metric.item_id}{metric.critical?" · RUTA CRÍTICA":""}</strong><small>{metric.duration_days} días · Inicio temprano {metric.early_start_day} · Fin temprano {metric.early_finish_day} · Holgura {metric.total_float_days} días</small></article>;})}{plannedItems.length>0&&<article><strong>Fechas planificadas registradas</strong><p>{plannedItems.length} actividades tienen inicio y fin. La visualización temporal conserva las fechas capturadas, mientras CPM utiliza duraciones y dependencias.</p></article>}<article><strong>Actividades sin fechas</strong><p>{items.filter(item=>!item.planned_start||!item.planned_finish).length} actividades todavía no tienen ambas fechas planificadas.</p></article></div>}
    {snapshot&&active==="activity"&&<div className="ail-memory-records"><h2>Libro de actividad</h2><p>Eventos instrumentados pueden registrarse antes del commit. La API ofrece el contrato de ingestión; las interfaces de chat, agentes y observadores de procesos aún deben enviar estos eventos automáticamente.</p><article><strong>Eventos recibidos: {activityEvents.length}</strong><p>El registro es append-only. Cada evento conserva fuente, actor, sesión, runtime, modelo, PID, GPU UUID, confianza y payload de origen.</p></article>{activityEvents.map(event=><article key={event.id}><strong>{event.event_type} — {event.summary}</strong><small>{event.created_at} · {event.source} · {event.actor_type}:{event.actor_id||"sin ID"}</small><p>Actividad: {event.work_item_id||"Sin vincular"} · Sesión: {event.session_id||"—"} · Runtime: {event.runtime_id||"—"} · Modelo: {event.model_id||"—"} · PID: {event.process_pid??"—"} · GPU: {event.gpu_uuid||"—"}</p><small>Confianza declarada: {event.confidence}</small></article>)}</div>}
    {snapshot&&active==="resources"&&<div className="ail-memory-records"><h2>Agentes y GPUs</h2><p>El libro de actividad ya puede persistir atribución declarada de agente, sesión, runtime, modelo, PID y GPU UUID. La captura automática y correlación contra telemetría del host todavía requieren un adaptador instrumentado.</p><article><strong>Eventos con identidad de GPU: {activityEvents.filter(event=>event.gpu_uuid).length}</strong><p>Los UUID provienen de eventos registrados; no se sustituyen por índices CUDA ni se infiere que una GPU sea un agente.</p></article><article><strong>Modelo de atribución</strong><p>Proyecto → actividad → agente → sesión → modelo/runtime → proceso → GPU física por UUID.</p></article><article><strong>Regla de integridad</strong><p>Una GPU puede ejecutar varios procesos y un agente puede cambiar de recurso. No se asumirá una relación uno a uno.</p></article></div>}
    {snapshot&&active==="decisions"&&<div className="ail-memory-records"><h2>Registro de decisiones</h2><p>Las decisiones se conservan en cada tarea mediante el campo «Decisión vigente». El historial de cambios permite recuperar el valor anterior.</p>{items.filter(item=>item.decision).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.decision}</p><small>{item.module_id} / {item.section_id}</small></article>)}</div>}
    {snapshot&&active==="evidence"&&<div className="ail-memory-records"><h2>Índice de evidencias registradas</h2>{items.filter(item=>item.evidence.length).map(item=><article key={item.item_id}><strong>{item.task}</strong><ul>{item.evidence.map(ref=><li key={ref}>{ref}</li>)}</ul><small>{item.status} · {item.updated_at}</small></article>)}</div>}
    {snapshot&&active==="continuity"&&<div className="ail-memory-records"><h2>Siguiente trabajo pendiente</h2>{items.filter(item=>item.next_action&&item.status!=="accepted"&&item.status!=="discarded").sort((a,b)=>a.updated_at.localeCompare(b.updated_at)).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.next_action}</p><small>{item.module_id} / {item.section_id} · {item.status}</small></article>)}</div>}
    {snapshot&&active==="continuity"&&<div className="ail-memory-records"><h2>Persistencia e historial</h2><p>Almacenamiento: SQLite. Ruta configurada por <code>IA_LAB_MEMORY_DB</code>; valor actual informado por la API: <code>{snapshot.database}</code>.</p><p>Registros: {items.length} tareas. Eventos recientes: {snapshot.events.length}.</p><p>La persistencia entre reinicios del servidor depende de que esta ruta esté montada en almacenamiento duradero. En despliegues efímeros, debe configurarse un volumen persistente.</p>{snapshot.events.slice(0,30).map(event=><article key={event.id}><strong>{event.item_id}</strong><small>{event.created_at}</small></article>)}</div>}
    <div className="ail-memory-footnote">Project Director es la fuente estructurada del estado. La memoria semántica/RAG puede ayudar a recuperar contexto, pero no reemplaza el WBS, el cronograma, el libro de actividad ni la evidencia verificable.</div>
  </section>;
}
