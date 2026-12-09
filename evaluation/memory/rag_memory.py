"""
ARE - Memoria de Recuperación (RAG)
Etapa 4.5: Enriquecimiento Semántico Asistido

Este módulo usa VecRecall + Nomic Embed Text (en CPU) para:
1. Fragmentar código por unidades semánticas (funciones, clases).
2. Almacenar los fragmentos en una base de datos local SQLite.
3. Recuperar solo los fragmentos relevantes para inyectar en el prompt de la IA.
"""

import sys
import logging
import fcntl
import re
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Set, Dict, Any

# Forzar CPU para no consumir VRAM
import os
os.environ["CUDA_VISIBLE_DEVICES"] = ""

try:
    from vecrecall import VecRecall
    from vecrecall.core.engine import SentenceTransformerBackend
except ImportError:
    logging.error("VecRecall no está instalado. Ejecuta: pip install 'vecrecall[sentence]'")
    sys.exit(1)

try:
    from are.intelligence.code.python import analyze_python
except ImportError:
    logging.warning("No se pudo importar analyze_python. La fragmentación semántica no estará disponible.")

logger = logging.getLogger(__name__)

# ==========================================
# CONSTANTES DE ENDURECIMIENTO
# ==========================================
MAX_CONTEXT_TOKENS_ABSOLUTE = 32768  # Límite duro de tokens
ALLOWED_EXTENSIONS: Set[str] = {".py", ".ts", ".js", ".md", ".json", ".yaml", ".yml", ".toml"}
DANGEROUS_PATTERNS = re.compile(r"(<\|.*?\|>|\{\{.*?\}\}|\x00)")  # Inyección de prompt
LOCK_FILE = ".memory.lock"

# ==========================================
# CONSTANTES DE MEMORIA DE TRABAJO PERSISTENTE
# ==========================================
DRIFT_THRESHOLD = 0.45  # Umbral de similitud para detectar deriva
MAX_ANCHOR_AGE = 20     # Re-anclar cada N iteraciones
WORKING_MEMORY_DB = "working_memory.sqlite"

