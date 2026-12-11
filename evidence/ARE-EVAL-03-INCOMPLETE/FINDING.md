# F5 — ARE-EVAL-03 INCOMPLETA (evidencia versionada)
- Presupuesto: 500,000 tokens. Consumido en ~14-17 preguntas de 115.
- Promedio real: ~36,000 tokens/pregunta. Presupuesto necesario: ~4.1M.
- Bug de harness: FINAL_REPORT_NOT_SAVED en sesiones con tokens reales.
- Veredicto Red Team: F5 = BLOCK. No certificar modelos hasta re-corrida
  con presupuesto >= 4.5M o max_tokens cap 8192 por pregunta.
