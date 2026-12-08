"""Everything the Escenai Discord says and how it's laid out. Edit here, then re-run discord_setup.py."""

from __future__ import annotations

from typing import Any

BRAND = 0x7C5CFF
CORAL = 0xFF5C7A
REPO = "https://github.com/nicobellickcr/escenai"

# ── roles (top → bottom). Rank roles are earned by activity (level bot) ─────────────────────
ROLES: list[dict[str, Any]] = [
    {"key": "fundador", "name": "👑 Fundador", "color": 0xFF5C7A, "hoist": True, "perms": "admin"},
    {"key": "mod", "name": "🛡️ Mod", "color": 0x5CC8FF, "hoist": True, "perms": "mod"},
    {"key": "contributor", "name": "🛠️ Contributor", "color": 0x3DDC97, "hoist": True},
    {"key": "guia", "name": "🧭 Guía", "color": 0x5CFFC8, "hoist": True},
    # ranks: cinema ladder, given by the level bot (Arcane) at these levels
    {"key": "productor", "name": "🏆 Productor", "color": 0xFFC85C, "hoist": True, "level": 30},
    {"key": "director", "name": "🎬 Director", "color": 0xFF8A5C, "hoist": True, "level": 15},
    {"key": "guionista", "name": "✍️ Guionista", "color": 0xC55CFF, "hoist": True, "level": 5},
    {"key": "extra", "name": "🎞️ Extra", "color": 0x9C8CFF, "hoist": False, "level": 1},
    # badge for a shared video (first post in #muestra-tu-video), given by a mod / Nick
    {"key": "creador", "name": "🌟 Creador", "color": 0xFFE8D6, "hoist": False},
    # self-assigned in onboarding (no colour, used to route help)
    {"key": "windows", "name": "🪟 Windows", "color": 0},
    {"key": "mac", "name": "🍎 Mac", "color": 0},
    {"key": "explicativos", "name": "📚 Videos explicativos", "color": 0},
    {"key": "broll", "name": "🎥 B-roll para mis videos", "color": 0},
    {"key": "aprender", "name": "🧠 Aprender IA", "color": 0},
    {"key": "avisos", "name": "🔔 Avisos de lives", "color": 0},
]

# ── channels. type: text | announce | forum | voice | stage. ro = read-only for members ─────
CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "📍 EMPIEZA AQUÍ",
        "channels": [
            {"key": "bienvenida", "name": "👋・bienvenida", "type": "text", "ro": True,
             "topic": "Empieza aquí: qué es Escenai y tus 3 primeros pasos."},
            {"key": "reglas", "name": "📜・reglas", "type": "text", "ro": True, "topic": "Lo básico para convivir."},
            {"key": "anuncios", "name": "📣・anuncios", "type": "announce", "ro": True,
             "topic": "Versiones nuevas, episodios y lives."},
            {"key": "roadmap", "name": "🗺️・roadmap", "type": "text", "ro": True, "topic": "Hacia dónde va Escenai."},
        ],
    },
    {
        "name": "🧰 INSTALACIÓN",
        "channels": [
            {"key": "instalacion", "name": "🧰・instalación", "type": "text", "ro": True,
             "topic": "La guía paso a paso. Mac y Windows. ≈ 15 min."},
            {"key": "ayuda", "name": "🆘・ayuda", "type": "forum",
             "topic": "Una pregunta = un post. Pon tu sistema, qué hiciste, qué pasó y una captura. "
                      "Nunca pegues tus claves.",
             "tags": [("Windows", "🪟"), ("Mac", "🍎"), ("Instalación", "🧰"), ("ElevenLabs", "🎙️"),
                      ("Render", "🎞️"), ("Resuelto", "✅")]},
            {"key": "faq", "name": "❓・preguntas-frecuentes", "type": "text", "ro": True,
             "topic": "Lo que más se pregunta, ya resuelto."},
        ],
    },
    {
        "name": "🎬 EL SET",
        "channels": [
            {"key": "videos", "name": "🎞️・muestra-tu-video", "type": "forum",
             "topic": "¡Tu video hecho con Escenai! Un post por video: tema, link o archivo, y qué aprendiste. "
                      "Tu primer video te da el rol 🌟 Creador.",
             "tags": [("Primer video", "🌟"), ("Explicativo", "📚"), ("B-roll", "🎥"), ("Pide feedback", "🙏")]},
            {"key": "guiones", "name": "✍️・guiones", "type": "forum",
             "topic": "Comparte tu guion y recibe feedback antes de gastar voz.",
             "tags": [("Gancho", "🪝"), ("Guion completo", "📄"), ("Idea", "💡")]},
            {"key": "general", "name": "💬・general", "type": "text", "topic": "Charla libre sobre crear con IA."},
            {"key": "logros", "name": "🏆・logros", "type": "text", "ro": True,
             "topic": "Subidas de rango y nuevos Creadores. 🎉"},
        ],
    },
    {
        "name": "🧪 LABORATORIO",
        "channels": [
            {"key": "ideas", "name": "💡・ideas", "type": "forum",
             "topic": "Propón mejoras para Escenai. Vota con 👍 las que quieres.",
             "tags": [("Nueva función", "✨"), ("Estilo visual", "🎨"), ("Voz y audio", "🔊"), ("En camino", "🚧"),
                      ("Hecho", "✅")]},
            {"key": "herramientas", "name": "🔧・herramientas-nuevas", "type": "text", "ro": True,
             "topic": "Cada semana: herramientas nuevas de video e IA que probamos."},
        ],
    },
    {
        "name": "🔊 EN VIVO",
        "channels": [
            {"key": "sala", "name": "🎙️ Sala de edición", "type": "voice"},
            {"key": "vivo", "name": "📡 En vivo con Nick", "type": "stage"},
        ],
    },
    {
        "name": "🛡️ STAFF",
        "staff": True,
        "channels": [
            {"key": "modlog", "name": "🛡️・mod-log", "type": "text"},
            {"key": "staff", "name": "🔒・staff", "type": "text"},
        ],
    },
]

