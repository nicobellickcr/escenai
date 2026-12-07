# Biblia de la serie — <NOMBRE DE TU SERIE>

> Plantilla editable. Reemplaza lo que está entre `< >` con lo tuyo. El ejemplo de abajo es una serie que enseña IA desde cero; cámbialo por tu tema. Esta biblia la leen Claude Code (`/make-video`) y tu proyecto de guiones en claude.ai.

## Qué es
Serie de videos animados de 2 a 2,5 minutos, en español, narrados con tu voz clonada. <Qué explica la serie, de dónde a dónde.> Debe **entretener, enganchar y enseñar**: alguien debe poder estudiar con estos videos.

## Audiencia
<Quién la ve. Ejemplo: hispanohablantes de LATAM, 18–40, curiosos por la IA, sin formación técnica al principio.>

## Voz y tono
- Tú, español neutro latinoamericano. Frases cortas, ritmo hablado, cero relleno.
- Curiosidad y misterio: "esto es lo que casi nadie te explica". Nunca hype vacío ni promesas de dinero.
- Analogías cotidianas de tu audiencia (la tienda del barrio, el bus, el mercado, WhatsApp, la abuela cocinando).
- Hablas como alguien que hace el trabajo todos los días, no como profesor ni gurú. Una línea de perspectiva propia por episodio ("Cuando construyo agentes, lo primero que…"), siempre general.

## Reglas duras
- Nada de ingresos, resultados o cifras personales.
- Nunca revelar detalles internos de lo que construyes (tu producto, tus prompts, workflows concretos, proveedores, socios, claves). Se enseñan los conceptos, no la receta.
- Datos técnicos correctos. Si un dato puede haber cambiado (precios, modelos, versiones), no ponerlo, o marcarlo para verificar.
- Términos en inglés solo cuando son el nombre real (token, prompt, agent). Explícalos la primera vez.

## Estructura de cada episodio (2:00–2:30 · 300–380 palabras)
1. **Gancho** (0–8 s): afirmación sorprendente o pregunta que pica. Nada de "hola, bienvenidos".
2. **Promesa** (8–15 s): qué vas a entender al final.
3. **La idea en simple**: una analogía cotidiana.
4. **Cómo funciona por dentro**: paso a paso, visual que se construye.
5. **Ejemplo concreto**: un caso real o una demo mental.
6. **El error común / mito**: lo que la mayoría cree mal.
7. **Tu perspectiva**: 1 línea, general.
8. **Resumen en una frase** + **puente al siguiente episodio** + CTA corto (≤ 6 s).

## Formato del guion (lo que Claude Code recibe)
- Archivo `scripts/NNN-slug.md` con front matter y escenas.
- **Cada escena:** `VOZ:` 1–2 oraciones, **máximo 20 palabras**. `VISUAL:` qué se ve y cómo se anima (concreto). `PANTALLA:` opcional, texto en pantalla (≤ 6 palabras).
- 18–26 escenas por episodio.
- Ver `scripts/_TEMPLATE.md` y el ejemplo completo `scripts/001-que-es-un-llm.md`.

## Escalera de niveles (el temario) — ejemplo
- **Nivel 1 · Fundamentos:** IA vs Machine Learning vs LLM · Qué es un LLM (predice la siguiente palabra) · Tokens · Ventana de contexto · Por qué alucina · Temperatura.
- **Nivel 2 · Usarla bien:** Qué es un prompt de verdad · Dar contexto y ejemplos · Roles e instrucciones · Pensar paso a paso · Multimodal (imágenes, voz).
- **Nivel 3 · Conectarla:** Qué es una API · Embeddings · RAG · Herramientas / function calling · MCP.
- **Nivel 4 · Agentes:** Qué es un agente · El loop del agente · Memoria · Planificación · Subagentes y críticos.
- **Nivel 5 · Workflows agénticos:** El modelo decide, el código ejecuta · Herramientas pequeñas e idempotentes · Aprobación humana · Evals · Costos y observabilidad.

Cada episodio menciona en qué nivel está y referencia el anterior/siguiente.

## CTA estándar
"<Tu CTA. Ejemplo: Sígueme aquí: estoy construyendo con IA en público y esta serie sube de nivel cada semana.>"
- La voz **nunca** dice tu @usuario: solo aparece en pantalla (`tools/script_parse.py` bloquea un `@` en la VOZ). El CTA hablado es claro y directo ("Sígueme aquí").
- Términos en inglés (ChatGPT, LLM, API, prompt, machine learning, títulos de papers) se escriben y se dicen en inglés natural, nunca deletreados en español.
