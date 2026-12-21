# Verificación local del selector UN6

El [mapa de personajes](personajes.md) y el [JSON por ID](personajes.json) se generan desde el estado base de PCSX2 para SLUS-55606, CRC 688C83D6. Los nombres y códigos proceden de `chars_un6.json`. Se conservan sus nombres originales.

Desde la raíz del proyecto se puede repetir la extracción sin abrir el emulador.

```sh
python3 tools/scan_un6.py "/ruta/SLUS-55606 (688C83D6).09.p2s" --verificar docs/un6/selecciones.txt
```

El programa comprueba la huella del estado antes de leer las dos tablas de memoria. La ranura por sí sola no identifica el estado. Para comparar otra edición hay que validar primero sus tablas.

El registro `selecciones.txt` contiene una línea por columna con tres enteros separados por espacios. El primero es la columna, el segundo es el ID leído después de confirmar J1 en la fila inferior y el tercero es el ID de J2 en la superior. En la prueba local se usaron los campos de memoria EE 0xCCFDC0 y 0xCD2990. La opción de verificación compara esas lecturas guardadas y no envía pulsaciones.

La prueba cubre la selección base hasta la confirmación del personaje. Quedan fuera las variantes, los apoyos, los escenarios y el inicio del combate.

## Prueba con R1

El escáner contrasta los nombres de [las variantes](variantes.json) con la tabla interna del estado base. El registro en esa tabla no garantiza que una forma se pueda elegir antes del combate.

En una prueba local independiente con dos mandos virtuales se mantuvo R1 durante 12 fotogramas, se confirmó con X manteniendo R1 y se leyeron los ID al llegar a la selección de apoyo.

| Variantes investigadas | Casillas probadas J1 / J2 | ID obtenidos J1 / J2 |
|---|---|---|
| tyv / skv | tyy / skn | 36 / 37 |
| nrv / ssv | nrt / ssk | 1 / 2 |
| rov / gav | roc / gar | 3 / 4 |
| tov / jrv | tyo / jrb | 14 / 34 |
| kdv / kmv | kdm / kmm | 35 / 38 |
| nwv / scv | nrw / sco | 57 / 63 |
| Alternativas de Sasori y Naruto | sch / nwx | 76 / 120 |

Todas las lecturas correspondieron a las casillas base. No se comprobó la transformación durante la pelea ni se descartaron otros métodos. El escáner solo reproduce la comprobación de nombres. Mantener estas variantes fuera de la selección automática hasta verificar su activación.

## Banlist competitiva

La [banlist](banlist.json) prohíbe iniciar cada pelea de una serie de UN6 con una transformación. Se permite transformarse durante el combate. La regla se aplica a ambos jugadores y deja intacto Combate Libre.

El escáner comprueba cada pareja de ID y código y genera [el catálogo inicial permitido](competitivo.json). Para añadir restricciones de personajes base se puede agregar otro grupo dentro de `seleccion_inicial` y regenerar el catálogo. Conservar el registro de variantes aunque se descubra otra forma de seleccionarlas.

Tourney valida las cinco elecciones al guardar. En 3.3.8 deberá volver a validarlas al iniciar la serie. No aplicar la banlist al detector de resultados ni al personaje observado durante el combate.

## Preparación local de apoyos y escenarios

La prueba usa UN6 A35 original, PCSX2 con PINE y la ranura 9 de la instalación activa. Recarga esa ranura, por lo que se pierde el progreso sin guardar. Ejecutarla solo en una sesión local de prueba sin Netplay conectado. No escribe estados, no abre una sala y no envía resultados.

Desde la raíz del proyecto, con UN6 abierto, este ejemplo prepara Kiba clásico y Hanabi en el campo de entrenamiento.

```sh
python -m tools.prepare_un6 "/ruta/SLUS-55606 (688C83D6).09.p2s" kib hnb 10 --local
```

La herramienta usa el catálogo local de pruebas. Los vetos adicionales de Tourney se consultarán al integrar el selector. La herramienta deja el emulador detenido en el mapa elegido para inspección. Para salir de la prueba, volver a cargar un estado normal o cerrar la emulación.

### 3.3.4 · Apoyos

La posición 0 del carrusel de 34 opciones es «Nenhum». El algoritmo lee el cursor de cada mando después de confirmar los personajes. Calcula la distancia en ambas direcciones y mueve los dos cursores simultáneamente, con seis fotogramas entre pulsaciones. En caso de empate elige izquierda. Verifica ambos ceros antes de confirmar y cancela la preparación si los cursores no responden. El [registro de apoyos](apoyos.tsv) permite revisar la posición inicial observada y la ruta mínima de cada personaje. Durante la ejecución se usan las lecturas actuales.

### 3.3.5 · Escenarios

