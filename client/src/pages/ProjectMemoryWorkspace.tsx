import React, { useEffect, useMemo, useState } from "react";
import { ApiError, iaLabApi, type ProjectMemorySnapshot, type ProjectMemoryItem } from "../lib/api";
import "./ProjectMemoryWorkspace.css";

const sections = [
  { id:"structure", label:"Estructura del proyecto", description:"Árbol canónico de IA-LAB: módulos, submódulos y tareas. Define el alcance; no marca avances por sí mismo." },
  { id:"roadmap", label:"Hoja de ruta y tareas", description:"Estado operativo de cada tarea, dependencias conceptuales y próximo trabajo. Los estados deben reflejar hechos comprobables." },
  { id:"decisions", label:"Decisiones", description:"Registro de decisiones vigentes, su justificación y las alternativas descartadas." },
  { id:"evidence", label:"Evidencias", description:"Referencias a pruebas, commits, informes y artefactos. Una tarea no se considera verificada sin evidencia." },
  { id:"continuity", label:"Continuidad y siguiente paso", description:"Conserva dónde quedó el trabajo, qué falta y cuál es la siguiente acción autorizada." },
  { id:"integrity", label:"Integridad de memoria", description:"Auditoría de consistencia, historial de cambios y persistencia de la información." },
] as const;

const statuses = [
  ["not_started","No iniciada"],["planned","Planificada"],["in_progress","En curso"],
  ["blocked","Bloqueada"],["implemented","Implementada"],["verified","Verificada"],
  ["accepted","Aceptada"],["discarded","Descartada"],
] as const;

export default function ProjectMemoryWorkspace() {
  const [snapshot,setSnapshot]=useState<ProjectMemorySnapshot|null>(null);
  const [active,setActive]=useState<string>("roadmap");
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
      <div><div className="ail-module-kicker">IA-LAB / PROJECT MEMORY & ROADMAP</div><h1>Memoria persistente del proyecto</h1>
        <p>Fuente de continuidad del laboratorio: estructura, avance real, decisiones, evidencias y siguiente acción.</p></div>
      <button type="button" onClick={()=>void load()} disabled={busy}>Actualizar memoria</button>
    </div>
    <div className="ail-memory-principle"><strong>REGLA DE INTEGRIDAD</strong><span>Planificada no significa implementada. Implementada no significa verificada. Verificada exige evidencia registrada.</span></div>
    <div className="ail-memory-stats">{totals.map(item=><div key={item.key}><strong>{item.count}</strong><span>{item.label}</span></div>)}</div>
    <nav className="ail-memory-tabs" aria-label="Secciones de memoria">
      {sections.map(section=><button type="button" key={section.id} className={active===section.id?"active":""} onClick={()=>setActive(section.id)} title={section.description}>{section.label}</button>)}
    </nav>
    <div className="ail-memory-context"><span>SECCIÓN ACTIVA</span><strong>{sections.find(item=>item.id===active)?.label}</strong><p>{activeDescription}</p></div>
    {error&&<div className="ail-memory-error">{error}</div>}
    {!snapshot&&!error&&<div className="ail-memory-empty">Cargando registro persistente…</div>}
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
    {snapshot&&active==="decisions"&&<div className="ail-memory-records"><h2>Registro de decisiones</h2><p>Las decisiones se conservan en cada tarea mediante el campo «Decisión vigente». El historial de cambios permite recuperar el valor anterior.</p>{items.filter(item=>item.decision).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.decision}</p><small>{item.module_id} / {item.section_id}</small></article>)}</div>}
    {snapshot&&active==="evidence"&&<div className="ail-memory-records"><h2>Índice de evidencias registradas</h2>{items.filter(item=>item.evidence.length).map(item=><article key={item.item_id}><strong>{item.task}</strong><ul>{item.evidence.map(ref=><li key={ref}>{ref}</li>)}</ul><small>{item.status} · {item.updated_at}</small></article>)}</div>}
    {snapshot&&active==="continuity"&&<div className="ail-memory-records"><h2>Siguiente trabajo pendiente</h2>{items.filter(item=>item.next_action&&item.status!=="accepted"&&item.status!=="discarded").sort((a,b)=>a.updated_at.localeCompare(b.updated_at)).map(item=><article key={item.item_id}><strong>{item.task}</strong><p>{item.next_action}</p><small>{item.module_id} / {item.section_id} · {item.status}</small></article>)}</div>}
    {snapshot&&active==="integrity"&&<div className="ail-memory-records"><h2>Persistencia e historial</h2><p>Almacenamiento: SQLite. Ruta configurada por <code>IA_LAB_MEMORY_DB</code>; valor actual informado por la API: <code>{snapshot.database}</code>.</p><p>Registros: {items.length} tareas. Eventos recientes: {snapshot.events.length}.</p><p>La persistencia entre reinicios del servidor depende de que esta ruta esté montada en almacenamiento duradero. En despliegues efímeros, debe configurarse un volumen persistente.</p>{snapshot.events.slice(0,30).map(event=><article key={event.id}><strong>{event.item_id}</strong><small>{event.created_at}</small></article>)}</div>}
    <div className="ail-memory-footnote">La memoria de proyecto es la fuente estructurada del estado. La memoria semántica/RAG puede ayudar a buscar documentos, pero no reemplaza este registro ni determina por sí sola el estado de una tarea.</div>
  </section>;
}
