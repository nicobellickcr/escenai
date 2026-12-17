# Ganchos e historia: los primeros segundos y lo que hace que la gente se quede

Esta guía vale para **los dos modos** (`modo: animado` y `modo: cine`) y para cualquier tema: ventas, cocina, finanzas, fitness, tecnología, tu negocio. `/guion`, `/make-video` y el crítico la leen. Es parte del motor: llega con cada `/actualizar`.

La idea de fondo: un video corto no gana por el diseño, gana por la **premisa y el guion**. El mismo look con un gancho débil rinde mucho peor. Por eso escribimos historias, no clases.

## Las 7 reglas

1. **Los segundos 0–3 llevan la frase más fuerte y el mejor movimiento.** Nada de saludo, número de episodio, recap ni definición. El cuadro 0 es la portada: el gancho ya se lee sin sonido.
2. **El pago o la paradoja se ve antes del segundo 7.** Si tu gancho es un antes y después, los dos resultados están lado a lado en pantalla antes de 7 s. Si es una paradoja, los dos datos que no encajan ya están visibles.
3. **La promesa es una habilidad, no un tema.** Di "hoy aprendes a…" o "vas a saber exactamente qué pasa cuando…", nunca "hoy hablamos de…".
4. **El recap cabe en una escena de 4 s o menos.** Un mapa largo de la serie al inicio espanta a la gente.
5. **La historia tiene un fallo y un arreglo.** Alguien (tú, el espectador, un cliente, tu personaje guía) intenta algo, le sale mal, cambia **una** cosa y le sale bien. El espectador se ve a sí mismo ahí.
6. **Lo que se llevan sirve hoy y tiene nombre.** Una checklist de 2–3 partes que se pueda copiar (ej.: "Foto · Precio · Pregunta"). Ponle nombre en pantalla en el momento en que se completa.
7. **El CTA invita a participar.** Pide que comenten algo que hicieron ("comenta tu antes y después") o que se lo manden a alguien. Los CTA de embudo (link, comunidad, oferta) van en el caption o en el comentario fijado, no en el cierre hablado.

## Patrones de gancho (elige uno por episodio y escríbelo en `hook_pattern:`)

| Patrón | Forma | Ejemplo |
|---|---|---|
| `antes_despues` | La misma cosa, dos resultados; muestra los dos | "Mismo producto, mismo precio. Un mensaje vende cero. El otro vende diez." (ventas) |
| `paradoja` | Dos datos que no deberían encajar, casi siempre un número | "¿Cómo un restaurante gana más vendiendo el plato más barato?" (finanzas de negocio) |
| `que_pasa_cuando` | Una acción de todos los días y el viaje invisible detrás | "¿Qué pasa de verdad cuando pagas con el celular?" (tecnología) |
| `tu_problema` | El dolor del espectador, específico | "Comes sano toda la semana y el lunes pesas lo mismo." (fitness) |
| `mito` | Una creencia y luego "es al revés" | "Lavar el pollo antes de cocinarlo no lo limpia." (cocina) |
| `secreto_a_la_vista` | Algo que usan a diario y nunca notaron | "Cada precio que termina en 99 te está hablando. Ahora mismo." (finanzas personales) |
| `reto` | Una pregunta que van a responder mal | "¿Cuánto te cuesta de verdad un café diario en un año? Casi nadie acierta." (finanzas personales) |
| `escala` | Un número enorme hecho físico | "Miles de computadoras, en un edificio que nunca vas a ver, respondiendo tu búsqueda." (tecnología) |

**Evita como apertura:** un número de episodio o de nivel, "hoy vamos a ver", una definición, una cita o fuente, un truco sobre el video mismo ("esta voz la hizo una IA" da curiosidad, no retención).

Revisa los datos de tus ejemplos: si un número puede haber cambiado, márcalo [VERIFICAR].

## El arco de historia (7 tiempos)

Reemplaza el orden de clase. Las partes de la estructura de tu `series/BIBLE.md` siguen cabiendo adentro. Los tiempos son para un episodio de ~2 min; en formatos cortos, comprime el viaje y une revelación con checklist.

| Tiempo | Cuándo | Qué pasa | Idea de toma (cine) |
|---|---|---|---|
| 1 Gancho | 0–3 s | Paradoja, antes/después o "qué pasa cuando" | Toma real (B-roll) de la acción cotidiana |
| 2 Pregunta | 3–8 s | La pregunta que responde el episodio + la promesa ("vamos detrás de cámaras") | La cámara empieza a entrar en el mundo |
| 3 Viaje con fallo y arreglo | 8–60 s | Sigue la cosa por dentro, una capa por tiempo; falla, luego el arreglo | Zoom continuo; etiquetas numeradas `01 / …` |
| 4 Revelación | ~60–80 s | La respuesta a la paradoja del gancho cae como número, imagen o nombre | Número grande que rueda o palabra que se arma |
| 5 Checklist con nombre | ~80–110 s | La checklist con nombre y el antes/después del propio espectador | Checklist que se marca, sostenida 1 s |
| 6 Tu línea | 1 escena | Una línea tuya, de alguien que hace esto todos los días (general) | El personaje guía en un punto de giro, o tu B-roll |
| 7 Loop / CTA | últimos 6–8 s | El cierre lleva de vuelta a la primera línea; CTA de participación | La cámara vuelve a la toma del cuadro 0 |

## Final en loop

En `modo: cine` es obligatorio; en `animado` es opcional.
- La última frase hablada empalma con la primera ("…y por eso, cuando pagas con el celular…" → gancho).
- La cámara vuelve a la composición del cuadro 0, así la repetición no tiene costura visible.
- En el guion, escribe `LOOP:` en la última escena (cómo empalma). `tools.qa_render` compara el primer y el último cuadro en cine.

## Trucos de retención permitidos

- **Bucle abierto:** haz la pregunta en la escena 1 y respóndela solo en la revelación. Recuérdala una vez a la mitad ("ya casi llegamos a la parte del precio").
- **Interrupción de patrón:** cambia de escala o de tipo de toma cada 2–4 s (animado) o cada 1–2 s (cine). Nunca dos escenas con la misma forma seguidas.
- **Un número que aterriza:** contadores grandes, pero máximo 3 números duros por episodio y sin montones de citas.
- **Personaje guía solo en puntos de giro:** si tu serie tiene uno, aparece donde la historia gira (el fallo, la revelación, tu línea, el CTA), no en todas las escenas.

## Chequeo del gancho (antes de construir; luego lo revisa el crítico)

- Lee en voz alta solo las escenas 1–2. ¿Un extraño se detendría? ¿Cuál es exactamente la paradoja o el antes/después?
- ¿El pago se ve antes del segundo 7?
- Mira el cuadro 0 sin sonido. ¿Puedes decir de qué trata el video en 5 palabras?
- ¿Los primeros 3 s son el momento más llamativo del episodio? Si una escena posterior se ve mejor, mueve ese look al inicio.
