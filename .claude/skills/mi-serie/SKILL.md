---
name: mi-serie
description: Set up the creator's own series — topic, audience, what they sell, CTA, tone, content plan and episode length — in series/BIBLE.md and series/serie.yaml. Use when the person types /mi-serie, says "quiero hacer videos de mi tema/negocio", "cambia mi CTA", "mi serie es sobre…", or after /instalar.
---

# /mi-serie — your topic, your business, your voice

Speak Spanish (tú), direct and warm. Escenai works for ANY topic and business (sales, fitness, finance, cooking, a SaaS, a coaching community…). Never steer them toward AI content or anyone else's series. Examples in `series/ejemplos/` are for inspiration only.

## 1. Interview (one message, numbered, they can answer briefly)
1. ¿De qué hablas y a quién? (tema + audiencia en una frase cada uno)
2. ¿Qué vendes u ofreces? (producto, servicio, comunidad… o "nada, solo contenido")
3. ¿Qué quieres que haga la gente al final de cada video? (seguirte, comentar una palabra clave, entrar a un link en tu bio…) y tu @usuario.
4. ¿Cómo hablas? (ej.: coach directo, profe paciente, amigo que cuenta el secreto) · ¿tú o usted? · ¿de qué país es tu audiencia?
5. ¿Duración? corto (≈ 30–45 s) · medio (≈ 60–90 s) · largo (≈ 2–2,5 min). Recommend: medio for selling a service, largo for teaching series, corto for daily posting.
6. ¿Algo que nunca digas o muestres? (clientes reales, cifras de ingresos, temas sensibles)
If they already have content (a website, Instagram bio, sales page text), ask them to paste it: use it.

## 2. Propose
In one message: the series name (2–3 options), a one-line promise, the content plan (by `estructura`: 3–5 **pilares** that rotate is usually best for businesses; **niveles** for courses; **libre** otherwise) with 3 topics each, 2–3 recurring visual devices (their "sello"), and the CTA spoken + on screen. Ask for changes; iterate.

## 3. Write
- `series/serie.yaml`: fill every field (keep the comment header). The spoken CTA never contains the @handle (the checker blocks it).
- `series/BIBLE.md`: replace every `<…>` with their content, keep the section structure. Include their hard rules. Delete the "Ejemplo" hints once filled.
- `.venv/bin/python -m tools.serie check` (Windows: `.venv/Scripts/python.exe`) and show the targets (words, seconds).
- No income promises, ever: if their CTA or topics promise money, rewrite toward skills/results-without-numbers and tell them why in one line (platforms demote it, and it erodes trust).

## 4. Next
"¡Tu serie está lista! 🎉 ¿Seguimos con tu estilo (paso 3: fondo, colores, fuentes)?" → on yes, follow `.claude/skills/mi-estilo/SKILL.md` inline.