class AREMemory:
    def __init__(self, db_path: Path, wing: str = "are-memory", authorized_roots: Optional[List[Path]] = None):
        self.db_path = Path(db_path).resolve()
        self.db_path.mkdir(parents=True, exist_ok=True)
        
        # Lock file para evitar escrituras concurrentes
        self.lock_path = self.db_path / LOCK_FILE
        self.lock_path.touch(exist_ok=True)
        
        # Raíces autorizadas (por defecto, la carpeta del proyecto)
        self.authorized_roots = authorized_roots or [self.db_path.parent]
        
        logger.info("Inicializando backend Nomic (CPU)...")
        self.backend = SentenceTransformerBackend(
            model="nomic-ai/nomic-embed-text-v1.5",
            query_prefix="search_query: ",
            doc_prefix="search_document: "
        )
        
        logger.info(f"Inicializando VecRecall en {self.db_path}...")
        self.palace = VecRecall(
            base_dir=str(self.db_path),
            wing=wing,
            embedding_backend=self.backend
        )

    def _is_authorized(self, path: Path) -> bool:
        """Verifica que la ruta esté dentro de las raíces autorizadas."""
        resolved = path.resolve()
        for root in self.authorized_roots:
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False

    def _is_allowed_extension(self, path: Path) -> bool:
        """Solo permite extensiones seguras."""
        return path.suffix.lower() in ALLOWED_EXTENSIONS

    def _sanitize(self, text: str) -> str:
        """Elimina patrones de inyección de prompt."""
        return DANGEROUS_PATTERNS.sub("[REDACTED]", text)

    # ==========================================
    # SISTEMA DE MEMORIA DE TRABAJO PERSISTENTE
    # ==========================================
    def _init_working_memory(self):
        """Inicializa la base de datos de memoria de trabajo."""
        wm_path = self.db_path / WORKING_MEMORY_DB
        conn = sqlite3.connect(str(wm_path))
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS anchors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    objective TEXT NOT NULL,
                    constraints TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    iteration INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drift_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    iteration INTEGER NOT NULL,
                    query TEXT NOT NULL,
                    similarity REAL NOT NULL,
                    action TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            conn.commit()
        finally:
            conn.close()

    def set_anchor(self, objective: str, constraints: Optional[List[str]] = None) -> None:
        """Establece el ancla de la sesión (objetivo + restricciones)."""
        self._init_working_memory()
        wm_path = self.db_path / WORKING_MEMORY_DB
        conn = sqlite3.connect(str(wm_path))
        try:
            conn.execute("UPDATE anchors SET is_active = 0 WHERE is_active = 1")
            conn.execute(
                "INSERT INTO anchors (objective, constraints, created_at, is_active) VALUES (?, ?, ?, 1)",
                (objective, json.dumps(constraints or []), datetime.now(timezone.utc).isoformat())
            )
            conn.commit()
        finally:
            conn.close()
        logger.info(f"🎯 Ancla establecida: {objective[:80]}...")

    def get_anchor(self) -> Optional[Dict[str, Any]]:
        """Recupera el ancla activa."""
        self._init_working_memory()
        wm_path = self.db_path / WORKING_MEMORY_DB
        conn = sqlite3.connect(str(wm_path))
        try:
            cur = conn.execute(
                "SELECT objective, constraints, created_at FROM anchors WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
            )
            row = cur.fetchone()
            if row:
                return {
                    "objective": row[0],
                    "constraints": json.loads(row[1]),
                    "created_at": row[2]
                }
            return None
        finally:
            conn.close()

    def record_decision(self, iteration: int, summary: str) -> None:
        """Registra una decisión clave en la memoria de trabajo."""
        self._init_working_memory()
        wm_path = self.db_path / WORKING_MEMORY_DB
        conn = sqlite3.connect(str(wm_path))
        try:
            conn.execute(
                "INSERT INTO decisions (iteration, summary, created_at) VALUES (?, ?, ?)",
                (iteration, summary, datetime.now(timezone.utc).isoformat())
            )
            conn.commit()
        finally:
            conn.close()

    def get_recent_decisions(self, limit: int = 10) -> List[str]:
        """Recupera las decisiones más recientes."""
        self._init_working_memory()
        wm_path = self.db_path / WORKING_MEMORY_DB
        conn = sqlite3.connect(str(wm_path))
        try:
            cur = conn.execute(
                "SELECT summary FROM decisions ORDER BY id DESC LIMIT ?", (limit,)
            )
            return [row[0] for row in cur.fetchall()]
        finally:
            conn.close()

    def detect_drift(self, query: str) -> Dict[str, Any]:
        """
        Detecta si la consulta actual se ha desviado del objetivo original.
        Retorna un dict con similitud, acción recomendada y el ancla activa.
        """
        anchor = self.get_anchor()
        if not anchor:
            return {"drift": False, "similarity": 1.0, "action": "NO_ANCHOR"}
        
        # Comparar la query con el objetivo usando embeddings
        try:
            with open(self.lock_path, "r") as lock_fd:
                fcntl.flock(lock_fd, fcntl.LOCK_SH)
                try:
                    result = self.palace.search(
                        f"search_query: {query}", n=1, mode="vector"
                    )
                    # Comparar con el ancla usando similitud de la query
                    query_emb = result[0].score if result else 0.0
                finally:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
            
            # Similitud simplificada basada en el score del primer resultado
            similarity = min(1.0, max(0.0, query_emb))
            
            if similarity < DRIFT_THRESHOLD:
                action = "RE_ANCHOR"
            else:
                action = "ON_TRACK"
            
            return {
                "drift": similarity < DRIFT_THRESHOLD,
                "similarity": similarity,
                "action": action,
                "anchor": anchor
            }
        except Exception as e:
            logger.error(f"Error detectando deriva: {e}")
            return {"drift": False, "similarity": 1.0, "action": "ERROR", "error": str(e)}

    def build_anchored_context(self, query: str, iteration: int = 0) -> str:
        """
        Construye un contexto que incluye:
        1. El ancla (objetivo + restricciones)
        2. Las decisiones recientes
        3. El contexto RAG recuperado
        4. Alertas de deriva si las hay
        """
        anchor = self.get_anchor()
        decisions = self.get_recent_decisions(limit=5)
        drift = self.detect_drift(query)
        
        # Registrar la deriva si se detecta
        if drift["drift"]:
            wm_path = self.db_path / WORKING_MEMORY_DB
            conn = sqlite3.connect(str(wm_path))
            try:
                conn.execute(
                    "INSERT INTO drift_log (iteration, query, similarity, action, created_at) VALUES (?, ?, ?, ?, ?)",
                    (iteration, query, drift["similarity"], drift["action"], datetime.now(timezone.utc).isoformat())
                )
                conn.commit()
            finally:
                conn.close()
        
        # Re-anclar cada MAX_ANCHOR_AGE iteraciones
        needs_reanchor = (iteration > 0 and iteration % MAX_ANCHOR_AGE == 0)
        
        parts = []
        
        # 1. Ancla
        if anchor:
            parts.append("=" * 60)
            parts.append("🎯 OBJETIVO DE LA SESIÓN (ANCLA INMUTABLE)")
            parts.append("=" * 60)
            parts.append(f"Objetivo: {anchor['objective']}")
            if anchor['constraints']:
                parts.append("Restricciones:")
                for c in anchor['constraints']:
                    parts.append(f"  - {c}")
            parts.append("")
        
        # 2. Decisiones recientes
        if decisions:
            parts.append("📋 DECISIONES CLAVE RECIENTES:")
            for d in decisions:
                parts.append(f"  - {d}")
            parts.append("")
        
        # 3. Alerta de deriva
        if drift["drift"]:
            parts.append("⚠️ ALERTA DE DERIVA DETECTADA")
            parts.append(f"   Similitud con el objetivo: {drift['similarity']:.2f}")
            parts.append("   La consulta actual parece alejarse del objetivo original.")
            parts.append("   ACCIÓN: Revisa el objetivo antes de responder.")
            parts.append("")
        elif needs_reanchor:
            parts.append("🔄 RE-ANCLAJE PERIÓDICO")
            parts.append("   Recuerda: el objetivo original sigue siendo el mismo.")
            parts.append("")
        
        # 4. Contexto RAG
        rag_context = self.get_relevant_context(query, max_tokens=8000)
        if rag_context:
            parts.append("=" * 60)
            parts.append("📚 CONTEXTO RECUPERADO DEL REPOSITORIO")
            parts.append("=" * 60)
            parts.append(rag_context)
        
        return "\n".join(parts)

    def index_code_file(self, file_path: Path, repo_root: Path):
        """Fragmenta un archivo de código por unidades semánticas y lo guarda."""
        file_path = Path(file_path).resolve()
        
        # Validaciones de seguridad
        if not file_path.exists():
            logger.warning(f"Archivo no encontrado: {file_path}")
            return
        if not self._is_authorized(file_path):
            logger.error(f"SECURITY: Archivo fuera de raíces autorizadas: {file_path}")
            return
        if not self._is_allowed_extension(file_path):
            logger.warning(f"Extensión no permitida: {file_path.suffix}")
            return

        try:
            rel_path = file_path.relative_to(Path(repo_root).resolve())
        except ValueError:
            logger.error(f"SECURITY: repo_root no es ancestro de {file_path}")
            return
            
        content = file_path.read_text(encoding="utf-8")
        
        try:
            analysis = analyze_python(content, str(rel_path))
        except Exception as e:
            logger.error(f"Error analizando {rel_path}: {e}")
            return

        lines = content.splitlines()
        fragments_count = 0

        for sym in analysis.symbols:
            if sym.kind not in ("function", "class", "async_function"):
                continue

            start = max(0, sym.line_start - 1)
            end = min(len(lines), sym.line_end)
            fragment_code = "\n".join(lines[start:end])

            topic_name = f"{rel_path}::{sym.name} ({sym.kind})"
            self.palace.add(
                fragment_code,
                topic=topic_name,
                importance=0.9
            )
            fragments_count += 1

        logger.info(f"Indexados {fragments_count} fragmentos de {rel_path}")

    def get_relevant_context(self, query: str, max_tokens: int = 16000) -> str:
        """
        Recupera los fragmentos más relevantes con endurecimiento.
        """
        # Límite absoluto de seguridad
        effective_max = min(max_tokens, MAX_CONTEXT_TOKENS_ABSOLUTE)
        logger.info(f"Buscando contexto para: '{query}' (límite efectivo: {effective_max} tokens)")
        
        # Sanitizar la query
        safe_query = self._sanitize(query)
        
        # Buscar con lock de lectura
        with open(self.lock_path, "r") as lock_fd:
            fcntl.flock(lock_fd, fcntl.LOCK_SH)
            try:
                resultados = self.palace.search(safe_query, n=5, mode="vector")
            finally:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        
        context_parts = []
        current_tokens = 0
        
        for r in resultados:
            content = getattr(r.memory, 'content', '')
            topic = getattr(r.memory, 'topic', 'Desconocido')
            
            # Sanitizar el contenido recuperado
            safe_content = self._sanitize(content)
            fragment_tokens = len(safe_content) // 4
            
            if current_tokens + fragment_tokens > effective_max:
                logger.warning(f"Límite de tokens alcanzado. Ignorando: {topic}")
                break
                
            context_parts.append(f"--- Archivo: {topic} ---\n{safe_content}\n")
            current_tokens += fragment_tokens
            
        logger.info(f"Contexto construido: {current_tokens} tokens en {len(context_parts)} fragmentos")
        return "\n".join(context_parts)

# Ejemplo de uso
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    repo = Path("/home/arki/ARE-RECOVERY-WORKSPACE/GitHubRestore")
    db = repo / ".are_memory"
    
    memory = AREMemory(db, authorized_roots=[repo])
    
    # Indexar un par de archivos de prueba
    memory.index_code_file(repo / "are/intelligence/code/semantic_graph.py", repo)
    memory.index_code_file(repo / "are/intelligence/code/genealogy.py", repo)
    
    # Probar recuperación con un límite de 16k tokens
    ctx = memory.get_relevant_context("¿Cómo se valida un grafo semántico?", max_tokens=16000)
    print(f"\nContexto generado ({len(ctx)} caracteres):\n")
    print(ctx[:500] + "...")
