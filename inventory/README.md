# Inventory - Model Lab
Este directorio contiene el inventario verificable de modelos disponibles en IA-LAB.
## Archivo: models.json
Generado por scripts/build_inventory.py. Contiene:
- name: nombre del archivo .gguf
- path: ruta absoluta en disco
- size_bytes / size_mb: tamano del archivo
- sha256: hash criptografico (para verificar integridad)
## Regenerar el inventario
python3 scripts/build_inventory.py
## Politica de integridad
Ningun modelo se considera valido para evaluacion si su sha256 no coincide con el registrado aqui.
