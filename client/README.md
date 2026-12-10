# IA-LAB frontend

Frontend independiente de IA-LAB. Stack: React 18, TypeScript y Vite.

## Requisitos

- Node.js 20.19+ o 22.12+
- npm 10+

## Desarrollo

```bash
cd client
npm install
npm run dev
```

Vite escucha en `0.0.0.0:5173` para permitir acceso desde la red local. En esta primera etapa el cockpit es interactivo a nivel de interfaz; las llamadas a modelos permanecen deshabilitadas hasta conectar la API propia.

## Validación

```bash
npm run build
npm test
```

No considerar el frontend validado hasta que ambos comandos terminen correctamente en el entorno objetivo.