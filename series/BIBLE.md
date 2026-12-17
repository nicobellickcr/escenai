# Biblia de la serie — <NOMBRE DE TU SERIE>

> Tu serie, tu tema, tu negocio. Escribe `/mi-serie` y Claude la llena contigo en 5 minutos, o edítala a mano.
> Ejemplos completos en `series/ejemplos/` (IA desde cero, setters de citas de ventas). Los datos (duración, CTA, oferta) están en `series/serie.yaml`; el look en `series/estilo.yaml`.

## Qué es
<Qué explica la serie y a dónde lleva a quien la ve. Ej.: "Videos cortos que enseñan a conseguir y llevar citas de ventas por chat, desde cero hasta tu primer cliente.">

## Audiencia
<Quién la ve, qué sabe, qué quiere, qué le frustra.>

## Tu negocio (cómo conecta el contenido con lo que ofreces)
- Ofreces: <producto / servicio / comunidad>. Para: <quién>.
- Cada episodio enseña algo útil por sí solo; la oferta aparece solo en el CTA, nunca como anuncio en medio.
- CTA hablado: "<lo que dice la voz>" · En pantalla: <@usuario o palabra clave>.

## Voz y tono
- <Tú/usted, país o neutro LATAM. Frases cortas, ritmo hablado, cero relleno.>
- <Personalidad: ej. coach directo que ya hizo el trabajo; profe paciente; amigo que te cuenta el secreto.>
- Analogías del mundo de tu audiencia (<ej.: el mercado, WhatsApp, el fútbol, la tienda del barrio>).
- Una línea de tu perspectiva por episodio ("Cuando yo empecé…"), siempre general.

## Reglas duras
- Nada de promesas de ingresos ni resultados garantizados. (Las plataformas y tu audiencia lo castigan.)
- No reveles lo interno de tu negocio (procesos privados, proveedores, clientes, claves). Enseñas el concepto, no la receta privada.
- Datos correctos. Si algo puede haber cambiado, no lo pongas o márcalo [VERIFICAR].
- <Tus reglas: palabras que no usas, temas que no tocas, etc.>

## Ganchos e historia
Antes de escribir, lee `docs/ganchos.md`: las 7 reglas del gancho, los patrones (`hook_pattern:` en el guion) y el **arco de historia** (gancho → pregunta → viaje con fallo y arreglo → revelación → checklist con nombre → tu línea → loop/CTA). El arco manda sobre el orden de abajo; las partes siguen existiendo dentro de él.

## Estructura de cada episodio
1. **Gancho** (primeros 2–3 s): afirmación sorprendente o pregunta que pica. Nada de "hola, bienvenidos".
2. **Promesa**: qué vas a entender al final.
3. **La idea en simple**: una analogía cotidiana.
4. **Cómo funciona**: paso a paso, visual que se construye.
5. **Ejemplo concreto**: un caso real o una demo.
6. **El error común / mito**.
7. **Tu perspectiva**: 1 línea.
8. **Resumen en una frase** + puente al siguiente + CTA (≤ 6 s).
(En formato corto: gancho → idea → ejemplo → CTA.)

## Formato del guion
- Archivo `scripts/NNN-slug.md` (ver `scripts/_TEMPLATE.md`). `/guion` lo escribe contigo.
- Cada escena: `VOZ:` máx. 20 palabras · `VISUAL:` qué se ve y cómo se anima · `PANTALLA:` opcional (≤ 6 palabras).
- En `modo: cine` (ver `docs/cine.md`): `VOZ:` máx. 16 palabras, escenas cortas, `TOMA:` en cada escena y `LOOP:` en la última.
- Largo total según `series/serie.yaml → formato`.

## Temario
<Según `estructura` en serie.yaml:>
- **niveles:** <Nivel 1 · …: tema · tema · tema> …
- **pilares:** <Pilar A · … / Pilar B · … / Pilar C · …> (rotan cada semana)
- **libre:** <lista de próximos 10 temas>

## Recursos visuales que se repiten (tu sello)
<2–3 objetos o personajes que vuelven en cada episodio. Ej.: un celular con el chat del prospecto, un marcador de citas agendadas, un personaje "el prospecto frío".>
- Personaje guía (opcional): <nombre, personalidad en una línea y archivo SVG/PNG tuyo, o "ninguno">. Aparece solo en los puntos de giro (el fallo, la revelación, tu línea, el CTA), no en todas las escenas.
