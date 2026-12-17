---
id: "000"
slug: plantilla
titulo: "¿Qué es un token?"
nivel: 1
episodio_anterior: ""
episodio_siguiente: "La ventana de contexto"
duracion_objetivo: "0:30"
# hook_pattern: mito     # opcional (docs/ganchos.md): antes_despues | paradoja | que_pasa_cuando | tu_problema | mito | secreto_a_la_vista | reto | escala
# modo: cine             # opcional: solo si este guion va en cine y tu serie no (series/estilo.yaml). Sin modo = el de tu serie
---

<!-- Mini guion de prueba (smoke test). Un episodio real tiene 18–26 escenas y 300–380 palabras.
     Campos por escena: VOZ (obligatorio), VISUAL (obligatorio), PANTALLA (opcional, ≤ 6 palabras).
     En modo cine (docs/cine.md) la VOZ tiene máximo 16 palabras y se agregan:
       TOMA (en cada escena; qué tipo de plano es: broll | 3d | anim | personaje | mix)
       LOOP (solo en la última escena; cómo empalma con la escena 1). -->

## Escena 1 — Gancho
VOZ: La IA no lee palabras. Lee pedacitos de palabras, y eso cambia todo.
VISUAL: La frase "La IA no lee palabras" aparece y se rompe en bloques de colores que se separan.
PANTALLA: No lee palabras

## Escena 2 — La idea en simple
VOZ: Esos pedacitos se llaman tokens. Son como las fichas de Lego con las que arma todo lo que entiende.
VISUAL: Bloques tipo Lego etiquetados "to", "ken", "s" encajan formando la palabra "tokens".
PANTALLA: Tokens = fichas

## Escena 3 — Por dentro
VOZ: Cada token se convierte en un número. Para el modelo, tu mensaje es una fila de números.
VISUAL: Cada bloque se voltea y muestra un número; la frase entera queda como una fila de números brillando.

## Escena 4 — Cierre
VOZ: Por eso la IA cobra y piensa en tokens. En el próximo nivel: la ventana de contexto.
VISUAL: La fila de números entra en una ventana rectangular que se llena; aparece el título del próximo episodio.
PANTALLA: Próximo: contexto
