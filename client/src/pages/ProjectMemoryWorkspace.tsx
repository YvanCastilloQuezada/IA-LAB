import React, { useEffect, useMemo, useState } from "react";
import { ApiError, iaLabApi, type ProjectMemorySnapshot, type ProjectMemoryItem } from "../lib/api";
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
  const [active,setActive]=useState<string>("overview");
  const [selected,setSelected]=useState<string>("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [draft,setDraft]=useState<Partial<ProjectMemoryItem>>({});
  const [filter,setFilter]=useState("all");

  const load=async()=>{
    try { const result=await iaLabApi.projectMemory(); setSnapshot(result); setError(""); }
    catch(e){setError(e instanceof ApiError?e.message:"No se pudo cargar la memoria persistente.");}
  };
  useEffect(()=>{void load();},[]);
  const items=snapshot?.items??[];
  const selectedItem=items.find(item=>item.item_id===selected)??null;
  useEffect(()=>{if(selectedItem)setDraft({status:selectedItem.status,notes:selectedItem.notes,next_action:selectedItem.next_action,evidence:selectedItem.evidence,decision:selectedItem.decision});},[selected]);
  const grouped=useMemo(()=>snapshot?.modules.map(module=>({...module,sections:module.sections.map(section=>({...section,items:items.filter(item=>item.module_id===module.id&&item.section_id===section.id)}))}))??[],[snapshot,items]);
  const totals=useMemo(()=>statuses.map(([key,label])=>({key,label,count:items.filter(item=>item.status===key).length})),[items]);
  const save=async()=>{
    if(!selectedItem)return;
    setBusy(true);
    try {await iaLabApi.updateProjectMemoryItem(selectedItem.item_id,draft);await load();}
    catch(e){setError(e instanceof Error?e.message:"No se pudo guardar la tarea.");}
    finally{setBusy(false);}
  };
  const activeDescription=sections.find(item=>item.id===active)?.description??"";
  const visibleItems=items.filter(item=>filter==="all"||item.status===filter);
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
    {snapshot&&active==="overview"&&<div className="ail-memory-records"><h2>Situación del proyecto</h2><p>La persistencia de tareas y eventos está operativa. La captura continua de conversaciones, sesiones y cambios locales todavía no está conectada; por tanto, esta vista no inventa actividad en vivo.</p><article><strong>Base disponible</strong><p>{items.length} actividades registradas · {snapshot.events.length} eventos de historial · almacenamiento SQLite informado por la API.</p></article><article><strong>Próximo frente de implementación</strong><p>Ampliar el registro WBS con responsables, planificación, madurez, dependencias y criterios de aceptación; después instrumentar las fuentes de actividad.</p></article><article><strong>Regla de avance</strong><p>El Director puede registrar hechos observados y proponer cambios. Verificación, aceptación, replanificación y acciones destructivas requieren criterios y autorización.</p></article></div>}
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
        <label>Estado<select value={draft.status??selectedItem.status} onChange={e=>setDraft(v=>({...v,status:e.target.value}))}>{statuses.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
        <label>Notas y progreso<textarea rows={5} value={draft.notes??""} onChange={e=>setDraft(v=>({...v,notes:e.target.value}))} placeholder="Qué se hizo, qué se comprobó y qué falta."/></label>
        <label>Siguiente acción<textarea rows={3} value={draft.next_action??""} onChange={e=>setDraft(v=>({...v,next_action:e.target.value}))} placeholder="Acción concreta para continuar."/></label>
        <label>Evidencias (una referencia por línea)<textarea rows={3} value={(draft.evidence??[]).join("\n")} onChange={e=>setDraft(v=>({...v,evidence:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean)}))} placeholder="Commit SHA, URL de PR, ruta de informe, prueba…"/></label>
        <label>Decisión vigente<textarea rows={2} value={draft.decision??""} onChange={e=>setDraft(v=>({...v,decision:e.target.value}))} placeholder="Decisión tomada y criterio."/></label>
        {draft.status==="verified"&&!(draft.evidence??[]).length&&<p className="ail-memory-warning">No se recomienda marcar como verificada sin al menos una referencia de evidencia.</p>}
        <button type="button" onClick={()=>void save()} disabled={busy||((draft.status==="verified"||draft.status==="accepted")&&!(draft.evidence??[]).length)||(draft.status==="accepted"&&selectedItem.status!=="verified"&&selectedItem.status!=="accepted")}>{busy?"Guardando…":"Guardar estado y registrar historial"}</button>
      </>:<div className="ail-memory-empty">Selecciona una tarea para registrar su avance, evidencia y siguiente acción.</div>}</div>
    </div>}
    {snapshot&&active==="schedule"&&<div className="ail-memory-records"><h2>Cronograma / Gantt</h2><p>La vista de planificación queda definida, pero el modelo actual todavía no almacena fechas, duraciones, dependencias, hitos ni línea base. No se mostrarán barras o porcentajes ficticios.</p><article><strong>Campos que incorporará el MVP</strong><p>Inicio y fin planificados, duración, inicio y fin reales, predecesoras, hito, prioridad y responsable.</p></article><article><strong>Regla de planificación</strong><p>La ruta crítica se calculará únicamente cuando existan dependencias y duraciones válidas.</p></article></div>}
    {snapshot&&active==="activity"&&<div className="ail-memory-records"><h2>Actividad en vivo</h2><p>La captura en tiempo real requiere instrumentación de las interfaces de chat, herramientas de agentes y procesos de trabajo. La API actual no recibe todavía esos eventos.</p><article><strong>Fuentes previstas</strong><p>Mensajes y decisiones de sesiones instrumentadas, llamadas a herramientas, comandos permitidos, cambios de archivos y diffs locales antes del commit.</p></article><article><strong>Estado actual</strong><p>Sin fuente de eventos conectada. No se atribuye actividad a agentes ni a GPUs por inferencia indirecta.</p></article></div>}
    {snapshot&&active==="resources"&&<div className="ail-memory-records"><h2>Agentes y GPUs</h2><p>El inventario de GPU/runtime existente es una fuente técnica independiente. La relación agente–sesión–modelo–proceso–GPU todavía no se persiste en Project Director.</p><article><strong>Modelo de atribución</strong><p>Proyecto → actividad → agente → sesión → modelo/runtime → proceso → GPU física por UUID.</p></article><article><strong>Regla de integridad</strong><p>Una GPU puede ejecutar varios procesos y un agente puede cambiar de recurso. No se asumirá una relación uno a uno.</p></article></div>}
    {snapshot&&active==="decisions"&&<div className="ail-memory-records"><h2>Registro de decisiones</h2><p>Las decisiones se conservan en cada tarea mediante el campo «Decisión vigente». El historial de cambios permite recuperar el valor anterior.</p>{items.filter(item=>item.decision).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.decision}</p><small>{item.module_id} / {item.section_id}</small></article>)}</div>}
    {snapshot&&active==="evidence"&&<div className="ail-memory-records"><h2>Índice de evidencias registradas</h2>{items.filter(item=>item.evidence.length).map(item=><article key={item.item_id}><strong>{item.task}</strong><ul>{item.evidence.map(ref=><li key={ref}>{ref}</li>)}</ul><small>{item.status} · {item.updated_at}</small></article>)}</div>}
    {snapshot&&active==="continuity"&&<div className="ail-memory-records"><h2>Siguiente trabajo pendiente</h2>{items.filter(item=>item.next_action&&item.status!=="accepted"&&item.status!=="discarded").sort((a,b)=>a.updated_at.localeCompare(b.updated_at)).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.next_action}</p><small>{item.module_id} / {item.section_id} · {item.status}</small></article>)}</div>}
    {snapshot&&active==="continuity"&&<div className="ail-memory-records"><h2>Persistencia e historial</h2><p>Almacenamiento: SQLite. Ruta configurada por <code>IA_LAB_MEMORY_DB</code>; valor actual informado por la API: <code>{snapshot.database}</code>.</p><p>Registros: {items.length} tareas. Eventos recientes: {snapshot.events.length}.</p><p>La persistencia entre reinicios del servidor depende de que esta ruta esté montada en almacenamiento duradero. En despliegues efímeros, debe configurarse un volumen persistente.</p>{snapshot.events.slice(0,30).map(event=><article key={event.id}><strong>{event.item_id}</strong><small>{event.created_at}</small></article>)}</div>}
    <div className="ail-memory-footnote">La memoria de proyecto es la fuente estructurada del estado. La memoria semántica/RAG puede ayudar a buscar documentos, pero no reemplaza este registro ni determina por sí sola el estado de una tarea.</div>
  </section>;
}