# ── posts (embeds). key = where; each item is one message ─────────────────────────────────
def _e(title: str, desc: str, color: int = BRAND, **extra: Any) -> dict[str, Any]:
    return {"title": title, "description": desc, "color": color, **extra}


def posts(ch: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    """ch maps channel key → '<#id>' mention."""
    return {
        "bienvenida": [
            {"file": "brand/escenai-discord-banner.png", "embeds": []},
            {"embeds": [_e(
                "Bienvenido a Escenai 🎬",
                "Escenai convierte **tu guion** en un **video animado explicativo**, narrado con **tu propia voz**, "
                "usando Claude. Gratis y de código abierto.\n\n"
                "Aquí te ayudamos a instalarlo, a sacar tu primer video y a mejorar cada semana.",
            ), _e(
                "Tus 3 primeros pasos",
                f"**1️⃣ Instálalo** → {ch['instalacion']} (≈ 15 min, Mac o Windows)\n"
                f"**2️⃣ Haz tu primer video** → compártelo en {ch['videos']} y gana el rol **🌟 Creador**\n"
                f"**3️⃣ Sube de rango** participando: 🎞️ Extra → ✍️ Guionista → 🎬 Director → 🏆 Productor\n\n"
                f"¿Te trabaste? Abre un post en {ch['ayuda']} 🙌",
                CORAL,
            ), _e(
                "El mapa",
                f"{ch['reglas']} lo básico · {ch['anuncios']} novedades · {ch['roadmap']} hacia dónde vamos\n"
                f"{ch['instalacion']} la guía · {ch['ayuda']} dudas · {ch['faq']} respuestas rápidas\n"
                f"{ch['videos']} tus videos · {ch['guiones']} feedback de guiones · {ch['general']} charla\n"
                f"{ch['ideas']} propón mejoras · {ch['herramientas']} herramientas de la semana",
            )]},
        ],
        "reglas": [{"embeds": [_e(
            "📜 Reglas de Escenai",
            "**1. Respeto siempre.** Cero ataques, acoso o discriminación.\n"
            "**2. Nunca compartas claves.** Ni tu API key de ElevenLabs ni contraseñas, ni por mensaje privado. "
            "Si pegaste una por error, bórrala y cámbiala en ElevenLabs. (El servidor bloquea claves automáticamente.)\n"
            f"**3. Nada de spam.** Tu contenido va en {ch['videos']}.\n"
            "**4. Sin promesas de dinero.** Aquí se crea y se aprende; nada de \"ingresos garantizados\".\n"
            f"**5. Pregunta bien:** en {ch['ayuda']}, un post por duda con tu sistema, qué hiciste, qué pasó y una captura.\n"
            "**6. Tu voz, tu contenido.** Clona solo tu propia voz o una con permiso escrito.\n\n"
            "Romper las reglas = advertencia → silencio temporal → expulsión.",
        )]}],
        "instalacion": [
            {"embeds": [_e(
                "🧰 Instala Escenai (≈ 15 minutos)",
                "**Necesitas:**\n"
                "• La **app de escritorio de Claude** con plan de pago (Pro o superior) → https://claude.ai/download\n"
                "• Una cuenta de **ElevenLabs** con **tu voz clonada** (Voices → Create Voice → Instant Voice Clone, "
                "~2 min de audio limpio)\n"
                "• Un Mac, o un PC con Windows 10/11\n\n"
                "No necesitas saber programar. Claude instala todo contigo.",
            )]},
            {"embeds": [_e(
                "Paso 1 · Descarga Escenai",
                f"Entra a {REPO} → botón verde **Code → Download ZIP**.\n"
                "Descomprímelo y mueve la carpeta a **Documentos**.\n"
                "🪟 Windows: clic derecho en el ZIP → **Extraer todo**.",
            ), _e(
                "Paso 2 · (Solo Windows) Instala Git",
                "https://git-scm.com/download/win → abre el instalador → **Next** en todo.\n"
                "Claude lo usa para trabajar en Windows. En Mac no hace falta.",
            ), _e(
                "Paso 3 · Ábrelo en Claude",
                "App de Claude → pestaña **Code** → debajo del cuadro de texto elige **Local** → **Open folder…** → "
                "la carpeta de Escenai que tiene **CLAUDE.md y README.md adentro**.\n"
                "🪟 Windows: \"Extraer todo\" crea una carpeta dentro de otra (`escenai-master\\escenai-master`). "
                "**Abre la de adentro.**\n"
                "✅ Prueba: escribe `/` en el cuadro de texto. Si aparece `/empezar`, vas bien.",
            ), _e(
                "Paso 4 · Escribe /empezar",
                "Claude te guía en español en 5 pasos: **instalar → tu serie → tu estilo → tu primer guion → "
                "tu primer video**. Primero revisa qué te falta (Python, Node, ffmpeg…) y lo instala contigo.\n"
                "🍎 Mac: Homebrew te pide la contraseña del Mac (no se ve mientras escribes, es normal).\n"
                "🪟 Windows: acepta **\"¿Permitir cambios?\"** y, cuando Claude te diga, cierra y abre la app de "
                "Claude y escribe `/empezar` otra vez: sigue donde quedaste.",
            ), _e(
                "Paso 5 · Tus claves de ElevenLabs",
                "Claude te abre un archivo **.env**. Pega ahí tu **API key** "
                "(https://elevenlabs.io/app/settings/api-keys) y tu **Voice ID** "
                "(Voices → My Voices → ⋯ → Copy voice ID). Guarda y cierra.\n"
                "🔒 **Nunca las pegues en el chat ni aquí.**",
            ), _e(
                "Paso 6 · Tu primer video 🎉",
                "Claude hace un video de prueba de 30 s con tu voz. Si lo ves, ¡ya está!",
                CORAL,
            )]},
            {"embeds": [_e(
                "¿Y ahora?",
                "• **Tu serie:** escribe `/mi-serie` → tu tema, tu audiencia, lo que vendes y tu CTA. "
                "Sirve para cualquier negocio.\n"
                "• **Tu propio estilo:** escribe `/mi-estilo` → fondo (pizarra, cuaderno, neón…), tus colores, "
                "fuentes y subtítulos. Ves una muestra antes de gastar voz.\n"
                "• **Tu guion:** escribe `/guion` y Claude lo escribe contigo → `/make-video scripts/001-tu-tema.md`.\n"
                "• Mejoras nuevas: `/actualizar` (no toca tus guiones ni tus videos).\n\n"
                f"¿Error? Abre un post en {ch['ayuda']} con la etiqueta de tu sistema y una captura. "
                f"Comparte tu video en {ch['videos']} 🌟",
            )]},
        ],
        "faq": [{"embeds": [_e(
            "❓ Preguntas frecuentes",
            "**¿Cuánto cuesta?** Escenai es gratis. Pagas tu plan de Claude (Pro+) y ElevenLabs (por caracteres: "
            "un video de 2 min ≈ 2.000–2.500 caracteres).\n\n"
            "**¿Funciona en Windows?** Sí (Windows 10/11, beta). Sigue el paso 2 de la guía.\n\n"
            "**¿Necesito saber programar?** No. Claude hace la parte técnica; tú escribes y apruebas.\n\n"
            "**¿Puedo usar otra voz?** Solo la tuya o una con permiso escrito.\n\n"
            "**Claude no encuentra un programa que acabo de instalar (Windows).** Cierra y vuelve a abrir la app "
            "de Claude.\n\n"
            "**¿Sirve para mi tema o negocio?** Sí: ventas, fitness, finanzas, cocina, tu comunidad… "
            "Escribe `/mi-serie` y Claude arma tu serie con tu oferta y tu CTA. Videos de 30 s a 2,5 min.\n\n"
            "**¿Mis videos se verán iguales a los de Nick?** No. Escribe `/mi-estilo` y elige tu fondo, colores, "
            "fuentes y subtítulos. Todo queda en `series/estilo.yaml`.\n\n"
            "**Dice \"/empezar no es un comando aquí\".** Abriste la carpeta equivocada. Abre una sesión nueva en "
            "la pestaña Code → **Open folder…** → la carpeta que tiene `CLAUDE.md` y `README.md` adentro (en Windows "
            "suele ser `escenai-master\\escenai-master`, la de adentro).\n\n"
            "**¿Cómo actualizo?** Escribe `/actualizar` en Claude.\n\n"
            "**¿Dónde se guarda mi video?** `output/<tu-episodio>/final_v1.mp4`.",
        )]}],
        "roadmap": [{"embeds": [_e(
            "🗺️ Hacia dónde va Escenai",
            "**Hoy · v0:** guion → video animado con tu voz, dentro de Claude.\n"
            "**Próximo:** modo *B-roll*: subes tu video hablando a cámara y Escenai crea las animaciones a partir "
            "de lo que dices.\n"
            "**Después · app:** Escenai en tu celular o computador, sin instalar nada.\n\n"
            f"Tus ideas deciden el orden → {ch['ideas']}",
        )]}],
        "anuncios": [{"embeds": [_e(
            "🎬 ¡Escenai está abierto!",
            f"Bienvenidos al servidor. Empieza en {ch['bienvenida']} y sigue {ch['instalacion']}.\n"
            f"Comparte tu primer video en {ch['videos']}: los mejores aparecen en mis historias. 🌟",
            CORAL,
        )]}],
        "herramientas": [{"embeds": [_e(
            "🔧 Herramientas de la semana",
            "Cada semana probamos herramientas nuevas de video e IA y te contamos cuáles valen la pena.\n"
            f"¿Quieres alguna dentro de Escenai? Propónla en {ch['ideas']}.",
        )]}],
        "logros": [{"embeds": [_e(
            "🏆 Rangos de Escenai",
            "Sube de rango participando: preguntando, ayudando y compartiendo.\n\n"
            "🎞️ **Extra** · nivel 1\n✍️ **Guionista** · nivel 5\n🎬 **Director** · nivel 15\n🏆 **Productor** · nivel 30\n\n"
            "**Insignias especiales**\n🌟 **Creador** · compartiste tu primer video\n"
            "🧭 **Guía** · ayudas a otros en el canal de ayuda\n🛠️ **Contributor** · mejoraste el código en GitHub\n\n"
            "Escribe `/rank` para ver tu nivel.",
            CORAL,
        )]}],
    }


WELCOME_SCREEN = {
    "description": "Tu guion → video animado, con tu voz. Instálalo y comparte tu primer video.",
    "channels": [("instalacion", "Instala Escenai paso a paso", "🧰"), ("videos", "Comparte tu primer video", "🎞️"),
                 ("ayuda", "¿Te trabaste? Pregunta aquí", "🆘"), ("general", "Conoce a la comunidad", "💬")],
}

ONBOARDING_PROMPTS: list[dict[str, Any]] = [
    {"title": "¿Qué quieres crear?", "single": False, "options": [
        ("Videos explicativos", "Guion → video animado con tu voz", "📚", "explicativos"),
        ("B-roll para mis videos", "Animaciones para tus videos hablando a cámara", "🎥", "broll"),
        ("Solo aprender IA", "Mirar, aprender y preguntar", "🧠", "aprender"),
    ]},
    {"title": "¿Qué computador usas?", "single": True, "options": [
        ("Windows", "Windows 10 u 11", "🪟", "windows"),
        ("Mac", "macOS", "🍎", "mac"),
    ]},
    {"title": "¿Te avisamos cuando haya live?", "single": True, "options": [
        ("Sí, avísame", "Te mencionamos en los lives y estrenos", "🔔", "avisos"),
        ("No por ahora", "Solo anuncios generales", "🙂", None),
    ]},
]
DEFAULT_CHANNELS = ["bienvenida", "reglas", "anuncios", "instalacion", "ayuda", "faq", "videos", "guiones",
                    "general", "ideas", "logros"]

AUTOMOD: list[dict[str, Any]] = [
    {"name": "🔒 Bloquear claves de API", "trigger_type": 1,
     "trigger_metadata": {"regex_patterns": [r"sk_[a-f0-9]{32,}", r"(?i)xi-api-key", r"sk-ant-[A-Za-z0-9_\-]{20,}",
                                             r"ghp_[A-Za-z0-9]{30,}"]},
     "message": "🔒 Ese mensaje parecía tener una clave secreta y lo bloqueamos. Si la pegaste, cámbiala ya."},
    {"name": "🚫 Spam", "trigger_type": 3, "trigger_metadata": {}, "message": None},
    {"name": "📣 Menciones masivas", "trigger_type": 5, "trigger_metadata": {"mention_total_limit": 5,
                                                                         "mention_raid_protection_enabled": True},
     "message": "Demasiadas menciones en un mensaje."},
    {"name": "🧼 Lenguaje", "trigger_type": 4, "trigger_metadata": {"presets": [1, 2, 3]},
     "message": "Ese mensaje no va con las reglas del servidor."},
]
