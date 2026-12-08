# Escenai — Discord blueprint

Server name: **Escenai** · Language: Spanish (LATAM, tú) · Community server ON.

## Roles
| Role | Who | Can |
|---|---|---|
| Fundador | Nick | admin |
| Mod | trusted helpers (later) | manage messages, timeout |
| Creador | posted a video made with Escenai in #muestra-tu-video | colour + shows in member list |
| Contributor | merged a PR on GitHub | colour |
| @everyone | everyone | read + write in community channels; read-only in START HERE |

## Channels
**📍 EMPIEZA AQUÍ** (read-only)
- #bienvenida: welcome + 3 steps
- #reglas
- #anuncios: new versions, new episodes, lives
- #roadmap: where Escenai is going (app)

**🛠️ INSTALACIÓN**
- #instalación (read-only, the guide below, pinned)
- #ayuda-errores
- #preguntas-frecuentes (read-only, grows from #ayuda-errores)

**🎬 CREAR**
- #muestra-tu-video
- #guiones (share scripts, get feedback)
- #feedback

**🧪 PROYECTO**
- #ideas-features
- #herramientas-nuevas (weekly research post)

**🔊 VOZ**
- Office hours (voice/stage)

## Onboarding questions
1. ¿Qué quieres crear? Videos explicativos · B-roll para mis videos hablando · Solo aprender IA
2. ¿Cuánta experiencia tienes con Claude? Nada · Lo uso en el chat · Ya uso Claude Code
3. ¿Ya tienes tu voz clonada en ElevenLabs? Sí · No · ¿Qué es eso?

---

## #bienvenida
**Bienvenido a Escenai 🎬**
Escenai convierte tu guion en un video animado explicativo, narrado con **tu propia voz**, usando Claude.
Es gratis y de código abierto. Aquí te ayudamos a instalarlo y a sacar tu primer video.

**Tus 3 primeros pasos**
1️⃣ Lee #reglas (1 minuto).
2️⃣ Sigue la guía en #instalación (≈ 15 min).
3️⃣ Comparte tu primer video en #muestra-tu-video y gana el rol **Creador**.

¿Te trabas? Escribe en #ayuda-errores con una captura. 🙌

## #reglas
1. **Respeto siempre.** Cero ataques, acoso o discriminación.
2. **Nunca compartas claves.** Ni tu API key de ElevenLabs ni ninguna contraseña, ni por mensaje privado. Si la pegaste por error, bórrala y cámbiala en ElevenLabs.
3. **Nada de spam ni autopromoción** fuera de #muestra-tu-video.
4. **Sin promesas de dinero.** Aquí hablamos de crear y aprender, no de "ingresos garantizados".
5. **Pregunta bien:** qué intentaste, qué esperabas, qué pasó, captura del error.
6. **Tu voz, tu contenido.** Solo clona tu propia voz o una con permiso.
Romper las reglas = advertencia → timeout → expulsión.

## #instalación (pinned)
**Cómo instalar Escenai (≈ 15 minutos) · Mac y Windows**

**Necesitas**
• La **app de escritorio de Claude** con plan de pago (Pro o superior) → claude.ai/download
• Una cuenta de **ElevenLabs** con tu voz clonada (Instant Voice Clone, ~2 min de audio limpio)

**Pasos**
1️⃣ Descarga Escenai: GitHub → botón verde **Code → Download ZIP** → descomprímelo y mueve la carpeta a **Documentos**.
🔗 https://github.com/nicobellickcr/escenai
2️⃣ Abre la app de Claude (Windows: instálala desde claude.ai/download) → pestaña **Code** → debajo del cuadro de texto elige **Local** → **Open folder…** → la carpeta de Escenai que tiene **CLAUDE.md y README.md adentro** (en Windows suele ser `escenai-master\escenai-master`: abre la de adentro).
3️⃣ Escribe **/instalar** y sigue a Claude. Te revisa qué falta y lo instala contigo, paso por paso.
   🍎 Mac: Homebrew te pide la contraseña de tu Mac (no se ve mientras escribes, es normal).
   🪟 Windows: acepta los avisos de "¿Permitir que esta app haga cambios?" y, cuando Claude te diga, cierra y vuelve a abrir la app de Claude.
4️⃣ Tus claves de ElevenLabs van en el archivo **.env** que Claude te abre. **Nunca las pegues en el chat ni aquí.**
5️⃣ Claude termina con un video de prueba de 30 segundos con tu voz. 🎉

**Después**
• Llena tu "biblia de serie" (tu tema y tu tono): pídele a Claude *"ayúdame a llenar mi biblia de serie"*.
• Escribe tu guion y ejecuta **/make-video scripts/001-tu-tema.md**.
• Para recibir mejoras: **/actualizar** (no toca tus guiones ni tus videos).

¿Error? Pega en #ayuda-errores lo que muestra Claude y una captura. 💬

## #herramientas-nuevas (weekly template)
**🧪 Herramientas de la semana — {fecha}**
• {herramienta}: {qué hace en una línea} → {por qué importa para tus videos}
(×3)
¿Quieres que alguna llegue a Escenai? Vota con 👍 en #ideas-features.
