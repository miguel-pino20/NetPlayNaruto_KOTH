# Narutimate Online

## Compatibilidad con mando

Todo cambio o adaptación de la interfaz del launcher debe poder usarse con mando de principio a fin.

- Conserva los controles de teclado y ratón. Permite navegar, seleccionar, confirmar, cancelar y volver con mando, incluidos submenús, listas, ajustes, diálogos y mensajes de error.
- Reutiliza las acciones de `launcher_gamepad.py`. Mantén Start para Opciones y Select para Perfil. Muestra las indicaciones correspondientes al dispositivo activo en Xbox, PlayStation y Nintendo Switch.
- Mantén visible la selección, desplaza las listas cuando haga falta y restaura el foco al volver. Evita que una pulsación active también la pantalla de fondo.
- Prueba cada flujo modificado con mando físico o virtual. Indica qué se verificó y cualquier limitación pendiente.

## Android · Uso autónomo con tacto y con mando

Esta regla se aplica a todos los flujos móviles, tanto existentes como nuevos. Cada función debe ejecutarse en el propio teléfono y poder completarse de dos maneras independientes, solo con tacto y solo con mando. No exigir un PC, ADB, ratón, teclado físico ni herramientas de desarrollo para el uso normal.

- Diseña para la pantalla y el ciclo de vida de Android. Usa las funciones del sistema para archivos, permisos, teclado en pantalla y regreso desde otras aplicaciones. Conserva la selección y los cambios pendientes al alternar entre tacto y mando.
- Ofrece equivalentes táctiles para los atajos del mando y equivalentes con mando para los gestos. Incluye escritura, desplazamiento, diálogos, errores, cancelación y reintentos.
- Prueba cada recorrido por separado con tacto y mando. Registra las simulaciones durante el desarrollo. Para darlo por validado exige evidencia en un teléfono Android con pantalla táctil y mando físico. Si una pantalla externa impide completar el recorrido, registra el bloqueo y mantén la tarea abierta.
