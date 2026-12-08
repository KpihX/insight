"""Build cinema-grade dark deep-tech demo video for Sapient-AI.

Features:
- 1920x1080 @ 30fps H.264 (CRF 18, +faststart) + AAC 192k 48kHz stereo
- Dark deep-tech Pillow title & closing slides (#0B1120 / #0F172A + cyan/teal/amber accents)
- Sleek 44px dark chapter banner bar on every clip
- Intelligent dead-time trimming across all 4 live captures (0.mp4 -> 3.mp4)
- Dark-theme 5-screen platform UI showcase (Home, Inbox, To-do, Calendar, Settings)
- Pixel-accurate boxblur over all sensitive PII (Bitwarden autofill, Google account emails,
  WhatsApp call history & phone banner, Outlook personal inbox list & email address)
- Glowing highlight callout rectangles on Google Calendar & Sapient-AI Calendar arrivals
- Crisp French voiceover generated with edge-tts (fr-FR-HenriNeural)
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

REPO_DEMO = Path("/home/kpihx/Labs/Pro/IPAI_HI-Paris/sapient-ai/demo")
BUILD_DIR = Path("/var/tmp/sapient_demo_final/build")
UI_DIR = Path("/var/tmp/sapient_demo_final/ui_screens")
QA_DIR = Path("/var/tmp/sapient_demo_final/qa_frames")
for d in (REPO_DEMO, BUILD_DIR, QA_DIR):
    d.mkdir(parents=True, exist_ok=True)

V0 = "/home/kpihx/Videos/BigShot/0.mp4"
V1 = "/home/kpihx/Videos/BigShot/1.mp4"
V2 = "/home/kpihx/Videos/BigShot/2.mp4"
V3 = "/home/kpihx/Videos/BigShot/3.mp4"

FINAL = REPO_DEMO / "sapient-ai-demo.mp4"
FINAL_COPY = Path("/home/kpihx/Videos/sapient-ai-demo.mp4")

VOICE = "fr-FR-HenriNeural"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Dark deep-tech palette
BG_DARK = "#0B1120"
CARD_DARK = "#111C30"
BORDER_DARK = "#1E293B"
TEXT_MAIN = "#F8FAFC"
TEXT_SUB = "#94A3B8"
ACCENT_CYAN = "#22D3EE"
ACCENT_TEAL = "#10B981"
ACCENT_AMBER = "#F59E0B"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def get_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def make_tts(text: str, out_mp3: Path, rate: str = "+7%") -> float:
    run(
        [
            "edge-tts",
            "--voice",
            VOICE,
            f"--rate={rate}",
            "--text",
            text,
            "--write-media",
            str(out_mp3),
        ]
    )
    return get_duration(out_mp3)


def make_title_slide(out_png: Path) -> None:
    img = Image.new("RGB", (1920, 1080), BG_DARK)
    d = ImageDraw.Draw(img)
    f_tag = ImageFont.truetype(FONT_BOLD, 24)
    f_h1 = ImageFont.truetype(FONT_BOLD, 70)
    f_sub = ImageFont.truetype(FONT_REG, 30)
    f_kpi_v = ImageFont.truetype(FONT_BOLD, 34)
    f_kpi_l = ImageFont.truetype(FONT_REG, 21)
    f_foot = ImageFont.truetype(FONT_REG, 22)

    # Top glowing gradient-like accent bar
    d.rectangle([0, 0, 1920, 8], fill=ACCENT_CYAN)
    d.rectangle([0, 8, 640, 12], fill=ACCENT_TEAL)

    # Subtle grid lines for deep-tech feel
    for gx in range(120, 1920, 180):
        d.line([(gx, 12), (gx, 1080)], fill="#0F1A2E", width=1)
    for gy in range(120, 1080, 180):
        d.line([(0, gy), (1920, gy)], fill="#0F1A2E", width=1)

    d.text((120, 130), "SAPIENT-AI  ·  ORCHESTRATION SCOLAIRE TEMPS RÉEL", fill=ACCENT_CYAN, font=f_tag)
    d.text((120, 200), "Unifier WhatsApp, Gmail et Agenda", fill=TEXT_MAIN, font=f_h1)
    d.text((120, 288), "avec validation Human-in-the-Loop", fill=ACCENT_TEAL, font=f_h1)
    d.text(
        (120, 405),
        "Pipeline n8n 11 nœuds · Classification NVIDIA NIM · Multi-tenant JWT · Google Workspace OAuth2",
        fill=TEXT_SUB,
        font=f_sub,
    )

    cards = [
        ("WhatsApp + Mail", "Ingestion temps réel\npar compte utilisateur", ACCENT_TEAL),
        ("n8n 11 nœuds", "Orchestration visuelle\n< 300 ms / événement", ACCENT_CYAN),
        ("HITL Agenda", "Validation 1 clic avant\nécriture Google Calendar", ACCENT_AMBER),
        ("100 % Déployé", "Zéro vector DB · MongoDB\nDocker + Traefik + CI/CD", ACCENT_CYAN),
    ]
    x0, y0, cw, ch, gap = 120, 540, 395, 235, 33
    for i, (val, lbl, accent) in enumerate(cards):
        cx = x0 + i * (cw + gap)
        d.rounded_rectangle([cx, y0, cx + cw, y0 + ch], radius=18, fill=CARD_DARK, outline=BORDER_DARK, width=2)
        d.rectangle([cx + 28, y0 + 28, cx + 100, y0 + 34], fill=accent)
        d.text((cx + 28, y0 + 58), val, fill=TEXT_MAIN, font=f_kpi_v)
        d.multiline_text((cx + 28, y0 + 130), lbl, fill=TEXT_SUB, font=f_kpi_l, spacing=8)

    d.line([(120, 945), (1800, 945)], fill=BORDER_DARK, width=2)
    d.text(
        (120, 975),
        "sapient-ai.kpihx-labs.com   ·   n8n.kpihx-labs.com   ·   github.com/KpihX/sapient-ai",
        fill=TEXT_SUB,
        font=f_foot,
    )
    img.save(out_png)


def make_closing_slide(out_png: Path) -> None:
    img = Image.new("RGB", (1920, 1080), BG_DARK)
    d = ImageDraw.Draw(img)
    f_tag = ImageFont.truetype(FONT_BOLD, 24)
    f_h1 = ImageFont.truetype(FONT_BOLD, 58)
    f_sub = ImageFont.truetype(FONT_REG, 27)
    f_ch = ImageFont.truetype(FONT_BOLD, 26)
    f_cb = ImageFont.truetype(FONT_REG, 19)
    f_foot = ImageFont.truetype(FONT_BOLD, 25)

    d.rectangle([0, 0, 1920, 8], fill=ACCENT_TEAL)
    for gx in range(120, 1920, 180):
        d.line([(gx, 8), (gx, 1080)], fill="#0F1A2E", width=1)

    d.text((120, 100), "ARCHITECTURE & PRODUCTION", fill=ACCENT_CYAN, font=f_tag)
    d.text((120, 155), "De la messagerie fragmentée à l'agenda fiable", fill=TEXT_MAIN, font=f_h1)
    d.text(
        (120, 235),
        "Une architecture data & automatisation sobre, testable et prête à passer à l'échelle",
        fill=TEXT_SUB,
        font=f_sub,
    )

    cols = [
        (
            "Pipeline & IA pragmatique",
            "• Orchestration sur n8n (11 nœuds)\n"
            "• Classification NVIDIA NIM + fallback FR/EN\n"
            "• Extraction structurée date, créneau, salle\n"
            "• Zéro vector DB : MongoDB uniquement",
            ACCENT_CYAN,
        ),
        (
            "Multi-tenant & Gouvernance",
            "• Auth JWT + RBAC (Admin/Teacher/Student)\n"
            "• Session WhatsApp isolée par compte\n"
            "• Google Gmail & Calendar bidirectionnel\n"
            "• Validation HITL avant écriture agenda",
            ACCENT_TEAL,
        ),
        (
            "Fiabilité & Déploiement",
            "• 59 tests pytest + contrôle TypeScript\n"
            "• Pipeline GitLab CI/CD → Docker + Traefik\n"
            "• Sync temps réel (polling 4 s / 12 s)\n"
            "• Interface dark & light haute lisibilité",
            ACCENT_AMBER,
        ),
    ]
    x0, y0, cw, ch, gap = 120, 330, 530, 455, 45
    for i, (title, body, accent) in enumerate(cols):
        cx = x0 + i * (cw + gap)
        d.rounded_rectangle([cx, y0, cx + cw, y0 + ch], radius=20, fill=CARD_DARK, outline=BORDER_DARK, width=2)
        d.rectangle([cx + 28, y0 + 28, cx + cw - 28, y0 + 33], fill=accent)
        d.text((cx + 32, y0 + 54), title, fill=accent, font=f_ch)
        d.multiline_text((cx + 32, y0 + 122), body, fill=TEXT_MAIN, font=f_cb, spacing=20)

    d.rounded_rectangle([120, 855, 1800, 960], radius=16, fill="#0F172A", outline=ACCENT_CYAN, width=2)
    d.text(
        (165, 892),
        "Live : https://sapient-ai.kpihx-labs.com    ·    Code : https://github.com/KpihX/sapient-ai",
        fill=TEXT_MAIN,
        font=f_foot,
    )
    img.save(out_png)


def render_still_clip(png: Path, text: str, out_mp4: Path, pad_tail: float = 0.5) -> Path:
    tts_mp3 = out_mp4.with_suffix(".mp3")
    dur = make_tts(text, tts_mp3) + pad_tail
    run(
        [
            "ffmpeg", "-y",
            "-loop", "1", "-i", str(png),
            "-i", str(tts_mp3),
            "-t", f"{dur:.2f}",
            "-vf", "fps=30,format=yuv420p",
            "-af", f"apad=whole_dur={dur:.2f}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            str(out_mp4),
        ]
    )
    print(f"Built still {out_mp4.name}: {dur:.2f}s")
    return out_mp4


def render_ui_showcase(out_mp4: Path) -> Path:
    """Build a crisp narrated dark-theme showcase of the 5 Sapient-AI views."""
    text = (
        "Avant les tests en direct, voici un apercu de l'interface en theme sombre : "
        "le tableau de bord avec l'indice de charge et l'agenda du jour, "
        "la boite de reception unifiee avec brouillon de reponse IA, "
        "la gestion des taches priorisees, "
        "le calendrier multi-couches, "
        "et les parametres isoles par utilisateur pour WhatsApp et Google Workspace."
    )
    tts_mp3 = out_mp4.with_suffix(".mp3")
    total_dur = make_tts(text, tts_mp3) + 0.6

    screens = [
        ("01_home.png", "02 · INTERFACE SAPIENT-AI — Tableau de bord & Indice de charge"),
        ("02_inbox.png", "02 · INTERFACE SAPIENT-AI — Boite de reception unifiee & Brouillon IA"),
        ("03_tasks.png", "02 · INTERFACE SAPIENT-AI — Taches priorisees par urgence"),
        ("04_calendar.png", "02 · INTERFACE SAPIENT-AI — Emploi du temps & Overlays Google Calendar"),
        ("05_settings.png", "02 · INTERFACE SAPIENT-AI — Parametres multi-tenant (WhatsApp + Google)"),
    ]
    per_slide = total_dur / len(screens)
    f_banner = ImageFont.truetype(FONT_BOLD, 20)
    slide_mp4s: list[Path] = []
    for idx, (fname, banner) in enumerate(screens):
        src_img = Image.open(UI_DIR / fname).convert("RGB")
        # Fit into 1920x1036 below 44px dark header bar
        canvas = Image.new("RGB", (1920, 1080), BG_DARK)
        src_img.thumbnail((1920, 1036), Image.Resampling.LANCZOS)
        ox = (1920 - src_img.width) // 2
        oy = 44 + (1036 - src_img.height) // 2
        canvas.paste(src_img, (ox, oy))
        d = ImageDraw.Draw(canvas)
        d.rectangle([0, 0, 1920, 44], fill="#0F172A")
        d.rectangle([0, 42, 1920, 44], fill=ACCENT_CYAN)
        d.text((28, 11), banner, fill=TEXT_MAIN, font=f_banner)
        frame_png = BUILD_DIR / f"ui_frame_{idx}.png"
        canvas.save(frame_png)

        part_mp4 = BUILD_DIR / f"ui_part_{idx}.mp4"
        run(
            [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(frame_png),
                "-t", f"{per_slide:.3f}",
                "-vf", "fps=30,format=yuv420p",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-an", str(part_mp4),
            ]
        )
        slide_mp4s.append(part_mp4)

    lst = BUILD_DIR / "ui_list.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in slide_mp4s) + "\n", encoding="utf-8")
    raw_vid = BUILD_DIR / "ui_raw.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw_vid)])
    run(
        [
            "ffmpeg", "-y",
            "-i", str(raw_vid),
            "-i", str(tts_mp3),
            "-af", f"apad=whole_dur={total_dur:.2f}",
            "-t", f"{total_dur:.2f}",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            str(out_mp4),
        ]
    )
    print(f"Built UI showcase {out_mp4.name}: {total_dur:.2f}s")
    return out_mp4


def build_blur_and_boxes_fc(
    base_label: str,
    blurs: list[tuple[int, int, int, int, float, float, int]],
    highlights: list[tuple[int, int, int, int, str, float, float]],
) -> tuple[str, str]:
    """Build ffmpeg filter chain for timed PII boxblurs + glowing callout boxes on 2560x1510."""
    parts: list[str] = []
    cur = base_label
    for idx, (x, y, w, h, t0, t1, radius) in enumerate(blurs):
        m_in, b_in, b_out, nxt = f"m{idx}", f"b{idx}", f"bo{idx}", f"ov{idx}"
        lr = min(radius, max(2, min(w, h) // 2 - 1))
        cr = min(radius, max(2, min(w, h) // 4 - 1))
        parts.append(f"[{cur}]split=2[{m_in}][{b_in}]")
        parts.append(f"[{b_in}]crop={w}:{h}:{x}:{y},boxblur={lr}:2:{cr}:2[{b_out}]")
        enable = f":enable='between(t,{t0:.2f},{t1:.2f})'" if t1 > 0 else ""
        parts.append(f"[{m_in}][{b_out}]overlay={x}:{y}{enable}[{nxt}]")
        cur = nxt

    for idx, (x, y, w, h, color, t0, t1) in enumerate(highlights):
        nxt = f"hl{idx}"
        enable = f":enable='between(t,{t0:.2f},{t1:.2f})'" if t1 > 0 else ""
        # Double-stroke glow effect: outer soft box + crisp inner border
        parts.append(
            f"[{cur}]drawbox=x={x-4}:y={y-4}:w={w+8}:h={h+8}:color={color}@0.35:t=10{enable},"
            f"drawbox=x={x}:y={y}:w={w}:h={h}:color={color}@0.95:t=5{enable}[{nxt}]"
        )
        cur = nxt

    return ";".join(parts), cur


def render_multi_segment_clip(
    clip_id: str,
    src: str,
    ranges: list[tuple[float, float]],
    banner: str,
    tts_text: str,
    blurs: list[tuple[int, int, int, int, float, float, int]] | None = None,
    highlights: list[tuple[int, int, int, int, str, float, float]] | None = None,
    accent_color: str = ACCENT_CYAN,
    max_speed: float = 1.9,
) -> Path:
    """Cut dead time by concatenating clean sub-ranges from src, apply blurs/highlights, and narrate."""
    blurs = blurs or []
    highlights = highlights or []
    out_mp4 = BUILD_DIR / f"{clip_id}.mp4"
    tts_mp3 = BUILD_DIR / f"{clip_id}.mp3"
    tts_dur = make_tts(tts_text, tts_mp3)
    target_dur = tts_dur + 0.45

    # First extract & concat the chosen clean sub-ranges from src (keeping 2560x1510 cropped)
    sub_files: list[Path] = []
    total_src_dur = 0.0
    for i, (s, e) in enumerate(ranges):
        sub = BUILD_DIR / f"{clip_id}_sub{i}.mp4"
        run(
            [
                "ffmpeg", "-y",
                "-ss", f"{s:.2f}", "-to", f"{e:.2f}",
                "-i", src,
                "-vf", "crop=2560:1510:0:90,fps=30",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14",
                "-an", str(sub),
            ]
        )
        sub_files.append(sub)
        total_src_dur += (e - s)

    if len(sub_files) == 1:
        stitched = sub_files[0]
    else:
        stitched = BUILD_DIR / f"{clip_id}_stitched.mp4"
        lst = BUILD_DIR / f"{clip_id}_subs.txt"
        lst.write_text("\n".join(f"file '{p}'" for p in sub_files) + "\n", encoding="utf-8")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(stitched)])

    # Compute gentle speed adjustment so video matches narration cleanly (never frantic, never frozen)
    speed = max(0.85, min(max_speed, total_src_dur / target_dur))
    final_dur = max(target_dur, total_src_dur / speed)
    pts_factor = 1.0 / speed

    fc_parts: list[str] = []
    cur = "0:v"
    if blurs or highlights:
        # Wrap [0:v] as [c0]
        fc_parts.append("[0:v]null[c0]")
        bh_fc, cur = build_blur_and_boxes_fc("c0", blurs, highlights)
        fc_parts.append(bh_fc)
    else:
        fc_parts.append("[0:v]null[c0]")
        cur = "c0"

    banner_file = BUILD_DIR / f"{clip_id}_banner.txt"
    banner_file.write_text(banner, encoding="utf-8")
    tail = (
        f"[{cur}]setpts={pts_factor:.5f}*PTS,"
        f"scale=1920:1036:force_original_aspect_ratio=decrease,"
        f"pad=1920:1080:(ow-iw)/2:44+(1036-ih)/2:{BG_DARK},"
        f"drawbox=x=0:y=0:w=1920:h=44:color=#0F172A@1:t=fill,"
        f"drawbox=x=0:y=42:w=1920:h=2:color={accent_color}@1:t=fill,"
        f"drawtext=fontfile={FONT_BOLD}:textfile={banner_file}:x=28:y=12:fontsize=20:fontcolor={TEXT_MAIN},"
        f"fps=30,format=yuv420p[vout]"
    )
    fc_parts.append(tail)
    fc = ";".join(fc_parts)

    run(
        [
            "ffmpeg", "-y",
            "-i", str(stitched),
            "-i", str(tts_mp3),
            "-filter_complex", fc + f";[1:a]apad=whole_dur={final_dur:.2f}[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{final_dur:.2f}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            str(out_mp4),
        ]
    )
    print(f"Built {clip_id}: dur={get_duration(out_mp4):.2f}s (src={total_src_dur:.1f}s, speed={speed:.2f}x)")
    return out_mp4


def main() -> None:
    segs: list[Path] = []

    # 00. Title slide (dark deep-tech)
    title_png = BUILD_DIR / "00_title.png"
    make_title_slide(title_png)
    segs.append(
        render_still_clip(
            title_png,
            "Voici Sapient-AI, une plateforme d'orchestration des communications scolaires en temps reel. "
            "Elle unifie WhatsApp, Gmail et Google Calendar autour d'un pipeline n8n, "
            "avec validation humaine avant toute ecriture dans l'emploi du temps.",
            BUILD_DIR / "00_title.mp4",
        )
    )

    # 01a. Auth student1 (0.mp4 0.0 -> 15.2s) — blur Bitwarden autofill dropdown (1.0 -> 6.0s)
    segs.append(
        render_multi_segment_clip(
            "01a_auth",
            V0,
            [(0.0, 15.2)],
            "01 · ONBOARDING MULTI-TENANT — Connexion JWT (student1)",
            "Chaque utilisateur dispose de son propre espace isole par authentification JWT. "
            "Nous nous connectons ici avec le compte etudiant student1.",
            blurs=[(710, 810, 395, 455, 1.0, 6.2, 28)],
            accent_color=ACCENT_CYAN,
        )
    )

    # 01b. WhatsApp QR Pairing (0.mp4 19.5..25.5 + 27.8..40.5, skips brief black camera frame)
    segs.append(
        render_multi_segment_clip(
            "01b_whatsapp_qr",
            V0,
            [(19.5, 25.5), (27.8, 40.5)],
            "01 · ONBOARDING — Appairage WhatsApp Baileys par QR code",
            "Dans ses parametres, l'utilisateur genere son propre QR code WhatsApp, "
            "le scanne depuis son telephone et connecte sa session privee en quelques secondes.",
            accent_color=ACCENT_TEAL,
        )
    )

    # 01c. Google Workspace OAuth2 (0.mp4 40.8..46.5 + 50.0..58.5, blurs account emails)
    segs.append(
        render_multi_segment_clip(
            "01c_google_oauth",
            V0,
            [(40.8, 46.5), (50.0, 58.5)],
            "01 · ONBOARDING — Connexion Google Workspace OAuth2 (Gmail + Calendar)",
            "Il relie ensuite son compte Google Workspace en OAuth2 pour synchroniser automatiquement "
            "sa boite Gmail et son Google Calendar en lecture et ecriture.",
            blurs=[(895, 580, 525, 390, 0.5, 6.0, 28)],
            accent_color=ACCENT_CYAN,
        )
    )

    # 02. Dark-theme 5-screen Platform Showcase
    segs.append(render_ui_showcase(BUILD_DIR / "02_ui_showcase.mp4"))

    # 03a. Case 1 — Real WhatsApp message typed & sent on phone (1.mp4 4.8..13.8)
    segs.append(
        render_multi_segment_clip(
            "03a_wa_send",
            V1,
            [(4.8, 13.8)],
            "03 · CAS 1 (WHATSAPP) — Envoi d'un message reel depuis le smartphone",
            "Premier test en conditions reelles : un message WhatsApp est envoye depuis le telephone, "
            "proposant une reunion projet demain mercredi 9 decembre de 10 heures a 11 heures en Salle B204.",
            blurs=[
                (1815, 28, 600, 52, 0.0, 0.0, 22),
                (1795, 165, 705, 430, 0.0, 0.0, 28),
            ],
            accent_color=ACCENT_TEAL,
        )
    )

    # 03b. Case 1 — n8n 11-node green execution (1.mp4 13.8..19.0 + 21.8..25.5, cuts reload flash)
    segs.append(
        render_multi_segment_clip(
            "03b_wa_n8n",
            V1,
            [(13.8, 19.0), (21.8, 25.5)],
            "03 · CAS 1 (WHATSAPP) — Orchestration temps reel dans n8n (11 noeuds)",
            "En moins de 300 millisecondes, le webhook n8n normalise le message, "
            "l'enrichit, le fait classifier par NVIDIA NIM et stocke l'evenement dans MongoDB.",
            blurs=[
                (1795, 165, 705, 430, 0.0, 0.0, 28),
            ],
            accent_color=ACCENT_CYAN,
        )
    )

    # 03c. Case 1 — Sapient-AI HITL Modal + Calendar + Google Calendar arrival (1.mp4 25.5..47.3)
    segs.append(
        render_multi_segment_clip(
            "03c_wa_hitl_cal",
            V1,
            [(25.5, 47.3)],
            "03 · CAS 1 (WHATSAPP) — Validation HITL & synchronisation Google Calendar",
            "Sur Sapient-AI, la modale Human-in-the-Loop s'ouvre deja pre-remplie avec la date, le creneau et la salle. "
            "Un clic sur valider insere l'evenement sans collision dans l'emploi du temps Sapient-AI, "
            "et le cree immediatement dans le vrai Google Calendar.",
            blurs=[
                (1795, 165, 705, 430, 0.0, 0.0, 28),
            ],
            highlights=[
                (945, 595, 185, 110, ACCENT_CYAN, 16.5, 22.0),
            ],
            accent_color=ACCENT_AMBER,
        )
    )

    # 04a. Case 2 — Before state on Google Calendar + Real Outlook Email send (2.mp4 0.0..3.4 + 14.5..21.0 + 26.2..30.8 + 38.0..42.2)
    # Note: In stitched timeline: 0..3.4 is GCal, 3.4..18.7 is Outlook -> blur Outlook personal inbox + email!
    segs.append(
        render_multi_segment_clip(
            "04a_email_send",
            V2,
            [(0.0, 3.4), (14.5, 21.0), (26.2, 30.8), (38.0, 42.2)],
            "04 · CAS 2 (EMAIL) — Envoi d'un email reel depuis Outlook",
            "Deuxieme test par email : jeudi 10 decembre est d'abord totalement libre sur Google Calendar. "
            "Nous redigeons un email depuis Outlook pour une revue technique jeudi 10 decembre de 11 heures a midi en Salle A102.",
            blurs=[
                (610, 285, 615, 1225, 3.3, 19.0, 36),
                (135, 510, 320, 58, 3.3, 19.0, 28),
            ],
            accent_color=ACCENT_CYAN,
        )
    )

    # 04b. Case 2 — n8n Email branch green (2.mp4 52.2..56.8 + 61.2..67.2, cuts reload + spinner)
    segs.append(
        render_multi_segment_clip(
            "04b_email_n8n",
            V2,
            [(52.2, 56.8), (61.2, 67.2)],
            "04 · CAS 2 (EMAIL) — Detection Gmail OAuth2 & pipeline n8n au vert",
            "Le poller Gmail OAuth2 detecte automatiquement le message, extrait son contenu "
            "et declenche la branche email du meme pipeline n8n.",
            accent_color=ACCENT_CYAN,
        )
    )

    # 04c. Case 2 — Sapient-AI Email HITL Modal + Calendar + Google Calendar (2.mp4 67.5..89.4)
    segs.append(
        render_multi_segment_clip(
            "04c_email_hitl_cal",
            V2,
            [(67.5, 89.4)],
            "04 · CAS 2 (EMAIL) — Validation HITL & mise a jour Google Calendar",
            "De retour sur Sapient-AI, la modale HITL propose la revue architecture jeudi de 11 heures a midi en Salle A102. "
            "Apres validation, les deux creneaux apparaissent proprement sur Sapient-AI Calendar, "
            "puis cote a cote dans Google Calendar.",
            highlights=[
                (1585, 670, 295, 110, ACCENT_AMBER, 16.5, 22.0),
            ],
            accent_color=ACCENT_AMBER,
        )
    )

    # 05. Case 3 — Reverse sync Google Calendar -> Sapient-AI (3.mp4 0.0..14.0 + 16.2..25.9)
    # In stitched timeline: 0..14.0 is GCal creation, 14.0..23.7 is Sapient-AI Calendar -> highlight Fri blue block at 18.0..23.7!
    segs.append(
        render_multi_segment_clip(
            "05_gcal_reverse_sync",
            V3,
            [(0.0, 14.0), (16.2, 25.9)],
            "05 · CAS 3 (AGENDA) — Synchronisation inverse Google Calendar vers Sapient-AI",
            "Enfin, troisieme scenario en sens inverse : un evenement Soutenance demo Sapient-AI "
            "est cree directement dans Google Calendar pour vendredi 11 decembre. "
            "Des l'actualisation sur Sapient-AI Calendar, il apparait automatiquement en bloc bleu Google Calendar, "
            "sans aucune collision avec les autres sources.",
            highlights=[
                (1840, 810, 350, 140, ACCENT_CYAN, 17.8, 23.7),
            ],
            accent_color=ACCENT_CYAN,
        )
    )

    # 06. Closing slide (dark deep-tech)
    closing_png = BUILD_DIR / "06_closing.png"
    make_closing_slide(closing_png)
    segs.append(
        render_still_clip(
            closing_png,
            "Sapient-AI combine orchestration n8n, intelligence artificielle ciblee et controle humain "
            "dans une architecture multi-tenant sobre et entierement deployee en production.",
            BUILD_DIR / "06_closing.mp4",
            pad_tail=0.9,
        )
    )

    # Concatenate all chapters cleanly
    concat_list = BUILD_DIR / "final_concat.txt"
    concat_list.write_text("\n".join(f"file '{p}'" for p in segs) + "\n", encoding="utf-8")
    run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-movflags", "+faststart",
            str(FINAL),
        ]
    )

    # Copy to ~/Videos/sapient-ai-demo.mp4 for easy access
    FINAL_COPY.write_bytes(FINAL.read_bytes())
    total = get_duration(FINAL)
    size_mb = FINAL.stat().st_size / (1024 * 1024)
    print(f"\n=== FINAL VIDEO READY: {FINAL} ({total:.2f}s, {size_mb:.1f} MB) ===")

    # Extract 1 QA keyframe from the midpoint of EVERY chapter so we can visually verify every single one!
    for old in QA_DIR.glob("*.jpg"):
        old.unlink()
    cursor = 0.0
    for seg in segs:
        d = get_duration(seg)
        mid = cursor + d * 0.55
        out_jpg = QA_DIR / f"{seg.stem}.jpg"
        run(
            [
                "ffmpeg", "-y", "-ss", f"{mid:.2f}", "-i", str(FINAL),
                "-frames:v", "1", "-q:v", "3", str(out_jpg),
            ]
        )
        # Also extract a second frame near end for multi-part clips (e.g. Google Calendar highlight)
        if seg.stem in {"03c_wa_hitl_cal", "04a_email_send", "04c_email_hitl_cal", "05_gcal_reverse_sync"}:
            late = cursor + d * 0.88
            out_late = QA_DIR / f"{seg.stem}_late.jpg"
            run(
                [
                    "ffmpeg", "-y", "-ss", f"{late:.2f}", "-i", str(FINAL),
                    "-frames:v", "1", "-q:v", "3", str(out_late),
                ]
            )
        cursor += d
    print(f"Extracted {len(list(QA_DIR.glob('*.jpg')))} QA keyframes -> {QA_DIR}")


if __name__ == "__main__":
    main()
