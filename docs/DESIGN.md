# UI/UX Design Specification

## 1. Visual Identity & Theme
- **Aesthetic:** Cyberpunk / Tactical Command Center HUD (Dark Mode Only).
- **Color Palette:**
  - Background Primary: `#090D16` (Deep Obsidian)
  - Surface / Card Glass: `rgba(17, 24, 39, 0.75)` with `backdrop-filter: blur(12px)` and `1px solid rgba(255, 255, 255, 0.08)`
  - Accent Primary (IDLE / Ready): `#3B82F6` (Electric Blue)
  - Accent Listening: `#EF4444` (Crimson Pulse)
  - Accent Thinking: `#F59E0B` (Amber Spin)
  - Accent Speaking: `#10B981` (Emerald Wave)
  - Text Primary: `#F9FAFB`, Text Muted: `#9CA3AF`
- **Typography:** `Inter` or `Plus Jakarta Sans` for UI; `JetBrains Mono` for system telemetry, tool execution logs, and code snippets.

## 2. Layout Architecture (Single-Screen Non-Scrolling Viewport `100vh`)
- **Left Panel (25% width - `SystemHUD`):**
  - Live connection badge (`WS: CONNECTED` / `DISCONNECTED`).
  - Active Reminders list with countdown timers.
  - Quick-trigger OS buttons (Mute, Lock PC, Screenshot) for silent manual fallback.
- **Center Stage (50% width - `VoiceOrb` & `ChatFeed`):**
  - Top half: Animated SVG/Canvas `VoiceOrb` that changes color and pulse frequency based on assistant state (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`).
  - Bottom half: Scrollable `ChatFeed` displaying user commands, Kairo responses, and inline badges showing executed OS tools.
  - Bottom dock: Text input bar + Microphone toggle button (`Ctrl+Space`).
- **Right Panel (25% width - `FileDropzone`):**
  - Drag-and-drop zone for PDFs, DOCX, images, and code files.
  - Displays active loaded file name, token/character count, and a "Clear Context" button.