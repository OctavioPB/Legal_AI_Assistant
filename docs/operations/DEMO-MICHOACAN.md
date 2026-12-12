# Demo para un abogado de Michoacán

Guion para mostrar la aplicación a un abogado o abogada en ejercicio. Los datos de la demo, como el despacho, los clientes y
los documentos, son ficticios. Las respuestas no: las escribió la propia aplicación con el modelo local y pasaron la misma
verificación que cualquier consulta. Lo que el abogado ve es lo que la app hace.

## Qué está precargado

Despacho **Villaseñor & Asociados, Abogados (Morelia)**, con dos cuentas: la Lic. Mariana Villaseñor Ortiz (administradora)
y el Lic. Jorge Tapia Ruiz (asociado). El despacho, los correos y las contraseñas están en `.demo-michoacan-credentials`, en la
raíz del repositorio, un archivo que nunca se sube a git. Entre como la Lic. Villaseñor.

| Asunto | Qué contiene |
|---|---|
| **Pérez Gómez vs. Empacadora Aguacates del Balsas**, despido injustificado (Uruapan) | Contrato de trabajo, aviso de terminación defectuoso y recibo de nómina; 5 consultas, una investigación con 2 preguntas y un caso en Argumentar (ataque de la contraparte y argumento fortalecido); 4 fuentes guardadas (LFT 47, 48, 518 y 684-B); 3 vínculos documento → ley; 3 notas; el borrador de demanda revisado; la hoja de puntos clave. Compartido con el Lic. Tapia. |
| **Inmobiliaria Tarascos vs. Comercializadora Purépecha**, rentas vencidas (Morelia) | Contrato de arrendamiento; 3 consultas al Código Civil de Michoacán y al contrato; una investigación sobre la demanda (Código de Procedimientos Civiles de Michoacán); fuente y vínculo al art. 1559; una nota. |
| **Agroinsumos del Bajío vs. Huertas San Juan**, cobro de pagaré (Zamora) | Pagaré; 3 consultas: requisitos del pagaré, prescripción de la acción cambiaria y vía ejecutiva mercantil. |
| **Defensa de Luis Alberto Huerta**, robo (Zamora) | 2 consultas: la pena del robo en el Código Penal de Michoacán y el acuerdo reparatorio en el CNPP. |
| **Ramírez Soto vs. Morales Díaz**, pensión alimenticia (Morelia) | Convenio de divorcio de 2023 y recibo de nómina del padre; 4 consultas al Código Familiar de Michoacán y al convenio (qué comprenden los alimentos, art. 443; el incremento automático anual, art. 451; las medidas del auto de admisión, art. 464; la pensión pactada, cláusula TERCERA); una investigación (aumento de la pensión, arts. 451, 462 y 474; la pena por incumplir, art. 181 del Código Penal); dos casos en Argumentar (el incremento no pagado y el aumento proporcional); 7 fuentes guardadas; 3 vínculos documento → ley; 3 notas; la hoja de puntos clave. Compartido con el Lic. Tapia. |
| Fuera de asuntos | «Consultas rápidas»: vacaciones con seis años de servicio, y una pregunta que la app **no** responde (el registro sanitario de huertas: esa ley no está cargada). Una comparación Michoacán / Jalisco / Guanajuato del plazo máximo del arrendamiento. |

Los archivos Word están en `data/demo/michoacan/`; súbalos en vivo si quiere mostrar cómo entra un documento. El borrador de
demanda revisado está en `escrito-demanda-perez-gomez.txt`.

## Antes de la demo

1. Arranque la app: haga doble clic en «Iniciar Legal AI» o, si el abogado está en otra ciudad, ejecute
   `powershell -ExecutionPolicy Bypass -File scripts\dev-up.ps1 -Remote` y mándele el enlace de acceso
   (`docs/operations/LOCAL_DEMO.md`, modo remoto).
2. Haga una pregunta cualquiera unos minutos antes, para que el modelo ya esté cargado. La primera respuesta tras arrancar
   tarda más.
3. Tenga a la mano un documento ficticio propio por si el abogado quiere subir algo en vivo.

## El mensaje en una frase

«Es un asistente de investigación que solo afirma lo que está en la ley cargada, cita cada afirmación y lo comprueba antes de
mostrárselo; si no encuentra fundamento, se lo dice.»

## Recorrido de 20 minutos

**1. Inicio (2 min).** «¿Qué necesita resolver hoy?». Señale los tres modos: *Respuesta breve*, *Investigación a fondo* y
*Preparar un caso*. Abra «Cambiar» y muestre que la jurisdicción se elige de un catálogo: Michoacán incluye la ley federal,
pero nunca la de otro estado. Así nadie recibe una respuesta con un artículo de Jalisco por error.

**2. El asunto laboral (4 min).** En *Mis asuntos*, abra **Pérez Gómez**: la carátula con el expediente y las pestañas.
En *Consultas*, abra «Requisitos del aviso de rescisión»:
- Cada afirmación lleva su número de fuente; al lado, en el margen, está el texto del artículo.
- Abra **«¿Por qué confiar?»**: la constancia dice qué se comprobó al responder, qué se volvió a comprobar hoy y, con
  franqueza, lo que la app **no** comprueba: si la paráfrasis es fiel, si la norma aplica a su caso y si la respuesta está
  completa. Eso sigue siendo trabajo del abogado.
- Las preguntas 4 y 5 son sobre **los documentos del cliente** (el salario del contrato y lo que dice el aviso). La cita
  apunta a la cláusula del documento subido, igual que a un artículo.