| ID NetPad | Pantalla | Nombre en el juego | Nombre en español |
|---:|---:|---|---|
| 10 | 11/35 | Campo de Treinamento | Campo de entrenamiento |
| 11 | 12/35 | Campo de Treinamento (Tarde) | Campo de entrenamiento (tarde) |
| 19 | 20/35 | Arena do Exame Chunnin | Arena del Examen Chūnin |
| 21 | 22/35 | Campo Ensolarado | Campo Soleado |
| 24 | 25/35 | Planície do Céu Azul | Llanura del cielo azul |
| 25 | 26/35 | Deserto da Miragem | Desierto del espejismo |

Se utiliza el ID interno de la selección de NetPad. Ambos clientes deberán recibir el mismo ID para cada pelea. La prueba local comprueba la lectura de vuelta antes de avanzar. La aceptación conjunta y el arranque sincronizado corresponden a la integración de la serie.


## Alineación competitiva

En Camino Ninja, abre **Mi alineación** y selecciona una de las cinco tarjetas. Se puede repetir personaje. Usa la cruceta o las flechas para recorrer la cuadrícula. Cambia de página con los botones superiores del mando o Q/E. Atrás vuelve de la cuadrícula a la alineación. Desde las tarjetas, Atrás descarta los cambios sin guardar. Selecciona **Guardar alineación** para conservar las cinco elecciones en Tourney.

El launcher consulta `GET /api/netplay/ranked/un6/characters/`. La respuesta incluye los personajes permitidos y la alineación de la cuenta autenticada, inicialmente vacía. Un personaje vetado tras el guardado aparece como una posición vacía. El guardado usa POST en la misma ruta con un cuerpo como `{"lineup":[16,6,16,18,1]}`. Si cambia la lista y una elección deja de ser válida, el servidor responde con 409 y el launcher vuelve a consultar los personajes. Las elecciones permitidas del borrador se conservan.

Aplicar la migración 0060 de Tourney antes de usar esta versión.

## Sincronización 3.3.8

Actualizar Tourney y los dos launchers. El protocolo 8 separa su cola de los clientes anteriores. Cada participante debe guardar cinco elecciones válidas en **Mi alineación**. Tourney comprueba los vetos al entrar y al crear la serie. Guarda una copia de ambas listas con cinco escenarios distintos elegidos entre los seis permitidos. Editar la alineación después solo afecta a futuras series.

En la primera pelea ambos emuladores preparan los personajes y el escenario con apoyo «Nenhum». Cada cliente comunica el número de pelea, los dos identificadores, el escenario y el fotograma de espera. Tourney exige que coincidan los dos informes antes de permitir el inicio. Una discrepancia envía la serie a revisión. Esta comprobación depende de los datos declarados por los clientes.

Para validar en dos PC, buscar con dos cuentas de prueba, aceptar y comparar la barra de ambos launchers con la selección visible en UN6. Comprobar que el combate inicia sin intervención y que el primer resultado actualiza ambas barras. Un empate mantiene la misma selección.

## Restricciones 3.3.9

Camino Ninja reutiliza el estado original de UN6 A35. Durante la apertura automática, NetPad solo transmite los pulsos de confirmación programados hasta que el juego indica combate (0x0F). Así, pulsar Atrás durante la preparación no cambia los personajes ni el escenario. Al entrar en combate se habilitan los ataques con Triángulo y el resto de controles de juego.

El filtro desactiva Start en los dos mandos durante la sesión competitiva. El launcher mantiene Start para Opciones y Select para Perfil. Los atajos propios de PCSX2, como la pausa del emulador, quedan fuera del filtro. Esta medida depende del cliente y no acredita la integridad de la partida ante el servidor.

El bloqueo de navegación se aplica en cada preparación automática. Combate Libre usa su flujo habitual.

## Recarga 3.3.10

Actualizar Tourney antes de usar el launcher con protocolo 8. Ambos jugadores necesitan la misma versión. Se reutiliza la migración 0060 y el estado original de la ranura 9. Se conservan los protocolos anteriores en colas separadas.

Tourney numera los intentos desde 1 y calcula la posición de la alineación sumando las victorias de ambos jugadores más uno. Cada intento puede producir un único resultado, aunque lo informen ambos clientes. Un informe válido basta. Una discrepancia en una serie abierta envía el caso a revisión. El empate avanza el número de intento y conserva la posición. Al llegar a tres victorias termina la serie sin otra recarga.

Cada cliente espera la orden de Tourney, comprueba el estado local y recarga PCSX2 sin cerrar el proceso. Prepara ambos personajes, «Nenhum» y el escenario. Los dos clientes deben confirmar la selección y el fotograma antes de reanudar la conexión con un identificador nuevo. Un mensaje anterior no desbloquea la nueva pelea. Si el resultado no llega en 45 segundos o la confirmación de selección tarda más de 60, se detiene la sesión.

Para 3.3.11, comprobar con dos cuentas una victoria, un empate por tiempo y el cierre al tercer punto. Revisar que coincidan marcador y selección en ambas pantallas y que un intento repetido no duplique el punto. Probar el abandono durante la preparación y el cierre de PCSX2. La prueba local de 3.3.10 indujo las recargas y verificó Tourney por separado.