**3. Investigación a fondo (2 min).** Abra «Prescripción y prestaciones por despido». Cada pregunta produce un expediente
con planteamiento, marco jurídico, análisis y fuentes. «Exportar PDF» lo imprime con la constancia de verificación al final.

**4. Preparar un caso (3 min).** Abra «Demanda Pérez Gómez: aviso de rescisión defectuoso». El abogado escribió su argumento;
la app respondió primero **como la contraparte**, con los puntos débiles que atacaría el patrón, y después lo **fortaleció**.
Lo que es estrategia y no ley aparece marcado como razonamiento del asistente, sin cita.

**5. Revisar un escrito (2 min).** En *Revisar un escrito*, abra «Borrador de demanda Pérez Gómez». El borrador tiene cinco
referencias y la app encontró dos errores:
- La cita textual del **art. 518 LFT** no coincide con la ley: el borrador dice «un año»; la ley dice «dos meses».
- El **art. 1052 LFT** no existe.

Las citas de los arts. 47 y 48 coinciden palabra por palabra. Diga al abogado que el escrito no se guarda: solo el reporte.

**6. El expediente de trabajo (2 min).** De vuelta en el asunto:
- *Ley citada y vínculos*: el aviso de la empresa está vinculado al art. 47 con la nota del abogado («no refiere conducta ni
  fecha»). Si una reforma toca ese artículo, la app avisa en ese vínculo.
- *Notas* del asunto (la audiencia de conciliación, el testigo).
- *Hoja clave e impacto*: una hoja de puntos clave de una página para llevar a la audiencia, verificada como una respuesta.
- *Consultas › Buscar en el asunto*: busque «confianza» y aparecen el aviso, el vínculo y la conversación que lo cita.

**7. Otras materias (3 min).** Abra **Ramírez Soto vs. Morales Díaz** (pensión alimenticia): la pregunta «¿aumenta cada
año la pensión fijada en el convenio?» responde con el art. 451 del Código Familiar, y en *Ley citada y vínculos* la cláusula
TERCERA del convenio está vinculada a ese artículo («el convenio no prevé la actualización: la ley la da»). El recibo de
nómina del padre está vinculado a la proporcionalidad (art. 444). Luego abra en un minuto los asuntos de arrendamiento
(Código Civil de Michoacán y el contrato), del pagaré (LGTOC y Código de Comercio) y penal (Código Penal de Michoacán y CNPP). Luego *Biblioteca › Comparar estados*:
para un local comercial, Michoacán permite hasta **15 años** (art. 1559) y Jalisco y Guanajuato hasta **20**, cada columna
citando su propio código.

**8. La negativa (1 min).** En «Consultas rápidas», la pregunta sobre el registro sanitario de huertas de aguacate: la app
responde que no tiene fundamento en lo cargado. **Esto es una función, no una falla**: prefiere decir «no sé» a inventar un
artículo.

**9. Boletín (1 min).** *Boletín* muestra las reformas que detectó la revisión nocturna de las fuentes oficiales y avisa
cuando una toca algo que el despacho ya citó.

**10. En vivo (opcional).** Deje que el abogado haga su propia pregunta. Si quiere probar un documento, súbalo en
*Biblioteca › Documentos del despacho*; el texto queda listo en segundos.

## Preguntas que suele hacer un abogado

- **«¿Se inventa artículos?»** No puede mostrar una cita que no haya recuperado de la ley cargada; si la cita no existe o la
  cita textual no coincide, el sistema regenera la respuesta una vez y, si persiste, la rechaza. Lo que no garantiza es que la
  paráfrasis sea fiel o que la norma aplique: eso lo dice la constancia.
- **«¿Dónde quedan mis datos?»** En esta computadora, no en la nube; el modelo trabaja aquí. Durante la prueba, solo casos
  ficticios (el aviso de privacidad del periodo de prueba lo dice, en `/privacidad`).
- **«¿Qué leyes tiene de Michoacán?»** La Constitución y los códigos Civil, Familiar, Penal, de Procedimientos Civiles,
  Fiscal, Electoral y de Justicia Administrativa, además de toda la ley federal (LFT, CPEUM, Código de Comercio, LGTOC, CNPP, CNPCF,
  Ley de Amparo, fiscales, migratorias y electorales).
- **«¿Y jurisprudencia?»** No está cargada; hoy responde solo con legislación. Dígalo.
- **«¿Y el Código Familiar de Michoacán?»** Está cargado (versión con la reforma del 5 de abril de 2021, la que publica el
  Congreso). Pruebe en vivo «¿Qué comprenden los alimentos según el Código Familiar de Michoacán?» (art. 443) o «¿En qué
  casos se pierde la patria potestad en Michoacán?» (art. 422).
- **«¿Cuánto tarda?»** Entre 15 segundos y un minuto y medio por respuesta, en esta computadora. Con varias personas a la
  vez, las respuestas se hacen en fila.

## Rehacer la demo

```powershell
uv run python scripts/demo/seed_michoacan.py --reset        # borra el despacho demo (solo ese) y lo vuelve a cargar, ~20 min
uv run python scripts/demo/seed_michoacan.py --add-family   # solo agrega el asunto de pensión alimenticia al despacho ya cargado
```

El modelo no siempre da la misma respuesta de una corrida a otra: si al reconstruir una pregunta queda en negativa, vuelva a
hacerla en la app o borre esa conversación y repítala.

Un despacho borrado conserva su nombre corto como registro (ADR-013), así que cada reconstrucción usa el siguiente:
`villasenor-morelia`, `villasenor-morelia-2`, etc. El nombre vigente está en `.demo-michoacan-credentials`. El registro de
la carga queda en `.run/demo-michoacan.out`.
