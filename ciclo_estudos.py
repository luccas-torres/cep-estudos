#!/usr/bin/env python3
import csv
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import uuid
import wave
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

IS_WINDOWS = sys.platform == "win32"
FONT_FAMILY = "Segoe UI" if IS_WINDOWS else "Ubuntu"

if IS_WINDOWS:
    DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "CicloDeEstudos")
else:
    DATA_DIR = os.path.expanduser("~/.local/share/ciclo_estudos")

SOUNDS_DIR = os.path.join(DATA_DIR, "sounds")
DATA_FILE = os.path.join(DATA_DIR, "dados.json")
HISTORY_FILE = os.path.join(DATA_DIR, "historico.json")

DEFAULT_CYCLE_CONFIG = {
    "sessions_per_cycle": 3,
    "study_min": 60,
    "short_break_min": 7,
    "long_break_min": 20,
    "transition_sec": 15,
}

# 10 paletas pastéis harmônicas (teoria das cores com alto contraste de leitura)
PASTEL_THEMES = {
    "azul_sereno": {
        "name": "Azul Sereno",
        "bar": "#7BAFD4",
        "header": "#2E537D",
        "title": "#1F4E79",
        "card_bg": "#F3F7FB",
        "row_alt": "#EBF2FA",
        "active": "#D7E7F7",
        "border": "#9BB6D1",
        "btn_sec": "#E6EFF8",
    },
    "verde_menta": {
        "name": "Verde Menta",
        "bar": "#7BC9A4",
        "header": "#2B6A4F",
        "title": "#1E563E",
        "card_bg": "#F2FAF6",
        "row_alt": "#E7F5EE",
        "active": "#D1ECE0",
        "border": "#96C9B0",
        "btn_sec": "#E4F3EC",
    },
    "lavanda_suave": {
        "name": "Lavanda Suave",
        "bar": "#B197FC",
        "header": "#5A4296",
        "title": "#4A3482",
        "card_bg": "#F7F5FC",
        "row_alt": "#EFEBF9",
        "active": "#E0D7F5",
        "border": "#B8A6DE",
        "btn_sec": "#ECE7F8",
    },
    "rosa_coral": {
        "name": "Rosa Coral",
        "bar": "#F29492",
        "header": "#963C47",
        "title": "#802E38",
        "card_bg": "#FDF5F5",
        "row_alt": "#FAEBEC",
        "active": "#F5D7D8",
        "border": "#DAA3A6",
        "btn_sec": "#F8E7E8",
    },
    "pessego_quente": {
        "name": "Pêssego Quente",
        "bar": "#F4AE72",
        "header": "#965022",
        "title": "#804118",
        "card_bg": "#FDF7F2",
        "row_alt": "#FAEEE4",
        "active": "#F5DFCC",
        "border": "#DCB290",
        "btn_sec": "#F8ECE1",
    },
    "turquesa_pastel": {
        "name": "Turquesa Pastel",
        "bar": "#70C1CC",
        "header": "#226570",
        "title": "#19535D",
        "card_bg": "#F2F9FA",
        "row_alt": "#E6F4F6",
        "active": "#CEE9ED",
        "border": "#93C2CA",
        "btn_sec": "#E3F2F5",
    },
    "amarelo_mel": {
        "name": "Amarelo Mel",
        "bar": "#E9C874",
        "header": "#856214",
        "title": "#6E4F0D",
        "card_bg": "#FCF9F1",
        "row_alt": "#F7F0DE",
        "active": "#EFE2BD",
        "border": "#D4BD82",
        "btn_sec": "#F5EDD8",
    },
    "rosa_orquidea": {
        "name": "Rosa Orquídea",
        "bar": "#D99AD9",
        "header": "#7A3B7A",
        "title": "#662D66",
        "card_bg": "#FBF4FB",
        "row_alt": "#F4E7F4",
        "active": "#E8D1E8",
        "border": "#CAA1CA",
        "btn_sec": "#F2E3F2",
    },
    "verde_salvia": {
        "name": "Verde Sálvia",
        "bar": "#A0C188",
        "header": "#4B6938",
        "title": "#3C572B",
        "card_bg": "#F6F9F3",
        "row_alt": "#ECF3E7",
        "active": "#DCE9D2",
        "border": "#AFC4A0",
        "btn_sec": "#E9F1E3",
    },
    "azul_ardosia": {
        "name": "Azul Ardósia",
        "bar": "#96AABF",
        "header": "#3F5368",
        "title": "#314354",
        "card_bg": "#F4F6F9",
        "row_alt": "#EBF0F4",
        "active": "#D9E3EC",
        "border": "#A5B5C5",
        "btn_sec": "#E8EEF3",
    },
}
PALETTE_KEYS = list(PASTEL_THEMES.keys())

COLOR_BG = "#FFFFFF"
COLOR_ROW_DONE = "#EDEDED"
COLOR_TEXT = "#202124"
COLOR_TEXT_MUTED = "#7A7A7A"
COLOR_NOTE_EMPTY = "#A0AAB5"
COLOR_TRANSITION = "#C05621"

MONTHS_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
WEEKDAYS_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def create_cycle_from_config(cycle_num: int, cfg: dict = None):
    c = dict(DEFAULT_CYCLE_CONFIG)
    if cfg:
        c.update(cfg)
    sessions = max(1, int(c["sessions_per_cycle"]))
    study_min = max(1, int(c["study_min"]))
    short_min = max(0, int(c["short_break_min"]))
    long_min = max(0, int(c["long_break_min"]))

    steps = []
    for s in range(1, sessions + 1):
        steps.append({
            "cycle": cycle_num, "stage": f"Sessão {s}", "type": "Estudo",
            "duration": study_min, "done": False, "history_id": None, "note": "",
        })
        if s < sessions:
            if short_min > 0:
                steps.append({
                    "cycle": cycle_num, "stage": f"Intervalo {s}", "type": "Intervalo",
                    "duration": short_min, "done": False, "history_id": None, "note": "",
                })
        else:
            if long_min > 0:
                steps.append({
                    "cycle": cycle_num, "stage": f"Intervalo {s}", "type": "Descanso",
                    "duration": long_min, "done": False, "history_id": None, "note": "",
                })
    return steps


def default_data():
    cfg = dict(DEFAULT_CYCLE_CONFIG)
    steps = []
    cycle_subjects = {}
    cycle_notes = {}
    for c in range(1, 5):
        steps.extend(create_cycle_from_config(c, cfg))
        cycle_subjects[str(c)] = "Geral"
        cycle_notes[str(c)] = ""
    return {
        "steps": steps,
        "cycle_subjects": cycle_subjects,
        "cycle_notes": cycle_notes,
        "global_note": "",
        "saved_subjects": ["Geral"],
        "subject_colors": {"Geral": "azul_sereno"},
        "current_subject": "Geral",
        "settings": {
            "sound_step": "builtin:sino_suave",
            "sound_cycle": "builtin:acorde_ciclo",
            "auto_complete": True,
            "auto_advance": True,
            "tutorial_seen": False,
            "cycle_config": cfg,
        },
        "timer": {
            "step_index": 0,
            "seconds_left": cfg["study_min"] * 60,
        },
    }


def format_hm(minutes: int) -> str:
    minutes = int(round(minutes))
    h = minutes // 60
    m = minutes % 60
    if h == 0:
        return f"{m}min"
    if m == 0:
        return f"{h}h"
    return f"{h}h {m:02d}min"


def resource_path(filename: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


def atomic_write_json(filepath: str, payload):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    tmp = filepath + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, filepath)


# ---- Gerador de toques integrados (.wav) ----
def _write_wav(filepath: str, samples, sample_rate: int = 22050):
    with wave.open(filepath, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = b"".join(struct.pack("<h", max(-32767, min(32767, int(s * 32767)))) for s in samples)
        wf.writeframes(frames)


def ensure_builtin_sounds():
    os.makedirs(SOUNDS_DIR, exist_ok=True)
    sr = 22050

    p1 = os.path.join(SOUNDS_DIR, "sino_suave.wav")
    if not os.path.exists(p1):
        samples = [
            (0.5 * math.sin(2 * math.pi * 880 * (i / sr)) + 0.25 * math.sin(2 * math.pi * 1760 * (i / sr)))
            * math.exp(-3.5 * (i / sr)) * 0.6
            for i in range(int(sr * 1.2))
        ]
        _write_wav(p1, samples, sr)

    p2 = os.path.join(SOUNDS_DIR, "bipe_duplo.wav")
    if not os.path.exists(p2):
        samples = []
        for i in range(int(sr * 0.55)):
            t = i / sr
            if (0.0 <= t <= 0.16) or (0.26 <= t <= 0.44):
                lt = t if t <= 0.16 else t - 0.26
                env = min(1.0, lt / 0.01) * math.exp(-4.0 * lt)
                samples.append(math.sin(2 * math.pi * 1046.5 * t) * env * 0.55)
            else:
                samples.append(0.0)
        _write_wav(p2, samples, sr)

    p3 = os.path.join(SOUNDS_DIR, "alarme_classico.wav")
    if not os.path.exists(p3):
        samples = []
        for i in range(int(sr * 1.05)):
            t = i / sr
            if (0.0 <= t <= 0.2) or (0.3 <= t <= 0.5) or (0.6 <= t <= 0.9):
                val = 0.6 * math.sin(2 * math.pi * 784 * t) + 0.3 * math.sin(2 * math.pi * 1568 * t)
                samples.append(val * 0.5)
            else:
                samples.append(0.0)
        _write_wav(p3, samples, sr)

    p4 = os.path.join(SOUNDS_DIR, "acorde_ciclo.wav")
    if not os.path.exists(p4):
        notes = [(0.0, 523.25), (0.18, 659.25), (0.36, 783.99), (0.54, 1046.50)]
        samples = []
        for i in range(int(sr * 1.8)):
            t = i / sr
            val = sum(
                math.sin(2 * math.pi * freq * (t - start)) * math.exp(-2.8 * (t - start)) * 0.28
                for start, freq in notes if t >= start
            )
            samples.append(val)
        _write_wav(p4, samples, sr)


def get_available_sounds():
    ensure_builtin_sounds()
    sounds = [
        ("silent", "Silencioso (sem som)", ""),
        ("builtin:sino_suave", "Sino Suave (integrado)", os.path.join(SOUNDS_DIR, "sino_suave.wav")),
        ("builtin:bipe_duplo", "Bipe Duplo (integrado)", os.path.join(SOUNDS_DIR, "bipe_duplo.wav")),
        ("builtin:alarme_classico", "Alarme Clássico (integrado)", os.path.join(SOUNDS_DIR, "alarme_classico.wav")),
        ("builtin:acorde_ciclo", "Acorde de Ciclo (integrado)", os.path.join(SOUNDS_DIR, "acorde_ciclo.wav")),
    ]
    if not IS_WINDOWS:
        sys_dirs = ["/usr/share/sounds/freedesktop/stereo", "/usr/share/sounds/ubuntu/stereo"]
        preferred = [
            ("complete.oga", "Sistema: Complete"),
            ("alarm-clock-elapsed.oga", "Sistema: Despertador"),
            ("bell.oga", "Sistema: Sino"),
            ("message-new-instant.oga", "Sistema: Mensagem"),
            ("service-login.oga", "Sistema: Entrada"),
            ("dialog-information.oga", "Sistema: Notificação"),
        ]
        seen = set()
        for d in sys_dirs:
            if os.path.isdir(d):
                for fname, label in preferred:
                    full = os.path.join(d, fname)
                    if os.path.isfile(full) and fname not in seen:
                        seen.add(fname)
                        sounds.append((f"file:{full}", label, full))
    else:
        win_media = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Media")
        preferred_win = [
            ("chimes.wav", "Windows: Chimes"),
            ("notify.wav", "Windows: Notify"),
            ("tada.wav", "Windows: Tada"),
            ("Ring01.wav", "Windows: Ring 01"),
            ("Alarm01.wav", "Windows: Alarm 01"),
        ]
        if os.path.isdir(win_media):
            for fname, label in preferred_win:
                full = os.path.join(win_media, fname)
                if os.path.isfile(full):
                    sounds.append((f"file:{full}", label, full))
    return sounds


def resolve_sound_path(sound_id: str) -> str:
    if not sound_id or sound_id == "silent":
        return ""
    if sound_id.startswith("file:"):
        return sound_id[5:]
    for sid, _label, path in get_available_sounds():
        if sid == sound_id:
            return path
    return ""


def play_sound_async(sound_id: str, root: tk.Tk = None):
    if sound_id == "silent":
        return
    path = resolve_sound_path(sound_id)
    if not path or not os.path.isfile(path):
        if root:
            root.bell()
        return

    ext = os.path.splitext(path)[1].lower()
    if IS_WINDOWS:
        if ext == ".wav":
            try:
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                return
            except Exception:
                pass
        if shutil.which("ffplay"):
            try:
                subprocess.Popen(
                    ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return
            except Exception:
                pass
        try:
            import winsound
            winsound.MessageBeep()
            return
        except Exception:
            if root:
                root.bell()
            return

    cmd = None
    if ext in (".wav", ".oga", ".ogg", ".flac"):
        if shutil.which("paplay"):
            cmd = ["paplay", path]
        elif ext == ".wav" and shutil.which("aplay"):
            cmd = ["aplay", "-q", path]
    if cmd is None:
        if shutil.which("ffplay"):
            cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path]
        elif shutil.which("gst-play-1.0"):
            cmd = ["gst-play-1.0", "--quiet", path]
        elif shutil.which("mpg123") and ext == ".mp3":
            cmd = ["mpg123", "-q", path]
        elif shutil.which("paplay"):
            cmd = ["paplay", path]
    if cmd:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    if root:
        root.bell()


def send_desktop_notification(title: str, body: str):
    try:
        if IS_WINDOWS:
            safe_title = title.replace("'", "''")
            safe_body = body.replace("\n", " — ").replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$n = New-Object System.Windows.Forms.NotifyIcon;"
                "$n.Icon = [System.Drawing.SystemIcons]::Information;"
                "$n.Visible = $true;"
                f"$n.ShowBalloonTip(4000, '{safe_title}', '{safe_body}', [System.Windows.Forms.ToolTipIcon]::Info);"
                "Start-Sleep -Milliseconds 4200; $n.Dispose();"
            )
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        elif shutil.which("notify-send"):
            subprocess.Popen(["notify-send", title, body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


class CanvasCheckbox(tk.Canvas):
    def __init__(self, parent, checked=False, command=None, bg=COLOR_BG):
        super().__init__(parent, width=22, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        self.checked = checked
        self.command = command
        self.bind("<Button-1>", self._on_click)
        self.draw()

    def set_bg(self, bg):
        self.configure(bg=bg)

    def set_checked(self, value: bool):
        if self.checked != value:
            self.checked = value
            self.draw()

    def _on_click(self, _event=None):
        if self.command:
            self.command()

    def draw(self):
        self.delete("all")
        if self.checked:
            self.create_rectangle(3, 3, 19, 19, fill="#5F6368", outline="#5F6368", width=1.5)
            self.create_line(6, 11, 10, 15, 16, 7, fill="#FFFFFF", width=2.2, capstyle=tk.ROUND, joinstyle=tk.ROUND)
        else:
            self.create_rectangle(3, 3, 19, 19, fill="#FFFFFF", outline="#444746", width=1.6)


# ==============================================================================
# TUTORIAL INICIAL INTERATIVO (5 PASSOS)
# ==============================================================================
class TutorialDialog(tk.Toplevel):
    STEPS = [
        {
            "icon": "🎯",
            "title": "Bem-vindo ao CEP — Ciclo de Estudos!",
            "subtitle": "Qual é o propósito deste aplicativo?",
            "intro": (
                "O CEP transforma seus estudos em blocos organizados e sustentáveis. "
                "Você alterna sessões de foco profundo com pausas curtas e descansos estratégicos "
                "ao fim de cada ciclo, mantendo foco alto sem esgotamento."
            ),
            "items": [
                ("Ritmo consistente", "Por padrão, cada ciclo tem 3 sessões de 60 min de estudo, 2 pausas de 7 min e 1 descanso de 20 min (tudo personalizável)."),
                ("Progresso e anotações sempre salvos", "Tudo é salvo automaticamente no seu computador — inclusive anotações de onde você parou em livros ou vídeo-aulas."),
                ("Cores e histórico real", "Cada assunto recebe uma cor pastel própria que personaliza a interface e diferencia suas horas nos gráficos."),
            ],
        },
        {
            "icon": "📋",
            "title": "Painéis de Progresso, Etapas e Anotações",
            "subtitle": "Acompanhe sua meta do dia sem poluição visual",
            "intro": (
                "Na aba principal ('Ciclos de Estudo'), o topo mostra 4 cartões de resumo que se atualizam "
                "instantaneamente conforme você avança:"
            ),
            "items": [
                ("Cartões no topo", "Mostram Progresso Geral (%), Ciclos Concluídos, Horas Estudadas (somente blocos de Estudo) e Tempo Total Planejado (estudo + pausas)."),
                ("Tabela à esquerda", "Marque o checkbox ao concluir ou clique na Duração (min) para editar. Use ▶ para carregar no timer."),
                ("Anotações discretas (✎)", "Clique no pequeno ícone '✎' em qualquer etapa, em qualquer ciclo ou em 'Anotações do ciclo completo' para expandir/recolher notas ali mesmo (ex.: vídeo 14, página 82)."),
            ],
        },
        {
            "icon": "🎨",
            "title": "Assuntos, Cores Pastéis e Resumo por Ciclo",
            "subtitle": "Separe cada matéria visualmente",
            "intro": (
                "No painel da direita você nomeia seus ciclos e escolhe a cor pastel de cada matéria:"
            ),
            "items": [
                ("Cores automáticas e editáveis", "Novos assuntos recebem uma cor pastel aleatória entre 10 opções harmônicas. Clique em '🎨' para trocar a cor de qualquer assunto quando quiser."),
                ("Interface adaptável", "A cor do assunto em andamento muda os tons da janela usando teoria das cores, mantendo sempre leitura confortável e alto contraste."),
                ("Assunto global ou por ciclo", "Use 'Aplicar a todos' para todos os ciclos do dia ou clique no Assunto de um ciclo específico na tabela 'Resumo por Ciclo'."),
            ],
        },
        {
            "icon": "⏱️",
            "title": "Timer Automático, Folga e Ajuste Fino",
            "subtitle": "Condução automática de estudo e pausas",
            "intro": (
                "A barra fixa no rodapé acompanha você em qualquer aba e conduz todo o fluxo:"
            ),
            "items": [
                ("Auto-avançar com folga", "Ao terminar uma etapa, o app conclui automaticamente, toca o aviso sonoro, aguarda 15s de folga (não contabilizados nas horas) e inicia a próxima etapa."),
                ("Ajuste fino (⚙️ Configurar)", "No topo, clique em '⚙️ Configurar' para mudar nº de sessões, tempos de estudo/pausa, tempo de folga ou usar presets (como Pomodoro 25/5)."),
                ("Sons e edição no relógio", "Use '🔊 Sons' para escolher toques diferentes para fim de etapa e fim de ciclo. Clique nos números do relógio (60:00) para ajustar o tempo na hora."),
            ],
        },
        {
            "icon": "📊",
            "title": "Estatísticas Empilhadas por Cor e Histórico",
            "subtitle": "Veja tudo junto ou filtre por matéria",
            "intro": (
                "Abra a segunda aba ('📊 Estatísticas e Histórico') para acompanhar sua constância:"
            ),
            "items": [
                ("Gráfico global colorido", "No filtro Global, as barras de 7 dias, 30 dias e 12 meses mostram todos os assuntos juntos empilhados, distinguíveis pela cor pastel de cada matéria."),
                ("Etiqueta ao passar o mouse", "Passe o cursor sobre qualquer barra ou fatia do gráfico para ver o nome do assunto, as horas daquela matéria e o total do período."),
                ("Resetar sem perder histórico", "No dia seguinte, clique em 'Resetar Progresso' na aba de Ciclos para começar novos ciclos zerados: seu histórico e suas anotações continuam salvos!"),
            ],
        },
    ]

    def __init__(self, parent: tk.Tk, app: "CicloEstudosApp", first_run: bool = False):
        super().__init__(parent)
        self.app = app
        self.first_run = first_run
        self.step_idx = 0
        self.dont_show_var = tk.BooleanVar(value=True)
        self.theme = app.get_active_theme()

        self.title("Guia Rápido — Como usar o CEP")
        self.geometry("690x505")
        self.resizable(False, False)
        self.configure(bg=COLOR_BG)
        self.transient(parent)
        self.grab_set()

        self._build_ui()
        self._render_step()

        self.bind("<Right>", lambda _e: self._next_step())
        self.bind("<Left>", lambda _e: self._prev_step())
        self.bind("<Escape>", lambda _e: self._finish())
        self.protocol("WM_DELETE_WINDOW", self._finish)

        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - 690) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - 505) // 2
        self.geometry(f"+{max(40, px)}+{max(40, py)}")

    def _make_btn(self, parent, text, cmd, bg, fg):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief=tk.FLAT,
            font=self.app.f_card_sub, padx=12, pady=6, cursor="hand2"
        )

    def _build_ui(self):
        th = self.theme
        self.banner = tk.Frame(self, bg=th["header"], padx=24, pady=16)
        self.banner.pack(fill=tk.X)

        self.lbl_step_badge = tk.Label(self.banner, text="PASSO 1 DE 5", font=(FONT_FAMILY, 9, "bold"), fg="#E2ECF5", bg=th["header"], anchor=tk.W)
        self.lbl_step_badge.pack(fill=tk.X)
        self.lbl_title = tk.Label(self.banner, text="", font=(FONT_FAMILY, 15, "bold"), fg="#FFFFFF", bg=th["header"], anchor=tk.W)
        self.lbl_title.pack(fill=tk.X, pady=(4, 2))
        self.lbl_subtitle = tk.Label(self.banner, text="", font=(FONT_FAMILY, 10), fg="#EAF1F8", bg=th["header"], anchor=tk.W)
        self.lbl_subtitle.pack(fill=tk.X)

        self.body = tk.Frame(self, bg=COLOR_BG, padx=24, pady=14)
        self.body.pack(fill=tk.BOTH, expand=True)

        self.lbl_intro = tk.Label(
            self.body, text="", font=self.app.f_norm, fg=COLOR_TEXT, bg=COLOR_BG,
            wraplength=635, justify=tk.LEFT, anchor=tk.W
        )
        self.lbl_intro.pack(fill=tk.X, pady=(0, 12))

        self.cards_container = tk.Frame(self.body, bg=COLOR_BG)
        self.cards_container.pack(fill=tk.BOTH, expand=True)

        tk.Frame(self, bg="#E2E8F0", height=1).pack(fill=tk.X)
        footer = tk.Frame(self, bg=th["card_bg"], padx=20, pady=12)
        footer.pack(fill=tk.X)

        left_f = tk.Frame(footer, bg=th["card_bg"])
        left_f.pack(side=tk.LEFT)

        if self.first_run:
            tk.Checkbutton(
                left_f, text="Não mostrar ao abrir", variable=self.dont_show_var,
                bg=th["card_bg"], activebackground=th["card_bg"], font=self.app.f_card_sub, highlightthickness=0
            ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_btn(left_f, "Pular", self._finish, th["btn_sec"], COLOR_TEXT).pack(side=tk.LEFT)

        self.lbl_dots = tk.Label(footer, text="", font=(FONT_FAMILY, 11), fg=th["title"], bg=th["card_bg"])
        self.lbl_dots.pack(side=tk.LEFT, expand=True)

        right_f = tk.Frame(footer, bg=th["card_bg"])
        right_f.pack(side=tk.RIGHT)
        self.btn_prev = self._make_btn(right_f, "← Anterior", self._prev_step, th["btn_sec"], COLOR_TEXT)
        self.btn_prev.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_next = self._make_btn(right_f, "Próximo →", self._next_step, th["header"], "#FFFFFF")
        self.btn_next.pack(side=tk.LEFT)

    def _render_step(self):
        th = self.theme
        st = self.STEPS[self.step_idx]
        total = len(self.STEPS)

        self.lbl_step_badge.config(text=f"PASSO {self.step_idx + 1} DE {total}")
        self.lbl_title.config(text=f"{st['icon']}  {st['title']}")
        self.lbl_subtitle.config(text=st["subtitle"])
        self.lbl_intro.config(text=st["intro"])

        for w in self.cards_container.winfo_children():
            w.destroy()

        for heading, desc in st["items"]:
            card = tk.Frame(
                self.cards_container, bg=th["card_bg"],
                highlightbackground=th["border"], highlightthickness=1, padx=12, pady=8
            )
            card.pack(fill=tk.X, pady=(0, 8))
            tk.Label(card, text=f"▸ {heading}", font=self.app.f_bold, fg=th["title"], bg=th["card_bg"], anchor=tk.W).pack(fill=tk.X)
            tk.Label(
                card, text=desc, font=self.app.f_card_sub, fg=COLOR_TEXT, bg=th["card_bg"],
                wraplength=610, justify=tk.LEFT, anchor=tk.W
            ).pack(fill=tk.X, pady=(2, 0))

        dots = "  ".join("●" if i == self.step_idx else "○" for i in range(total))
        self.lbl_dots.config(text=dots)
        self.btn_prev.config(state=tk.NORMAL if self.step_idx > 0 else tk.DISABLED)
        self.btn_next.config(text="✓ Começar a Estudar!" if self.step_idx == total - 1 else "Próximo →")

    def _prev_step(self):
        if self.step_idx > 0:
            self.step_idx -= 1
            self._render_step()

    def _next_step(self):
        if self.step_idx < len(self.STEPS) - 1:
            self.step_idx += 1
            self._render_step()
        else:
            self._finish()

    def _finish(self):
        if self.first_run:
            self.app.data["settings"]["tutorial_seen"] = bool(self.dont_show_var.get())
            self.app.save_data()
        self.destroy()


# ==============================================================================
# ABA 2: PAINEL DE ESTATÍSTICAS E HISTÓRICO (EMPILHADO POR COR + TOOLTIP)
# ==============================================================================
class StatsPanel(tk.Frame):
    def __init__(self, parent, app: "CicloEstudosApp"):
        super().__init__(parent, bg=COLOR_BG)
        self.app = app
        self.filter_subject = tk.StringVar(value="Todos os assuntos (Global)")
        self.chart_mode = tk.StringVar(value="7d")
        self.chart_hitboxes = []
        self.hovered_hb_idx = None
        self._build_ui()

    def _make_btn(self, parent, text, cmd, bg, fg):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief=tk.FLAT,
            font=self.app.f_card_sub, padx=10, pady=5, cursor="hand2"
        )

    def _build_ui(self):
        th = self.app.get_active_theme()
        main = tk.Frame(self, bg=COLOR_BG, padx=20, pady=12)
        main.pack(fill=tk.BOTH, expand=True)

        top = tk.Frame(main, bg=COLOR_BG)
        top.pack(fill=tk.X)

        self.lbl_main_title = tk.Label(
            top, text="Painel de Estudos — Estatísticas e Histórico",
            font=self.app.f_title, fg=th["title"], bg=COLOR_BG
        )
        self.lbl_main_title.pack(side=tk.LEFT)

        flt = tk.Frame(top, bg=COLOR_BG)
        flt.pack(side=tk.RIGHT)
        tk.Label(flt, text="Filtrar assunto:", font=self.app.f_bold, fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT, padx=(0, 6))
        self.cb_filter = ttk.Combobox(flt, textvariable=self.filter_subject, state="readonly", width=26)
        self.cb_filter.pack(side=tk.LEFT, padx=(0, 6))
        self.cb_filter.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.btn_colors = self._make_btn(flt, "🎨 Cores", lambda: self.app.open_color_picker(), th["btn_sec"], COLOR_TEXT)
        self.btn_colors.pack(side=tk.LEFT)

        self.title_line = tk.Frame(main, bg=th["title"], height=2)
        self.title_line.pack(fill=tk.X, pady=(6, 10))

        kpi_row = tk.Frame(main, bg=COLOR_BG)
        kpi_row.pack(fill=tk.X, pady=(0, 10))
        self.kpi_labels = {}
        self.kpi_cards = []
        cards_spec = [
            ("today", "Hoje"),
            ("week", "Esta Semana"),
            ("month", "Este Mês"),
            ("year", "Este Ano"),
            ("total", "Total Geral"),
        ]
        for idx, (key, title) in enumerate(cards_spec):
            kpi_row.columnconfigure(idx, weight=1, uniform="stats_kpi")
            pad = (0, 6) if idx < len(cards_spec) - 1 else (0, 0)
            card = tk.Frame(kpi_row, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1)
            card.grid(row=0, column=idx, sticky="nsew", padx=pad)
            lbl_t = tk.Label(card, text=title, font=self.app.f_card_title, fg="#444", bg=th["card_bg"])
            lbl_t.pack(pady=(6, 1))
            lbl_v = tk.Label(card, text="0.0 h", font=self.app.f_card_val, fg=th["title"], bg=th["card_bg"])
            lbl_v.pack()
            lbl_s = tk.Label(card, text="0 sessões", font=self.app.f_card_sub, fg="#5F6368", bg=th["card_bg"])
            lbl_s.pack(pady=(1, 6))
            self.kpi_labels[key] = (lbl_v, lbl_s)
            self.kpi_cards.append((card, lbl_t, lbl_v, lbl_s))

        self.chart_wrap = tk.Frame(main, bg=COLOR_BG, highlightbackground=th["border"], highlightthickness=1)
        self.chart_wrap.pack(fill=tk.X, pady=(0, 10))

        self.chart_hdr = tk.Frame(self.chart_wrap, bg=th["card_bg"], padx=10, pady=5)
        self.chart_hdr.pack(fill=tk.X)
        self.lbl_chart_title = tk.Label(self.chart_hdr, text="Evolução de Estudos", font=self.app.f_bold, fg=th["title"], bg=th["card_bg"])
        self.lbl_chart_title.pack(side=tk.LEFT)

        self.mode_btns_frame = tk.Frame(self.chart_hdr, bg=th["card_bg"])
        self.mode_btns_frame.pack(side=tk.RIGHT)
        self.mode_buttons = {}
        for mode_id, mode_lbl in [("7d", "7 Dias"), ("30d", "30 Dias"), ("12m", "12 Meses"), ("subj", "Por Assunto")]:
            b = self._make_btn(self.mode_btns_frame, mode_lbl, lambda m=mode_id: self.set_chart_mode(m), th["btn_sec"], COLOR_TEXT)
            b.pack(side=tk.LEFT, padx=2)
            self.mode_buttons[mode_id] = b

        self.chart_canvas = tk.Canvas(self.chart_wrap, height=195, bg=COLOR_BG, highlightthickness=0)
        self.chart_canvas.pack(fill=tk.X, padx=8, pady=(6, 2))
        self.chart_canvas.bind("<Configure>", lambda _e: self.draw_chart())
        self.chart_canvas.bind("<Motion>", self._on_chart_motion)
        self.chart_canvas.bind("<Leave>", self._on_chart_leave)

        self.legend_frame = tk.Frame(self.chart_wrap, bg=COLOR_BG, padx=10, pady=4)
        self.legend_frame.pack(fill=tk.X)

        nb = ttk.Notebook(main)
        nb.pack(fill=tk.BOTH, expand=True)

        tab_subj = tk.Frame(nb, bg=COLOR_BG, padx=6, pady=6)
        nb.add(tab_subj, text="  Resumo por Assunto  ")

        subj_cols = ("subject", "color", "today", "week", "month", "total", "sessions", "share")
        self.tree_subj = ttk.Treeview(tab_subj, columns=subj_cols, show="headings", selectmode="browse")
        headers_subj = [
            ("subject", "Assunto (clique duplo para filtrar)", 210, tk.W),
            ("color", "Cor", 110, tk.CENTER),
            ("today", "Hoje", 80, tk.CENTER),
            ("week", "Semana", 80, tk.CENTER),
            ("month", "Mês", 80, tk.CENTER),
            ("total", "Total", 125, tk.CENTER),
            ("sessions", "Sessões", 70, tk.CENTER),
            ("share", "% Global", 75, tk.CENTER),
        ]
        for col, text, w, anc in headers_subj:
            self.tree_subj.heading(col, text=text)
            self.tree_subj.column(col, width=w, anchor=anc)

        sb_s = ttk.Scrollbar(tab_subj, orient="vertical", command=self.tree_subj.yview)
        self.tree_subj.configure(yscrollcommand=sb_s.set)
        self.tree_subj.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_s.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree_subj.bind("<Double-1>", self._on_subject_row_dblclick)

        tab_hist = tk.Frame(nb, bg=COLOR_BG, padx=6, pady=6)
        nb.add(tab_hist, text="  Registro de Sessões  ")

        hist_bar = tk.Frame(tab_hist, bg=COLOR_BG)
        hist_bar.pack(fill=tk.X, pady=(0, 6))
        self.btn_manual_log = self._make_btn(hist_bar, "+ Registrar Manual", self.open_manual_log_dialog, th["header"], "#FFFFFF")
        self.btn_manual_log.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_del_log = self._make_btn(hist_bar, "🗑️ Excluir Selecionado", self.delete_selected_record, th["btn_sec"], COLOR_TEXT)
        self.btn_del_log.pack(side=tk.LEFT, padx=(0, 5))
        self.btn_csv = self._make_btn(hist_bar, "📤 Exportar CSV", self.export_csv, th["btn_sec"], COLOR_TEXT)
        self.btn_csv.pack(side=tk.RIGHT)

        hist_table_wrap = tk.Frame(tab_hist, bg=COLOR_BG)
        hist_table_wrap.pack(fill=tk.BOTH, expand=True)

        hist_cols = ("date", "time", "subject", "info", "duration")
        self.tree_hist = ttk.Treeview(hist_table_wrap, columns=hist_cols, show="headings", selectmode="browse")
        headers_hist = [
            ("date", "Data", 110, tk.CENTER),
            ("time", "Horário", 85, tk.CENTER),
            ("subject", "Assunto", 220, tk.W),
            ("info", "Ciclo / Etapa", 200, tk.W),
            ("duration", "Duração", 100, tk.CENTER),
        ]
        for col, text, w, anc in headers_hist:
            self.tree_hist.heading(col, text=text)
            self.tree_hist.column(col, width=w, anchor=anc)

        sb_h = ttk.Scrollbar(hist_table_wrap, orient="vertical", command=self.tree_hist.yview)
        self.tree_hist.configure(yscrollcommand=sb_h.set)
        self.tree_hist.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_h.pack(side=tk.RIGHT, fill=tk.Y)

    def apply_theme(self, th: dict):
        self.lbl_main_title.config(fg=th["title"])
        self.title_line.config(bg=th["title"])
        self.btn_colors.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        for card, lbl_t, lbl_v, lbl_s in self.kpi_cards:
            card.config(bg=th["card_bg"], highlightbackground=th["border"])
            lbl_t.config(bg=th["card_bg"])
            lbl_v.config(bg=th["card_bg"], fg=th["title"])
            lbl_s.config(bg=th["card_bg"])
        self.chart_wrap.config(highlightbackground=th["border"])
        self.chart_hdr.config(bg=th["card_bg"])
        self.lbl_chart_title.config(bg=th["card_bg"], fg=th["title"])
        self.mode_btns_frame.config(bg=th["card_bg"])
        self.btn_manual_log.config(bg=th["header"], activebackground=th["header"])
        self.btn_del_log.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        self.btn_csv.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        self._update_mode_buttons()

    def set_chart_mode(self, mode: str):
        self.chart_mode.set(mode)
        self._update_mode_buttons()
        self.draw_chart()

    def _update_mode_buttons(self):
        th = self.app.get_active_theme()
        cur = self.chart_mode.get()
        for m, btn in self.mode_buttons.items():
            if m == cur:
                btn.config(bg=th["header"], fg="#FFFFFF", activebackground=th["header"], activeforeground="#FFFFFF")
            else:
                btn.config(bg=th["btn_sec"], fg=COLOR_TEXT, activebackground=th["btn_sec"], activeforeground=COLOR_TEXT)

    def _get_filtered_history(self):
        sel = self.filter_subject.get()
        hist = self.app.history
        if sel == "Todos os assuntos (Global)":
            return hist
        return [h for h in hist if h.get("subject", "Geral") == sel]

    def _parse_date(self, d_str: str):
        try:
            return datetime.strptime(d_str, "%Y-%m-%d").date()
        except Exception:
            return None

    def _compute_streak(self, records):
        days = {self._parse_date(r.get("date", "")) for r in records if r.get("minutes", 0) > 0}
        days.discard(None)
        if not days:
            return 0
        today = datetime.now().date()
        cur = today if today in days else (today - timedelta(days=1))
        streak = 0
        while cur in days:
            streak += 1
            cur -= timedelta(days=1)
        return streak

    def refresh(self):
        all_subjects = set(self.app.get_all_known_subjects())
        for h in self.app.history:
            all_subjects.add(h.get("subject", "Geral"))
        sorted_subjs = sorted(all_subjects, key=lambda s: s.lower())
        options = ["Todos os assuntos (Global)"] + sorted_subjs
        self.cb_filter["values"] = options
        if self.filter_subject.get() not in options:
            self.filter_subject.set("Todos os assuntos (Global)")

        sel = self.filter_subject.get()
        if sel != "Todos os assuntos (Global)":
            self.apply_theme(self.app.get_subject_theme(sel))
        else:
            self.apply_theme(self.app.get_active_theme())

        records = self._get_filtered_history()
        today = datetime.now().date()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)

        buckets = {"today": [0, 0], "week": [0, 0], "month": [0, 0], "year": [0, 0], "total": [0, 0]}
        for r in records:
            mins = int(r.get("minutes", 0))
            d = self._parse_date(r.get("date", ""))
            buckets["total"][0] += mins
            buckets["total"][1] += 1
            if d:
                if d == today:
                    buckets["today"][0] += mins
                    buckets["today"][1] += 1
                if d >= week_start:
                    buckets["week"][0] += mins
                    buckets["week"][1] += 1
                if d >= month_start:
                    buckets["month"][0] += mins
                    buckets["month"][1] += 1
                if d >= year_start:
                    buckets["year"][0] += mins
                    buckets["year"][1] += 1

        streak = self._compute_streak(records)
        for key, (mins, cnt) in buckets.items():
            lbl_v, lbl_s = self.kpi_labels[key]
            lbl_v.config(text=f"{mins / 60:.1f} h")
            if key == "total":
                lbl_s.config(text=f"{format_hm(mins)} • {cnt} sessões • {streak}d seguidos")
            else:
                lbl_s.config(text=f"{format_hm(mins)} • {cnt} sessões")

        self.draw_chart()
        self._refresh_subject_table()
        self._refresh_history_table(records)

    def _rebuild_legend(self, subjects_list):
        for w in self.legend_frame.winfo_children():
            w.destroy()
        if not subjects_list:
            return
        tk.Label(self.legend_frame, text="Legenda:", font=(FONT_FAMILY, 8, "bold"), fg="#5F6368", bg=COLOR_BG).pack(side=tk.LEFT, padx=(0, 6))
        for subj in subjects_list[:10]:
            col = self.app.get_subject_theme(subj)["bar"]
            item = tk.Frame(self.legend_frame, bg=COLOR_BG)
            item.pack(side=tk.LEFT, padx=(0, 10))
            dot = tk.Canvas(item, width=10, height=10, bg=COLOR_BG, highlightthickness=0)
            dot.create_rectangle(1, 1, 9, 9, fill=col, outline="#888888", width=0.5)
            dot.pack(side=tk.LEFT, padx=(0, 4))
            short = subj if len(subj) <= 16 else subj[:15] + "…"
            tk.Label(item, text=short, font=(FONT_FAMILY, 8), fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT)

    def draw_chart(self):
        c = self.chart_canvas
        c.delete("all")
        self.chart_hitboxes = []
        self.hovered_hb_idx = None

        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50 or h < 50:
            return

        mode = self.chart_mode.get()
        records = self._get_filtered_history() if mode != "subj" else self.app.history
        today = datetime.now().date()

        global_rank = {}
        for r in self.app.history:
            s = r.get("subject", "Geral")
            global_rank[s] = global_rank.get(s, 0) + int(r.get("minutes", 0))

        columns = []
        present_subjects = set()

        if mode == "7d":
            self.lbl_chart_title.config(text=f"Horas Estudadas — Últimos 7 dias ({self.filter_subject.get()})")
            day_map = {today - timedelta(days=i): {} for i in range(6, -1, -1)}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d in day_map:
                    s = r.get("subject", "Geral")
                    day_map[d][s] = day_map[d].get(s, 0) + int(r.get("minutes", 0))
                    present_subjects.add(s)
            for d, smap in day_map.items():
                columns.append((
                    f"{WEEKDAYS_PT[d.weekday()]}\n{d.strftime('%d/%m')}",
                    f"{WEEKDAYS_PT[d.weekday()]}, {d.strftime('%d/%m/%Y')}",
                    smap,
                ))

        elif mode == "30d":
            self.lbl_chart_title.config(text=f"Horas Estudadas — Últimos 30 dias ({self.filter_subject.get()})")
            day_map = {today - timedelta(days=i): {} for i in range(29, -1, -1)}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d in day_map:
                    s = r.get("subject", "Geral")
                    day_map[d][s] = day_map[d].get(s, 0) + int(r.get("minutes", 0))
                    present_subjects.add(s)
            for idx, (d, smap) in enumerate(day_map.items()):
                axis_lbl = d.strftime("%d") if (idx % 2 == 0 or idx == 29) else ""
                columns.append((axis_lbl, d.strftime("%d/%m/%Y"), smap))

        elif mode == "12m":
            self.lbl_chart_title.config(text=f"Horas Estudadas — Últimos 12 meses ({self.filter_subject.get()})")
            month_keys = []
            y, m = today.year, today.month
            for _ in range(12):
                month_keys.append((y, m))
                m -= 1
                if m == 0:
                    m = 12
                    y -= 1
            month_keys.reverse()
            m_map = {k: {} for k in month_keys}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d and (d.year, d.month) in m_map:
                    s = r.get("subject", "Geral")
                    m_map[(d.year, d.month)][s] = m_map[(d.year, d.month)].get(s, 0) + int(r.get("minutes", 0))
                    present_subjects.add(s)
            for (yr, mo), smap in m_map.items():
                columns.append((f"{MONTHS_PT[mo - 1]}\n{str(yr)[2:]}", f"{MONTHS_PT[mo - 1]}/{yr}", smap))

        elif mode == "subj":
            self.lbl_chart_title.config(text="Horas Estudadas — Comparativo por Assunto (Global)")
            s_map = {}
            for r in self.app.history:
                s = r.get("subject", "Geral")
                s_map[s] = s_map.get(s, 0) + int(r.get("minutes", 0))
            for s, mins in sorted(s_map.items(), key=lambda x: x[1], reverse=True)[:10]:
                short = s if len(s) <= 13 else s[:12] + "…"
                columns.append((short, "Total acumulado", {s: mins}))
                present_subjects.add(s)

        sorted_present = sorted(present_subjects, key=lambda s: global_rank.get(s, 0), reverse=True)
        self._rebuild_legend(sorted_present)

        totals_h = [sum(smap.values()) / 60.0 for _, _, smap in columns]
        if not totals_h or max(totals_h) <= 0:
            c.create_text(
                w // 2, h // 2,
                text="Nenhum registro de estudo encontrado para este filtro/período.",
                font=self.app.f_norm, fill=COLOR_TEXT_MUTED
            )
            return

        pad_left, pad_right, pad_top, pad_bottom = 44, 18, 24, 34
        plot_w = max(1, w - pad_left - pad_right)
        plot_h = max(1, h - pad_top - pad_bottom)
        ceil_v = max(1.0, math.ceil(max(totals_h) * 2) / 2.0)

        for s in range(5):
            frac = s / 4
            y = pad_top + plot_h * (1 - frac)
            c.create_line(pad_left, y, w - pad_right, y, fill="#E5E9F0", dash=(2, 2) if s > 0 else ())
            c.create_text(pad_left - 6, y, text=f"{ceil_v * frac:.1f}h", anchor=tk.E, font=(FONT_FAMILY, 8), fill="#5F6368")

        n = len(columns)
        slot_w = plot_w / n
        bar_w = min(48, max(7, slot_w * 0.6))
        th = self.app.get_active_theme()

        for i, (axis_lbl, tip_period, smap) in enumerate(columns):
            cx = pad_left + slot_w * (i + 0.5)
            x0, x1 = cx - bar_w / 2, cx + bar_w / 2
            y_base = pad_top + plot_h
            cur_y = y_base
            total_min = sum(smap.values())

            ordered_subjs = sorted(smap.keys(), key=lambda s: global_rank.get(s, 0), reverse=True)
            for subj in ordered_subjs:
                mins = smap[subj]
                if mins <= 0:
                    continue
                seg_h = max(2.0, (mins / 60.0 / ceil_v) * plot_h)
                y0 = max(pad_top, cur_y - seg_h)
                y1 = cur_y
                bar_col = self.app.get_subject_theme(subj)["bar"]
                c.create_rectangle(x0, y0, x1, y1, fill=bar_col, outline="#FFFFFF", width=1)
                self.chart_hitboxes.append({
                    "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                    "subject": subj, "minutes": mins, "total_minutes": total_min,
                    "period": tip_period, "color": bar_col, "multi": len(ordered_subjs) > 1,
                })
                cur_y = y0

            if total_min > 0:
                val_h = total_min / 60.0
                if mode != "30d" or val_h >= ceil_v * 0.15:
                    txt = f"{val_h:.1f}h" if mode != "30d" else f"{val_h:.1f}"
                    c.create_text(cx, cur_y - 8, text=txt, font=(FONT_FAMILY, 8, "bold"), fill=th["title"])

            if axis_lbl:
                c.create_text(cx, y_base + 15, text=axis_lbl, font=(FONT_FAMILY, 8), fill=COLOR_TEXT, justify=tk.CENTER)

    def _on_chart_motion(self, event):
        c = self.chart_canvas
        hit_idx = None
        for idx in range(len(self.chart_hitboxes) - 1, -1, -1):
            hb = self.chart_hitboxes[idx]
            if hb["x0"] <= event.x <= hb["x1"] and hb["y0"] <= event.y <= hb["y1"]:
                hit_idx = idx
                break

        if hit_idx is None:
            if self.hovered_hb_idx is not None:
                self._on_chart_leave()
            return

        self.hovered_hb_idx = hit_idx
        hb = self.chart_hitboxes[hit_idx]
        c.delete("tooltip")
        c.delete("hover_outline")

        c.create_rectangle(hb["x0"], hb["y0"], hb["x1"], hb["y1"], outline="#202124", width=1.6, tags="hover_outline")

        line1 = hb["subject"]
        line2 = f"{hb['minutes'] / 60:.1f} h ({format_hm(hb['minutes'])})"
        line3 = f"{hb['period']} • Total: {hb['total_minutes'] / 60:.1f} h" if hb["multi"] else hb["period"]

        w = c.winfo_width()
        h = c.winfo_height()
        max_chars = max(len(line1) + 3, len(line2), len(line3))
        box_w = max(145, int(max_chars * 6.8) + 22)
        box_h = 56

        tx = event.x + 14
        ty = event.y - box_h - 10
        if tx + box_w > w - 6:
            tx = event.x - box_w - 14
        if tx < 6:
            tx = 6
        if ty < 6:
            ty = event.y + 14
        if ty + box_h > h - 6:
            ty = max(6, h - box_h - 6)

        c.create_rectangle(tx + 2, ty + 2, tx + box_w + 2, ty + box_h + 2, fill="#CBD5E1", outline="", tags="tooltip")
        c.create_rectangle(tx, ty, tx + box_w, ty + box_h, fill="#1E293B", outline="#475569", width=1, tags="tooltip")
        c.create_rectangle(tx + 9, ty + 9, tx + 19, ty + 19, fill=hb["color"], outline="#FFFFFF", width=0.8, tags="tooltip")
        c.create_text(tx + 25, ty + 14, text=line1, anchor=tk.W, font=(FONT_FAMILY, 9, "bold"), fill="#FFFFFF", tags="tooltip")
        c.create_text(tx + 9, ty + 31, text=line2, anchor=tk.W, font=(FONT_FAMILY, 8, "bold"), fill="#E2E8F0", tags="tooltip")
        c.create_text(tx + 9, ty + 45, text=line3, anchor=tk.W, font=(FONT_FAMILY, 8), fill="#94A3B8", tags="tooltip")

    def _on_chart_leave(self, _event=None):
        self.hovered_hb_idx = None
        self.chart_canvas.delete("tooltip")
        self.chart_canvas.delete("hover_outline")

    def _refresh_subject_table(self):
        for item in self.tree_subj.get_children():
            self.tree_subj.delete(item)

        today = datetime.now().date()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)

        stats = {}
        global_total_min = 0
        for r in self.app.history:
            s = r.get("subject", "Geral")
            mins = int(r.get("minutes", 0))
            d = self._parse_date(r.get("date", ""))
            global_total_min += mins
            if s not in stats:
                stats[s] = {"today": 0, "week": 0, "month": 0, "total": 0, "sessions": 0}
            stats[s]["total"] += mins
            stats[s]["sessions"] += 1
            if d:
                if d == today:
                    stats[s]["today"] += mins
                if d >= week_start:
                    stats[s]["week"] += mins
                if d >= month_start:
                    stats[s]["month"] += mins

        for s, st in sorted(stats.items(), key=lambda x: x[1]["total"], reverse=True):
            share = (st["total"] / global_total_min * 100) if global_total_min else 0.0
            th = self.app.get_subject_theme(s)
            tag_id = f"subj_bg_{self.app.get_subject_color_key(s)}"
            self.tree_subj.tag_configure(tag_id, background=th["card_bg"])
            self.tree_subj.insert(
                "", tk.END, iid=s, tags=(tag_id,),
                values=(
                    s,
                    f"● {th['name']}",
                    f"{st['today'] / 60:.1f} h",
                    f"{st['week'] / 60:.1f} h",
                    f"{st['month'] / 60:.1f} h",
                    f"{st['total'] / 60:.1f} h ({format_hm(st['total'])})",
                    str(st["sessions"]),
                    f"{share:.1f}%",
                ),
            )

    def _on_subject_row_dblclick(self, _event=None):
        sel = self.tree_subj.selection()
        if sel:
            self.filter_subject.set(sel[0])
            self.refresh()

    def _refresh_history_table(self, records):
        for item in self.tree_hist.get_children():
            self.tree_hist.delete(item)

        for r in sorted(records, key=lambda x: x.get("timestamp", ""), reverse=True):
            d_raw = r.get("date", "")
            d_obj = self._parse_date(d_raw)
            d_fmt = d_obj.strftime("%d/%m/%Y") if d_obj else d_raw
            ts = r.get("timestamp", "")
            t_fmt = ts[11:16] if len(ts) >= 16 else "--:--"
            cyc = r.get("cycle")
            stg = r.get("stage", "Manual")
            info = f"Ciclo {cyc} — {stg}" if cyc else stg
            self.tree_hist.insert(
                "", tk.END, iid=r["id"],
                values=(d_fmt, t_fmt, r.get("subject", "Geral"), info, format_hm(int(r.get("minutes", 0)))),
            )

    def open_manual_log_dialog(self):
        top_win = self.winfo_toplevel()
        th = self.app.get_active_theme()
        dlg = tk.Toplevel(top_win)
        dlg.title("Registrar Estudo Manual")
        dlg.geometry("380x250")
        dlg.resizable(False, False)
        dlg.configure(bg=COLOR_BG)
        dlg.transient(top_win)
        dlg.grab_set()

        body = tk.Frame(dlg, bg=COLOR_BG, padx=18, pady=14)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(body, text="Assunto:", font=self.app.f_norm, bg=COLOR_BG).pack(anchor=tk.W)
        subj_var = tk.StringVar(value=self.app.current_subject_var.get() or "Geral")
        ttk.Combobox(body, textvariable=subj_var, values=self.app.get_all_known_subjects()).pack(fill=tk.X, pady=(2, 8))

        tk.Label(body, text="Data (AAAA-MM-DD):", font=self.app.f_norm, bg=COLOR_BG).pack(anchor=tk.W)
        date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(body, textvariable=date_var, font=self.app.f_norm).pack(fill=tk.X, pady=(2, 8))

        tk.Label(body, text="Duração (em minutos):", font=self.app.f_norm, bg=COLOR_BG).pack(anchor=tk.W)
        min_var = tk.StringVar(value="60")
        tk.Entry(body, textvariable=min_var, font=self.app.f_norm).pack(fill=tk.X, pady=(2, 12))

        def save_manual():
            subj = subj_var.get().strip() or "Geral"
            d_str = date_var.get().strip()
            try:
                datetime.strptime(d_str, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror("Data inválida", "Use o formato AAAA-MM-DD (ex: 2025-12-05).", parent=dlg)
                return
            try:
                mins = int(min_var.get().strip())
                if mins <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Duração inválida", "Informe um número inteiro de minutos maior que zero.", parent=dlg)
                return

            self.app.register_subject_name(subj)
            now_time = datetime.now().strftime("%H:%M:%S")
            self.app.history.append({
                "id": uuid.uuid4().hex,
                "timestamp": f"{d_str}T{now_time}",
                "date": d_str,
                "minutes": mins,
                "subject": subj,
                "cycle": None,
                "stage": "Registro manual",
                "source": "manual",
            })
            self.app.save_history()
            self.app.save_data()
            self.refresh()
            dlg.destroy()

        row_b = tk.Frame(body, bg=COLOR_BG)
        row_b.pack(fill=tk.X)
        self._make_btn(row_b, "Salvar", save_manual, th["header"], "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(row_b, "Cancelar", dlg.destroy, th["btn_sec"], COLOR_TEXT).pack(side=tk.RIGHT)

    def delete_selected_record(self):
        sel = self.tree_hist.selection()
        if not sel:
            messagebox.showinfo("Aviso", "Selecione um registro na tabela para excluir.", parent=self.winfo_toplevel())
            return
        rec_id = sel[0]
        if messagebox.askyesno("Excluir Registro", "Deseja remover permanentemente este registro do histórico?", parent=self.winfo_toplevel()):
            self.app.history = [r for r in self.app.history if r["id"] != rec_id]
            for s in self.app.data["steps"]:
                if s.get("history_id") == rec_id:
                    s["history_id"] = None
            self.app.save_history()
            self.app.save_data()
            self.refresh()

    def export_csv(self):
        records = self._get_filtered_history()
        if not records:
            messagebox.showinfo("Aviso", "Não há registros para exportar.", parent=self.winfo_toplevel())
            return
        fpath = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Exportar Histórico CSV",
            defaultextension=".csv",
            initialfile="historico_estudos.csv",
            filetypes=[("CSV", "*.csv")],
        )
        if not fpath:
            return
        with open(fpath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Data", "Timestamp", "Assunto", "Ciclo", "Etapa", "Minutos", "Horas"])
            for r in sorted(records, key=lambda x: x.get("timestamp", ""), reverse=True):
                mins = int(r.get("minutes", 0))
                writer.writerow([
                    r.get("date", ""), r.get("timestamp", ""), r.get("subject", "Geral"),
                    r.get("cycle", ""), r.get("stage", ""), mins, f"{mins / 60:.2f}",
                ])
        messagebox.showinfo("Exportado", f"Histórico salvo em:\n{fpath}", parent=self.winfo_toplevel())


# ==============================================================================
# APLICAÇÃO PRINCIPAL
# ==============================================================================
class CicloEstudosApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CEP — Ciclo de Estudos")
        self.root.geometry("1190x790")
        self.root.minsize(980, 650)
        self.root.configure(bg=COLOR_BG)
        self._set_app_icon()

        ensure_builtin_sounds()
        self.data = self.load_data()
        self.history = self.load_history()
        self._migrate_initial_history_if_needed()
        self._ensure_all_subject_colors()

        self.row_widgets = []
        self.summary_widgets = {}
        self.summary_total_widgets = {}
        self.hdr_left_labels = []
        self.hdr_summary_labels = []
        self.active_edit = None
        self._note_save_after_id = None
        self.global_note_open = False

        settings = self.data["settings"]
        timer_cfg = self.data["timer"]
        self.timer_running = False
        self.timer_after_id = None
        self.tick_save_counter = 0

        self.in_transition = False
        self.transition_seconds_left = 0
        self.transition_next_index = None

        self.auto_complete_timer = tk.BooleanVar(value=settings.get("auto_complete", True))
        self.auto_advance_timer = tk.BooleanVar(value=settings.get("auto_advance", True))
        self.current_subject_var = tk.StringVar(value=self.data.get("current_subject", "Geral"))

        steps = self.data["steps"]
        saved_idx = timer_cfg.get("step_index")
        if saved_idx is not None and 0 <= saved_idx < len(steps):
            self.timer_step_index = saved_idx
            self.timer_seconds_left = max(0, int(timer_cfg.get("seconds_left", steps[saved_idx]["duration"] * 60)))
        else:
            self.timer_step_index = self._find_first_pending_index()
            self.timer_seconds_left = steps[self.timer_step_index]["duration"] * 60 if self.timer_step_index is not None else 0

        self._init_fonts()
        self._build_ui()
        self.rebuild_tables_full()
        self.apply_active_theme()
        self.update_kpis()
        self.update_timer_label()
        self.update_transition_checkbox_label()
        self._update_global_note_header()
        self.stats_panel.refresh()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        if not self.data["settings"].get("tutorial_seen", False):
            self.root.after(300, lambda: self.open_tutorial(first_run=True))

    def _set_app_icon(self):
        try:
            png_file = resource_path("cep_icon.png")
            if os.path.isfile(png_file):
                self._app_icon = tk.PhotoImage(file=png_file)
                self.root.iconphoto(True, self._app_icon)
            if IS_WINDOWS:
                ico_file = resource_path("cep_icon.ico")
                if os.path.isfile(ico_file):
                    self.root.iconbitmap(ico_file)
        except Exception:
            pass

    def _init_fonts(self):
        self.f_title = tkfont.Font(family=FONT_FAMILY, size=18, weight="bold")
        self.f_card_title = tkfont.Font(family=FONT_FAMILY, size=9)
        self.f_card_val = tkfont.Font(family=FONT_FAMILY, size=16, weight="bold")
        self.f_card_sub = tkfont.Font(family=FONT_FAMILY, size=9)
        self.f_tbl_hdr = tkfont.Font(family=FONT_FAMILY, size=10, weight="bold")
        self.f_norm = tkfont.Font(family=FONT_FAMILY, size=10)
        self.f_bold = tkfont.Font(family=FONT_FAMILY, size=10, weight="bold")
        self.f_italic = tkfont.Font(family=FONT_FAMILY, size=10, slant="italic")
        self.f_strike = tkfont.Font(family=FONT_FAMILY, size=10, overstrike=True)
        self.f_strike_italic = tkfont.Font(family=FONT_FAMILY, size=10, slant="italic", overstrike=True)
        self.f_note = tkfont.Font(family=FONT_FAMILY, size=9)

    # ---- Sistema de Cores Pastéis por Assunto ----
    def _pick_random_color_key(self) -> str:
        used = set(self.data.setdefault("subject_colors", {}).values())
        unused = [k for k in PALETTE_KEYS if k not in used]
        pool = unused if unused else PALETTE_KEYS
        return random.choice(pool)

    def _ensure_all_subject_colors(self):
        sc = self.data.setdefault("subject_colors", {})
        if "Geral" not in sc or sc["Geral"] not in PASTEL_THEMES:
            sc["Geral"] = "azul_sereno"
        changed = False
        for subj in self.get_all_known_subjects():
            if subj not in sc or sc[subj] not in PASTEL_THEMES:
                sc[subj] = self._pick_random_color_key()
                changed = True
        if changed:
            self.save_data()

    def get_subject_color_key(self, subject: str) -> str:
        subj = (subject or "Geral").strip() or "Geral"
        sc = self.data.setdefault("subject_colors", {})
        if subj not in sc or sc[subj] not in PASTEL_THEMES:
            sc[subj] = "azul_sereno" if subj == "Geral" else self._pick_random_color_key()
        return sc[subj]

    def get_subject_theme(self, subject: str) -> dict:
        return PASTEL_THEMES[self.get_subject_color_key(subject)]

    def get_active_subject(self) -> str:
        if hasattr(self, "timer_step_index") and self.timer_step_index is not None and 0 <= self.timer_step_index < len(self.data["steps"]):
            cyc = self.data["steps"][self.timer_step_index]["cycle"]
            return self.get_cycle_subject(cyc)
        if hasattr(self, "current_subject_var"):
            return self.current_subject_var.get().strip() or "Geral"
        return self.data.get("current_subject", "Geral")

    def get_active_theme(self) -> dict:
        return self.get_subject_theme(self.get_active_subject())

    def apply_active_theme(self):
        th = self.get_active_theme()

        self.lbl_app_title.config(fg=th["title"])
        self.app_title_line.config(bg=th["title"])

        self.btn_add_cycle.config(bg=th["header"], activebackground=th["header"])
        for btn in self.sec_top_buttons:
            btn.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        self.btn_help.config(bg=th["btn_sec"], activebackground=th["btn_sec"], fg=th["title"])

        for card, lbl_t, lbl_v, lbl_s in self.kpi_cards_main:
            card.config(bg=th["card_bg"], highlightbackground=th["border"])
            lbl_t.config(bg=th["card_bg"])
            lbl_v.config(bg=th["card_bg"], fg=th["title"])
            if lbl_s:
                lbl_s.config(bg=th["card_bg"])
        self._draw_progress_bar()

        self.left_wrap.config(highlightbackground=th["border"])
        self.hdr_left.config(bg=th["header"])
        for lbl in self.hdr_left_labels:
            lbl.config(bg=th["header"])

        for i in range(len(self.row_widgets)):
            self.update_row_visual(i)

        self.subj_bar.config(bg=th["card_bg"], highlightbackground=th["border"])
        self.lbl_subj_hdr.config(bg=th["card_bg"], fg=th["title"])
        self.subj_row.config(bg=th["card_bg"])
        self.btn_apply_all.config(bg=th["header"], activebackground=th["header"])
        self._update_subject_swatch_btn()

        self.summary_box.config(highlightbackground=th["border"])
        for lbl in self.hdr_summary_labels:
            lbl.config(bg=th["header"])
        self.update_summary_values()

        # Bloco discreto de anotações do ciclo completo
        self.global_note_wrap.config(bg=th["card_bg"], highlightbackground=th["border"])
        self.global_note_hdr.config(bg=th["card_bg"])
        self.lbl_global_note_toggle.config(bg=th["card_bg"], fg=th["title"])
        self.global_note_drawer.config(bg=th["card_bg"])
        self.global_note_actions.config(bg=th["card_bg"])
        self.btn_global_note_clear.config(bg=th["card_bg"], activebackground=th["card_bg"])
        self.btn_global_note_hide.config(bg=th["card_bg"], activebackground=th["card_bg"], fg=th["title"])

        # Barra do Timer
        self.timer_bar.config(bg=th["card_bg"], highlightbackground=th["border"])
        self.lbl_timer_prefix.config(bg=th["card_bg"], fg=th["title"])
        self.lbl_timer_step.config(bg=th["card_bg"])
        self.clock_box.config(bg=th["card_bg"])
        self.lbl_timer_clock.config(bg=th["card_bg"])
        self.btn_timer_toggle.config(bg=th["header"], activebackground=th["header"])
        self.btn_timer_reset.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        self.btn_timer_skip.config(bg=th["btn_sec"], activebackground=th["btn_sec"])
        self.chk_auto_advance.config(bg=th["card_bg"], activebackground=th["card_bg"])
        self.chk_auto_complete.config(bg=th["card_bg"], activebackground=th["card_bg"])
        self.update_timer_label()

        if hasattr(self, "stats_panel"):
            if self.stats_panel.filter_subject.get() == "Todos os assuntos (Global)":
                self.stats_panel.apply_theme(th)

    def _update_subject_swatch_btn(self):
        subj = self.current_subject_var.get().strip() or "Geral"
        col = self.get_subject_theme(subj)["bar"]
        self.btn_color_swatch.config(bg=col, activebackground=col)

    def open_color_picker(self, initial_subject: str = None):
        win = tk.Toplevel(self.root)
        win.title("Cores Pastéis dos Assuntos")
        win.geometry("500x360")
        win.resizable(False, False)
        win.configure(bg=COLOR_BG)
        win.transient(self.root)
        win.grab_set()

        all_subjs = self.get_all_known_subjects()
        default_s = initial_subject or self.current_subject_var.get().strip() or "Geral"
        if default_s not in all_subjs:
            all_subjs.append(default_s)
        subj_var = tk.StringVar(value=default_s)

        body = tk.Frame(win, bg=COLOR_BG, padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        th = self.get_active_theme()
        tk.Label(body, text="Personalizar Cor Pastel por Assunto", font=self.f_bold, fg=th["title"], bg=COLOR_BG).pack(anchor=tk.W, pady=(0, 10))

        sel_row = tk.Frame(body, bg=COLOR_BG)
        sel_row.pack(fill=tk.X, pady=(0, 12))
        tk.Label(sel_row, text="Assunto:", font=self.f_norm, fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT, padx=(0, 8))
        cb = ttk.Combobox(sel_row, textvariable=subj_var, values=all_subjs, state="readonly", width=24)
        cb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        swatch_cards = {}

        def refresh_highlights():
            cur_key = self.get_subject_color_key(subj_var.get())
            for k, (frm, lbl) in swatch_cards.items():
                if k == cur_key:
                    frm.config(highlightbackground="#202124", highlightthickness=2.5)
                    lbl.config(font=self.f_bold)
                else:
                    frm.config(highlightbackground=PASTEL_THEMES[k]["border"], highlightthickness=1)
                    lbl.config(font=self.f_card_sub)

        def select_color(color_key: str):
            s = subj_var.get().strip() or "Geral"
            self.register_subject_name(s)
            self.data["subject_colors"][s] = color_key
            self.save_data()
            refresh_highlights()
            self.apply_active_theme()
            self.stats_panel.refresh()

        def pick_random():
            cur = self.get_subject_color_key(subj_var.get())
            choices = [k for k in PALETTE_KEYS if k != cur]
            select_color(random.choice(choices))

        self._make_btn(sel_row, "🎲 Aleatória", pick_random, th["btn_sec"], COLOR_TEXT).pack(side=tk.RIGHT)
        cb.bind("<<ComboboxSelected>>", lambda _e: refresh_highlights())

        grid = tk.Frame(body, bg=COLOR_BG)
        grid.pack(fill=tk.BOTH, expand=True, pady=(0, 12))
        for col_i in range(2):
            grid.columnconfigure(col_i, weight=1, uniform="cp")

        for idx, k in enumerate(PALETTE_KEYS):
            p = PASTEL_THEMES[k]
            r, c_i = divmod(idx, 2)
            frm = tk.Frame(grid, bg=p["card_bg"], highlightbackground=p["border"], highlightthickness=1, padx=8, pady=6, cursor="hand2")
            frm.grid(row=r, column=c_i, sticky="ew", padx=4, pady=4)

            chip = tk.Canvas(frm, width=22, height=22, bg=p["card_bg"], highlightthickness=0, cursor="hand2")
            chip.create_rectangle(2, 2, 20, 20, fill=p["bar"], outline=p["header"], width=1.4)
            chip.pack(side=tk.LEFT, padx=(0, 8))

            lbl = tk.Label(frm, text=p["name"], font=self.f_card_sub, fg=p["title"], bg=p["card_bg"], cursor="hand2")
            lbl.pack(side=tk.LEFT)

            for w_click in (frm, chip, lbl):
                w_click.bind("<Button-1>", lambda _e, ck=k: select_color(ck))

            swatch_cards[k] = (frm, lbl)

        refresh_highlights()

        footer = tk.Frame(body, bg=COLOR_BG)
        footer.pack(fill=tk.X)
        self._make_btn(footer, "Fechar", win.destroy, th["header"], "#FFFFFF").pack(side=tk.RIGHT)

    def get_cycle_config(self) -> dict:
        cfg = dict(DEFAULT_CYCLE_CONFIG)
        cfg.update(self.data.setdefault("settings", {}).get("cycle_config", {}))
        return cfg

    def get_transition_seconds(self) -> int:
        return max(0, int(self.get_cycle_config().get("transition_sec", 15)))

    def _find_first_pending_index(self, start_from: int = 0):
        steps = self.data["steps"]
        for i in range(start_from, len(steps)):
            if not steps[i]["done"]:
                return i
        for i in range(0, min(start_from, len(steps))):
            if not steps[i]["done"]:
                return i
        return 0 if steps else None

    def load_data(self):
        base = default_data()
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and isinstance(loaded.get("steps"), list) and loaded["steps"]:
                    base["steps"] = [
                        {
                            "cycle": int(s.get("cycle", 1)),
                            "stage": str(s.get("stage", "Etapa")),
                            "type": str(s.get("type", "Estudo")),
                            "duration": max(1, int(s.get("duration", 60))),
                            "done": bool(s.get("done", False)),
                            "history_id": s.get("history_id"),
                            "note": str(s.get("note", "")),
                        }
                        for s in loaded["steps"]
                    ]
                if isinstance(loaded.get("cycle_subjects"), dict):
                    base["cycle_subjects"] = {str(k): str(v) for k, v in loaded["cycle_subjects"].items()}
                else:
                    cycles = sorted(set(s["cycle"] for s in base["steps"]))
                    base["cycle_subjects"] = {str(c): "Geral" for c in cycles}

                if isinstance(loaded.get("cycle_notes"), dict):
                    base["cycle_notes"] = {str(k): str(v) for k, v in loaded["cycle_notes"].items()}
                if isinstance(loaded.get("global_note"), str):
                    base["global_note"] = loaded["global_note"]

                if isinstance(loaded.get("saved_subjects"), list) and loaded["saved_subjects"]:
                    base["saved_subjects"] = [str(x) for x in loaded["saved_subjects"]]
                if isinstance(loaded.get("subject_colors"), dict):
                    base["subject_colors"].update({str(k): str(v) for k, v in loaded["subject_colors"].items()})
                if isinstance(loaded.get("current_subject"), str) and loaded["current_subject"].strip():
                    base["current_subject"] = loaded["current_subject"].strip()
                if isinstance(loaded.get("settings"), dict):
                    loaded_cfg = loaded["settings"].get("cycle_config")
                    base["settings"].update(loaded["settings"])
                    merged_cfg = dict(DEFAULT_CYCLE_CONFIG)
                    if isinstance(loaded_cfg, dict):
                        merged_cfg.update(loaded_cfg)
                    base["settings"]["cycle_config"] = merged_cfg
                if isinstance(loaded.get("timer"), dict):
                    base["timer"].update(loaded["timer"])
                else:
                    first_pending = next((i for i, s in enumerate(base["steps"]) if not s["done"]), 0)
                    base["timer"]["step_index"] = first_pending
                    base["timer"]["seconds_left"] = base["steps"][first_pending]["duration"] * 60
            except Exception:
                pass
        return base

    def load_history(self):
        if os.path.exists(HISTORY_FILE):
            try:
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, list):
                    return loaded
            except Exception:
                pass
        return []

    def _migrate_initial_history_if_needed(self):
        if os.path.exists(HISTORY_FILE):
            return
        now = datetime.now()
        imported = False
        for s in self.data["steps"]:
            if s["done"] and s["type"] == "Estudo" and not s.get("history_id"):
                rec_id = uuid.uuid4().hex
                subj = self.get_cycle_subject(s["cycle"])
                self.history.append({
                    "id": rec_id,
                    "timestamp": now.isoformat(timespec="seconds"),
                    "date": now.strftime("%Y-%m-%d"),
                    "minutes": int(s["duration"]),
                    "subject": subj,
                    "cycle": s["cycle"],
                    "stage": s["stage"],
                    "source": "import",
                })
                s["history_id"] = rec_id
                imported = True
        if imported:
            self.save_history()
            self.save_data()

    def save_data(self):
        if hasattr(self, "auto_complete_timer"):
            self.data["settings"]["auto_complete"] = self.auto_complete_timer.get()
        if hasattr(self, "auto_advance_timer"):
            self.data["settings"]["auto_advance"] = self.auto_advance_timer.get()
        if hasattr(self, "in_transition"):
            if self.in_transition and self.transition_next_index is not None and 0 <= self.transition_next_index < len(self.data["steps"]):
                self.data["timer"]["step_index"] = self.transition_next_index
                self.data["timer"]["seconds_left"] = self.data["steps"][self.transition_next_index]["duration"] * 60
            else:
                self.data["timer"]["step_index"] = self.timer_step_index
                self.data["timer"]["seconds_left"] = self.timer_seconds_left
        if hasattr(self, "current_subject_var"):
            self.data["current_subject"] = self.current_subject_var.get().strip() or "Geral"
        atomic_write_json(DATA_FILE, self.data)

    def _schedule_note_save(self):
        if self._note_save_after_id:
            self.root.after_cancel(self._note_save_after_id)
        self._note_save_after_id = self.root.after(400, self._flush_note_save)

    def _flush_note_save(self):
        self._note_save_after_id = None
        self.save_data()

    def save_history(self):
        atomic_write_json(HISTORY_FILE, self.history)

    def get_cycle_subject(self, cycle_num: int) -> str:
        return self.data.setdefault("cycle_subjects", {}).get(str(cycle_num), "Geral")

    def get_cycle_note(self, cycle_num: int) -> str:
        return self.data.setdefault("cycle_notes", {}).get(str(cycle_num), "")

    def get_all_known_subjects(self):
        subjs = set(self.data.get("saved_subjects", ["Geral"]))
        for v in self.data.get("cycle_subjects", {}).values():
            if v:
                subjs.add(v)
        for h in self.history:
            if h.get("subject"):
                subjs.add(h["subject"])
        return sorted(subjs, key=lambda s: s.lower())

    def register_subject_name(self, name: str):
        name = name.strip() or "Geral"
        saved = self.data.setdefault("saved_subjects", ["Geral"])
        if name not in saved:
            saved.append(name)
        sc = self.data.setdefault("subject_colors", {})
        if name not in sc or sc[name] not in PASTEL_THEMES:
            sc[name] = "azul_sereno" if name == "Geral" else self._pick_random_color_key()
        if hasattr(self, "cb_default_subject"):
            self.cb_default_subject["values"] = self.get_all_known_subjects()

    def _record_step_history(self, step: dict, source: str = "manual"):
        if step["type"] != "Estudo" or step.get("history_id"):
            return
        now = datetime.now()
        rec_id = uuid.uuid4().hex
        subj = self.get_cycle_subject(step["cycle"])
        self.register_subject_name(subj)
        self.history.append({
            "id": rec_id,
            "timestamp": now.isoformat(timespec="seconds"),
            "date": now.strftime("%Y-%m-%d"),
            "minutes": int(step["duration"]),
            "subject": subj,
            "cycle": step["cycle"],
            "stage": step["stage"],
            "source": source,
        })
        step["history_id"] = rec_id
        self.save_history()

    def _remove_step_history(self, step: dict):
        rec_id = step.get("history_id")
        if rec_id:
            self.history = [r for r in self.history if r["id"] != rec_id]
            step["history_id"] = None
            self.save_history()

    def _sync_cycle_subject_in_history(self, cycle_num: int, new_subject: str):
        linked_ids = {
            s.get("history_id") for s in self.data["steps"]
            if s["cycle"] == cycle_num and s.get("history_id")
        }
        if not linked_ids:
            return
        changed = False
        for r in self.history:
            if r["id"] in linked_ids:
                r["subject"] = new_subject
                changed = True
        if changed:
            self.save_history()

    def _refresh_stats_if_visible(self):
        if hasattr(self, "stats_panel"):
            self.stats_panel.refresh()

    def open_tutorial(self, first_run: bool = False):
        TutorialDialog(self.root, self, first_run=first_run)

    def on_close(self):
        self.stop_timer(save=False)
        if self._note_save_after_id:
            self.root.after_cancel(self._note_save_after_id)
            self._note_save_after_id = None
        self.save_data()
        self.save_history()
        self.root.destroy()

    def _build_ui(self):
        th = self.get_active_theme()
        style = ttk.Style()
        try:
            style.configure("Main.TNotebook.Tab", font=(FONT_FAMILY, 10, "bold"), padding=[14, 6])
        except Exception:
            pass

        outer = tk.Frame(self.root, bg=COLOR_BG)
        outer.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(outer, style="Main.TNotebook")
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 0))

        self.tab_cycles = tk.Frame(self.notebook, bg=COLOR_BG)
        self.stats_panel = StatsPanel(self.notebook, self)

        self.notebook.add(self.tab_cycles, text="  📋 Ciclos de Estudo  ")
        self.notebook.add(self.stats_panel, text="  📊 Estatísticas e Histórico  ")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # ---- Aba 1: Ciclos de Estudo ----
        main = tk.Frame(self.tab_cycles, bg=COLOR_BG, padx=16, pady=12)
        main.pack(fill=tk.BOTH, expand=True)

        top_bar = tk.Frame(main, bg=COLOR_BG)
        top_bar.pack(fill=tk.X)

        self.lbl_app_title = tk.Label(
            top_bar, text="Ciclo de Estudos — Controle e Progresso",
            font=self.f_title, fg=th["title"], bg=COLOR_BG
        )
        self.lbl_app_title.pack(side=tk.LEFT)

        btn_frame = tk.Frame(top_bar, bg=COLOR_BG)
        btn_frame.pack(side=tk.RIGHT)

        self.btn_add_cycle = self._make_btn(btn_frame, "+ Ciclo", self.add_cycle, th["header"], "#FFFFFF")
        self.btn_add_cycle.pack(side=tk.LEFT, padx=3)

        self.sec_top_buttons = []
        for lbl, cmd in [
            ("- Ciclo", self.remove_last_cycle),
            ("⚙️ Configurar", self.open_cycle_settings),
            ("🔊 Sons", self.open_sound_settings),
            ("Resetar Progresso", self.reset_progress),
        ]:
            b = self._make_btn(btn_frame, lbl, cmd, th["btn_sec"], COLOR_TEXT)
            b.pack(side=tk.LEFT, padx=3)
            self.sec_top_buttons.append(b)

        self.btn_help = self._make_btn(btn_frame, "❓ Ajuda", lambda: self.open_tutorial(first_run=False), th["btn_sec"], th["title"])
        self.btn_help.pack(side=tk.LEFT, padx=(3, 0))

        self.app_title_line = tk.Frame(main, bg=th["title"], height=2)
        self.app_title_line.pack(fill=tk.X, pady=(6, 12))

        # KPI Cards
        kpi_frame = tk.Frame(main, bg=COLOR_BG)
        kpi_frame.pack(fill=tk.X, pady=(0, 12))
        kpi_frame.columnconfigure(0, weight=3)
        kpi_frame.columnconfigure(1, weight=2)
        kpi_frame.columnconfigure(2, weight=2)
        kpi_frame.columnconfigure(3, weight=3)

        self.kpi_cards_main = []

        c1 = self._make_card(kpi_frame, 0, padx=(0, 6), th=th)
        t1 = tk.Label(c1, text="Progresso Geral", font=self.f_card_title, fg="#444", bg=th["card_bg"])
        t1.pack(pady=(8, 2))
        self.lbl_prog_pct = tk.Label(c1, text="0.0%", font=self.f_card_val, fg=th["title"], bg=th["card_bg"])
        self.lbl_prog_pct.pack(pady=(0, 6))
        self.prog_canvas = tk.Canvas(c1, height=16, bg="#E2E8F0", highlightthickness=0)
        self.prog_canvas.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.prog_canvas.bind("<Configure>", lambda _e: self._draw_progress_bar())
        self.kpi_cards_main.append((c1, t1, self.lbl_prog_pct, None))

        c2 = self._make_card(kpi_frame, 1, padx=(0, 6), th=th)
        t2 = tk.Label(c2, text="Ciclos Concluídos", font=self.f_card_title, fg="#444", bg=th["card_bg"])
        t2.pack(pady=(8, 2))
        self.lbl_cycles_done = tk.Label(c2, text="0 / 4", font=self.f_card_val, fg=th["title"], bg=th["card_bg"])
        self.lbl_cycles_done.pack()
        self.lbl_steps_done = tk.Label(c2, text="Etapas: 0 / 24", font=self.f_card_sub, fg="#5F6368", bg=th["card_bg"])
        self.lbl_steps_done.pack(pady=(2, 8))
        self.kpi_cards_main.append((c2, t2, self.lbl_cycles_done, self.lbl_steps_done))

        c3 = self._make_card(kpi_frame, 2, padx=(0, 12), th=th)
        t3 = tk.Label(c3, text="Horas Estudadas", font=self.f_card_title, fg="#444", bg=th["card_bg"])
        t3.pack(pady=(8, 2))
        self.lbl_hours_done = tk.Label(c3, text="0.0 h", font=self.f_card_val, fg=th["title"], bg=th["card_bg"])
        self.lbl_hours_done.pack()
        self.lbl_hours_total = tk.Label(c3, text="de 12.0 h de estudo", font=self.f_card_sub, fg="#5F6368", bg=th["card_bg"])
        self.lbl_hours_total.pack(pady=(2, 8))
        self.kpi_cards_main.append((c3, t3, self.lbl_hours_done, self.lbl_hours_total))

        c4 = self._make_card(kpi_frame, 3, padx=(0, 0), th=th)
        t4 = tk.Label(c4, text="Tempo Total Planejado", font=self.f_card_title, fg="#444", bg=th["card_bg"])
        t4.pack(pady=(8, 2))
        self.lbl_planned_total = tk.Label(c4, text="14h 16min", font=self.f_card_val, fg=th["title"], bg=th["card_bg"])
        self.lbl_planned_total.pack()
        self.lbl_planned_sub = tk.Label(c4, text="12h estudo + 2h 16min pausas", font=self.f_card_sub, fg="#5F6368", bg=th["card_bg"])
        self.lbl_planned_sub.pack(pady=(2, 8))
        self.kpi_cards_main.append((c4, t4, self.lbl_planned_total, self.lbl_planned_sub))

        # Área central
        content = tk.Frame(main, bg=COLOR_BG)
        content.pack(fill=tk.BOTH, expand=True)

        self.left_wrap = tk.Frame(content, bg=COLOR_BG, highlightbackground=th["border"], highlightthickness=1)
        self.left_wrap.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))

        self.hdr_left = tk.Frame(self.left_wrap, bg=th["header"])
        self.hdr_left.pack(fill=tk.X)
        cols = [
            ("Ciclo", tk.W, 2),
            ("Etapa", tk.W, 3),
            ("Tipo", tk.W, 2),
            ("Duração (min)", tk.CENTER, 2),
            ("Concluído", tk.CENTER, 2),
            ("Ações", tk.CENTER, 2),
        ]
        self.hdr_left_labels = []
        for idx, (text, anchor, wt) in enumerate(cols):
            self.hdr_left.columnconfigure(idx, weight=wt, uniform="left_tbl")
            lbl = tk.Label(self.hdr_left, text=text, font=self.f_tbl_hdr, fg="#FFFFFF", bg=th["header"], anchor=anchor, padx=8, pady=7)
            lbl.grid(row=0, column=idx, sticky="ew")
            self.hdr_left_labels.append(lbl)

        scroll_box = tk.Frame(self.left_wrap, bg=COLOR_BG)
        scroll_box.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(scroll_box, bg=COLOR_BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(scroll_box, orient="vertical", command=self.canvas.yview)
        self.table_body = tk.Frame(self.canvas, bg=COLOR_BG)

        self.canvas_win = self.canvas.create_window((0, 0), window=self.table_body, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.table_body.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width))

        self.root.bind_all("<Button-4>", self._on_mousewheel_up)
        self.root.bind_all("<Button-5>", self._on_mousewheel_down)
        self.root.bind_all("<MouseWheel>", self._on_mousewheel_win)

        # ---- DIREITA: Assunto + Resumo por Ciclo + Anotação do Ciclo Completo ----
        right_wrap = tk.Frame(content, bg=COLOR_BG, width=470)
        right_wrap.pack(side=tk.RIGHT, fill=tk.Y)
        right_wrap.pack_propagate(False)

        self.subj_bar = tk.Frame(right_wrap, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1, padx=10, pady=8)
        self.subj_bar.pack(fill=tk.X, pady=(0, 10))

        self.lbl_subj_hdr = tk.Label(self.subj_bar, text="Assunto e cor dos ciclos:", font=self.f_bold, fg=th["title"], bg=th["card_bg"])
        self.lbl_subj_hdr.pack(anchor=tk.W, pady=(0, 4))

        self.subj_row = tk.Frame(self.subj_bar, bg=th["card_bg"])
        self.subj_row.pack(fill=tk.X)

        self.btn_color_swatch = tk.Button(
            self.subj_row, text="🎨", command=lambda: self.open_color_picker(self.current_subject_var.get()),
            bg=th["bar"], activebackground=th["bar"], fg="#202124", relief=tk.FLAT,
            font=self.f_card_sub, padx=7, pady=3, cursor="hand2"
        )
        self.btn_color_swatch.pack(side=tk.LEFT, padx=(0, 6))

        self.cb_default_subject = ttk.Combobox(self.subj_row, textvariable=self.current_subject_var, values=self.get_all_known_subjects())
        self.cb_default_subject.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.cb_default_subject.bind("<Return>", lambda _e: self.apply_subject_to_all_cycles())
        self.cb_default_subject.bind("<<ComboboxSelected>>", lambda _e: self._update_subject_swatch_btn())

        self.btn_apply_all = self._make_btn(self.subj_row, "Aplicar a todos", self.apply_subject_to_all_cycles, th["header"], "#FFFFFF")
        self.btn_apply_all.pack(side=tk.RIGHT)

        self.summary_box = tk.Frame(right_wrap, bg=COLOR_BG, highlightbackground=th["border"], highlightthickness=1)
        self.summary_box.pack(fill=tk.X)

        # ---- Sanfona discreta: Anotações do ciclo completo ----
        self.global_note_wrap = tk.Frame(right_wrap, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1)
        self.global_note_wrap.pack(fill=tk.X, pady=(10, 0))

        self.global_note_hdr = tk.Frame(self.global_note_wrap, bg=th["card_bg"], padx=10, pady=6, cursor="hand2")
        self.global_note_hdr.pack(fill=tk.X)
        self.lbl_global_note_toggle = tk.Label(
            self.global_note_hdr, text="▸ Anotações do ciclo completo", font=self.f_card_sub,
            fg=th["title"], bg=th["card_bg"], anchor=tk.W, cursor="hand2"
        )
        self.lbl_global_note_toggle.pack(fill=tk.X)
        self.global_note_hdr.bind("<Button-1>", self.toggle_global_note)
        self.lbl_global_note_toggle.bind("<Button-1>", self.toggle_global_note)

        self.global_note_drawer = tk.Frame(self.global_note_wrap, bg=th["card_bg"], padx=10, pady=6)
        self.txt_global_note = tk.Text(
            self.global_note_drawer, height=4, wrap=tk.WORD, font=self.f_note,
            bg="#FFFFFF", fg=COLOR_TEXT, relief=tk.SOLID, bd=1, padx=6, pady=4
        )
        self.txt_global_note.insert("1.0", self.data.get("global_note", ""))
        self.txt_global_note.pack(fill=tk.X, pady=(2, 4))
        self.txt_global_note.bind("<KeyRelease>", self._on_global_note_change)
        self.txt_global_note.bind("<FocusOut>", lambda _e: self._flush_note_save())

        self.global_note_actions = tk.Frame(self.global_note_drawer, bg=th["card_bg"])
        self.global_note_actions.pack(fill=tk.X)
        self.btn_global_note_clear = tk.Button(
            self.global_note_actions, text="Limpar", command=self._clear_global_note,
            bg=th["card_bg"], activebackground=th["card_bg"], fg="#666666", relief=tk.FLAT,
            font=(FONT_FAMILY, 8), cursor="hand2", padx=4, pady=0
        )
        self.btn_global_note_clear.pack(side=tk.LEFT)
        self.btn_global_note_hide = tk.Button(
            self.global_note_actions, text="▲ Recolher", command=self.toggle_global_note,
            bg=th["card_bg"], activebackground=th["card_bg"], fg=th["title"], relief=tk.FLAT,
            font=(FONT_FAMILY, 8, "bold"), cursor="hand2", padx=4, pady=0
        )
        self.btn_global_note_hide.pack(side=tk.RIGHT)

        tk.Label(
            right_wrap,
            text="Dicas:\n• Clique em '✎' em qualquer etapa ou ciclo para anotar onde parou\n  (ex.: vídeo 14, página 82). Clique novamente para ocultar.\n• Clique na duração ou no relógio do timer para ajuste fino.",
            font=self.f_card_sub, fg="#5F6368", bg=COLOR_BG, justify=tk.LEFT
        ).pack(anchor=tk.W, pady=(10, 0))

        # ---- RODAPÉ FIXO: Timer Integrado ----
        timer_wrap = tk.Frame(outer, bg=COLOR_BG, padx=12, pady=10)
        timer_wrap.pack(fill=tk.X)

        self.timer_bar = tk.Frame(timer_wrap, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1, padx=12, pady=8)
        self.timer_bar.pack(fill=tk.X)

        self.lbl_timer_prefix = tk.Label(self.timer_bar, text="⏱ Timer:", font=self.f_bold, fg=th["title"], bg=th["card_bg"])
        self.lbl_timer_prefix.pack(side=tk.LEFT)
        self.lbl_timer_step = tk.Label(self.timer_bar, text="Nenhuma etapa", font=self.f_norm, fg=COLOR_TEXT, bg=th["card_bg"])
        self.lbl_timer_step.pack(side=tk.LEFT, padx=(6, 14))

        self.clock_box = tk.Frame(self.timer_bar, bg=th["card_bg"])
        self.clock_box.pack(side=tk.LEFT, padx=(0, 12))
        self.lbl_timer_clock = tk.Label(self.clock_box, text="60:00", font=self.f_card_val, fg=th["title"], bg=th["card_bg"], cursor="xterm")
        self.lbl_timer_clock.pack()
        self.lbl_timer_clock.bind("<Button-1>", self.start_timer_clock_edit)

        self.btn_timer_toggle = self._make_btn(self.timer_bar, "▶ Iniciar", self.toggle_timer, th["header"], "#FFFFFF")
        self.btn_timer_toggle.pack(side=tk.LEFT, padx=3)
        self.btn_timer_reset = self._make_btn(self.timer_bar, "↺ Reiniciar", self.reset_timer, th["btn_sec"], COLOR_TEXT)
        self.btn_timer_reset.pack(side=tk.LEFT, padx=3)
        self.btn_timer_skip = self._make_btn(self.timer_bar, "⏭ Próxima", self.skip_to_next_step, th["btn_sec"], COLOR_TEXT)
        self.btn_timer_skip.pack(side=tk.LEFT, padx=3)

        self.chk_auto_advance = tk.Checkbutton(
            self.timer_bar, text="Auto-avançar (15s folga)", variable=self.auto_advance_timer, command=self.save_data,
            bg=th["card_bg"], activebackground=th["card_bg"], font=self.f_card_sub, highlightthickness=0
        )
        self.chk_auto_advance.pack(side=tk.RIGHT, padx=(8, 0))

        self.chk_auto_complete = tk.Checkbutton(
            self.timer_bar, text="Concluir ao zerar", variable=self.auto_complete_timer, command=self.save_data,
            bg=th["card_bg"], activebackground=th["card_bg"], font=self.f_card_sub, highlightthickness=0
        )
        self.chk_auto_complete.pack(side=tk.RIGHT)

    # ---- Anotação do ciclo completo (expandir / recolher) ----
    def toggle_global_note(self, _event=None):
        self.global_note_open = not self.global_note_open
        if self.global_note_open:
            self.global_note_drawer.pack(fill=tk.X)
            self.txt_global_note.focus_set()
        else:
            self.global_note_drawer.pack_forget()
            self._flush_note_save()
        self._update_global_note_header()

    def _update_global_note_header(self):
        has_note = bool(self.data.get("global_note", "").strip())
        arrow = "▾" if self.global_note_open else "▸"
        suffix = "  •" if has_note else ""
        self.lbl_global_note_toggle.config(
            text=f"{arrow} Anotações do ciclo completo{suffix}",
            font=self.f_bold if (has_note or self.global_note_open) else self.f_card_sub,
        )

    def _on_global_note_change(self, _event=None):
        self.data["global_note"] = self.txt_global_note.get("1.0", "end-1c")
        self._update_global_note_header()
        self._schedule_note_save()

    def _clear_global_note(self):
        self.txt_global_note.delete("1.0", tk.END)
        self.data["global_note"] = ""
        self._update_global_note_header()
        self._flush_note_save()

    def update_transition_checkbox_label(self):
        t = self.get_transition_seconds()
        lbl = f"Auto-avançar ({t}s folga)" if t > 0 else "Auto-avançar (sem folga)"
        self.chk_auto_advance.config(text=lbl)

    def _on_tab_changed(self, _event=None):
        if self.notebook.index(self.notebook.select()) == 1:
            self.stats_panel.refresh()
            self.root.after(20, self.stats_panel.draw_chart)

    def _is_cycles_tab_active(self):
        return self.notebook.index(self.notebook.select()) == 0

    def _on_mousewheel_up(self, event):
        if event.widget.winfo_toplevel() == self.root and self._is_cycles_tab_active():
            if isinstance(event.widget, tk.Text):
                return
            self.canvas.yview_scroll(-2, "units")

    def _on_mousewheel_down(self, event):
        if event.widget.winfo_toplevel() == self.root and self._is_cycles_tab_active():
            if isinstance(event.widget, tk.Text):
                return
            self.canvas.yview_scroll(2, "units")

    def _on_mousewheel_win(self, event):
        if event.widget.winfo_toplevel() == self.root and self._is_cycles_tab_active():
            if isinstance(event.widget, tk.Text):
                return
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _make_card(self, parent, col, padx, th):
        frame = tk.Frame(parent, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1)
        frame.grid(row=0, column=col, sticky="nsew", padx=padx)
        return frame

    def _make_btn(self, parent, text, cmd, bg, fg):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief=tk.FLAT,
            font=self.f_card_sub, padx=10, pady=5, cursor="hand2"
        )

    def _draw_progress_bar(self):
        self.prog_canvas.delete("all")
        w = self.prog_canvas.winfo_width()
        h = self.prog_canvas.winfo_height()
        steps = self.data["steps"]
        pct = (sum(1 for s in steps if s["done"]) / len(steps)) if steps else 0.0
        fill_w = int(w * pct)
        if fill_w > 0:
            self.prog_canvas.create_rectangle(0, 0, fill_w, h, fill=self.get_active_theme()["header"], outline="")

    # ---- Atualizações sem reconstruir a tabela ----
    def update_kpis(self):
        steps = self.data["steps"]
        total_steps = len(steps)
        done_steps = sum(1 for s in steps if s["done"])
        pct = (done_steps / total_steps * 100) if total_steps else 0.0

        cycles = sorted(set(s["cycle"] for s in steps))
        done_cycles = sum(1 for c in cycles if all(s["done"] for s in steps if s["cycle"] == c))

        study_done_min = sum(s["duration"] for s in steps if s["done"] and s["type"] == "Estudo")
        study_total_min = sum(s["duration"] for s in steps if s["type"] == "Estudo")
        break_total_min = sum(s["duration"] for s in steps if s["type"] != "Estudo")
        planned_total_min = study_total_min + break_total_min

        self.lbl_prog_pct.config(text=f"{pct:.1f}%")
        self._draw_progress_bar()
        self.lbl_cycles_done.config(text=f"{done_cycles} / {len(cycles)}")
        self.lbl_steps_done.config(text=f"Etapas: {done_steps} / {total_steps}")
        self.lbl_hours_done.config(text=f"{study_done_min / 60:.1f} h")
        self.lbl_hours_total.config(text=f"de {study_total_min / 60:.1f} h de estudo")
        self.lbl_planned_total.config(text=format_hm(planned_total_min))
        self.lbl_planned_sub.config(text=f"{format_hm(study_total_min)} estudo + {format_hm(break_total_min)} pausas")

    def _row_style(self, index: int):
        step = self.data["steps"][index]
        row_th = self.get_subject_theme(self.get_cycle_subject(step["cycle"]))
        is_done = step["done"]
        is_break = step["type"] != "Estudo"
        is_active = (index == self.timer_step_index) and not self.in_transition

        if is_done:
            return COLOR_ROW_DONE, COLOR_TEXT_MUTED, (self.f_strike_italic if is_break else self.f_strike), row_th
        if is_active:
            return row_th["active"], row_th["title"], (self.f_italic if is_break else self.f_bold), row_th
        if is_break:
            return row_th["row_alt"], COLOR_TEXT, self.f_italic, row_th
        return COLOR_BG, COLOR_TEXT, self.f_norm, row_th

    def update_row_visual(self, index: int):
        if index is None or not (0 <= index < len(self.row_widgets)):
            return
        step = self.data["steps"][index]
        w = self.row_widgets[index]
        bg, fg, fnt, row_th = self._row_style(index)

        w["cycle_cell"].config(bg=bg)
        w["color_strip"].config(bg="#CCCCCC" if step["done"] else row_th["bar"])
        w["lbl_cycle"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_stage"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_type"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_dur"].config(text=str(step["duration"]), bg=bg, fg=fg, font=fnt)
        w["chk_cell"].config(bg=bg)
        w["checkbox"].set_bg(bg)
        w["checkbox"].set_checked(step["done"])

        w["actions_cell"].config(bg=bg)
        w["btn_play"].config(bg=bg, activebackground=bg, fg=row_th["title"])

        has_note = bool(step.get("note", "").strip())
        note_fg = row_th["title"] if (has_note or w["note_open"]) else COLOR_NOTE_EMPTY
        note_txt = "✎•" if has_note else "✎"
        w["btn_note"].config(text=note_txt, bg=bg, activebackground=bg, fg=note_fg)

        # Atualiza cores da gaveta de anotação inline da etapa
        w["note_drawer"].config(bg=row_th["card_bg"], highlightbackground=row_th["border"])
        w["note_hdr"].config(bg=row_th["card_bg"])
        w["note_hdr_lbl"].config(bg=row_th["card_bg"], fg=row_th["title"])
        w["note_btn_clear"].config(bg=row_th["card_bg"], activebackground=row_th["card_bg"])
        w["note_btn_hide"].config(bg=row_th["card_bg"], activebackground=row_th["card_bg"], fg=row_th["title"])

    def toggle_step_note(self, index: int):
        if not (0 <= index < len(self.row_widgets)):
            return
        w = self.row_widgets[index]
        w["note_open"] = not w["note_open"]
        if w["note_open"]:
            w["note_drawer"].grid()
            w["note_text"].focus_set()
        else:
            w["note_drawer"].grid_remove()
            self._flush_note_save()
        self.update_row_visual(index)

    def _on_step_note_change(self, index: int):
        if not (0 <= index < len(self.row_widgets)):
            return
        w = self.row_widgets[index]
        txt = w["note_text"].get("1.0", "end-1c")
        self.data["steps"][index]["note"] = txt
        self.update_row_visual(index)
        self._schedule_note_save()

    def _clear_step_note(self, index: int):
        if not (0 <= index < len(self.row_widgets)):
            return
        w = self.row_widgets[index]
        w["note_text"].delete("1.0", tk.END)
        self.data["steps"][index]["note"] = ""
        self.update_row_visual(index)
        self._flush_note_save()

    def toggle_cycle_note(self, cycle_num: int):
        if cycle_num not in self.summary_widgets:
            return
        sw = self.summary_widgets[cycle_num]
        sw["note_open"] = not sw["note_open"]
        if sw["note_open"]:
            sw["note_drawer"].grid()
            sw["note_text"].focus_set()
        else:
            sw["note_drawer"].grid_remove()
            self._flush_note_save()
        self.update_summary_values()

    def _on_cycle_note_change(self, cycle_num: int):
        if cycle_num not in self.summary_widgets:
            return
        sw = self.summary_widgets[cycle_num]
        txt = sw["note_text"].get("1.0", "end-1c")
        self.data.setdefault("cycle_notes", {})[str(cycle_num)] = txt
        self.update_summary_values()
        self._schedule_note_save()

    def _clear_cycle_note(self, cycle_num: int):
        if cycle_num not in self.summary_widgets:
            return
        sw = self.summary_widgets[cycle_num]
        sw["note_text"].delete("1.0", tk.END)
        self.data.setdefault("cycle_notes", {})[str(cycle_num)] = ""
        self.update_summary_values()
        self._flush_note_save()

    def update_summary_values(self):
        steps = self.data["steps"]
        cycles = sorted(set(s["cycle"] for s in steps))
        total_done = 0
        total_all = len(steps)
        concluded_cycles = 0
        active_th = self.get_active_theme()

        for r_idx, c in enumerate(cycles, start=1):
            c_steps = [s for s in steps if s["cycle"] == c]
            c_done = sum(1 for s in c_steps if s["done"])
            c_total = len(c_steps)
            c_pct = (c_done / c_total * 100) if c_total else 0.0
            c_finished = c_total > 0 and c_done == c_total
            if c_finished:
                concluded_cycles += 1
            total_done += c_done

            if c in self.summary_widgets:
                sw = self.summary_widgets[c]
                subj = self.get_cycle_subject(c)
                c_th = self.get_subject_theme(subj)
                bg = active_th["row_alt"] if r_idx % 2 == 0 else COLOR_BG
                sw["lbl_cycle"].config(bg=bg)
                sw["subj_wrap"].config(bg=bg)
                sw["dot"].config(bg=bg)
                sw["dot"].delete("all")
                sw["dot"].create_oval(2, 2, 10, 10, fill=c_th["bar"], outline=c_th["header"], width=0.8)
                sw["lbl_subject"].config(text=subj, fg=c_th["title"], bg=bg)
                sw["lbl_steps"].config(text=f"{c_done} / {c_total}", bg=bg)
                sw["lbl_pct"].config(text=f"{c_pct:.1f}%", bg=bg)
                sw["chk_wrap"].config(bg=bg)
                sw["checkbox"].set_bg(bg)
                sw["checkbox"].set_checked(c_finished)

                has_note = bool(self.get_cycle_note(c).strip())
                sw["note_cell"].config(bg=bg)
                sw["btn_note"].config(
                    text="✎•" if has_note else "✎",
                    bg=bg, activebackground=bg,
                    fg=c_th["title"] if (has_note or sw["note_open"]) else COLOR_NOTE_EMPTY,
                )
                sw["note_drawer"].config(bg=c_th["card_bg"], highlightbackground=c_th["border"])
                sw["note_hdr"].config(bg=c_th["card_bg"])
                sw["note_hdr_lbl"].config(bg=c_th["card_bg"], fg=c_th["title"])
                sw["note_btn_clear"].config(bg=c_th["card_bg"], activebackground=c_th["card_bg"])
                sw["note_btn_hide"].config(bg=c_th["card_bg"], activebackground=c_th["card_bg"], fg=c_th["title"])

        total_pct = (total_done / total_all * 100) if total_all else 0.0
        if self.summary_total_widgets:
            tot_bg = active_th["card_bg"]
            self.summary_total_widgets["lbl_title"].config(bg=tot_bg)
            self.summary_total_widgets["lbl_steps"].config(text=f"{total_done} / {total_all}", bg=tot_bg)
            self.summary_total_widgets["lbl_pct"].config(text=f"{total_pct:.1f}%", bg=tot_bg)
            self.summary_total_widgets["lbl_cycles"].config(text=f"{concluded_cycles} / {len(cycles)}", bg=tot_bg)

    def rebuild_tables_full(self):
        self._build_left_table()
        self._build_summary_table()

    def _build_left_table(self):
        for w in self.table_body.winfo_children():
            w.destroy()
        self.row_widgets = []

        weights = [2, 3, 2, 2, 2, 2]
        for idx, wt in enumerate(weights):
            self.table_body.columnconfigure(idx, weight=wt, uniform="left_tbl")

        for i, step in enumerate(self.data["steps"]):
            bg, fg, fnt, row_th = self._row_style(i)
            grid_r = i * 2

            cycle_cell = tk.Frame(self.table_body, bg=bg)
            cycle_cell.grid(row=grid_r, column=0, sticky="nsew")
            strip = tk.Frame(cycle_cell, bg="#CCCCCC" if step["done"] else row_th["bar"], width=5)
            strip.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
            lbl_cycle = tk.Label(cycle_cell, text=f"Ciclo {step['cycle']}", font=fnt, fg=fg, bg=bg, anchor=tk.W, pady=5)
            lbl_cycle.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            lbl_stage = tk.Label(self.table_body, text=step["stage"], font=fnt, fg=fg, bg=bg, anchor=tk.W, padx=8, pady=5)
            lbl_stage.grid(row=grid_r, column=1, sticky="nsew")

            lbl_type = tk.Label(self.table_body, text=step["type"], font=fnt, fg=fg, bg=bg, anchor=tk.W, padx=8, pady=5)
            lbl_type.grid(row=grid_r, column=2, sticky="nsew")

            lbl_dur = tk.Label(self.table_body, text=str(step["duration"]), font=fnt, fg=fg, bg=bg, anchor=tk.CENTER, padx=8, pady=5, cursor="xterm")
            lbl_dur.grid(row=grid_r, column=3, sticky="nsew")
            lbl_dur.bind("<Button-1>", lambda _e, idx=i, w=lbl_dur: self.start_duration_edit(idx, w))

            chk_cell = tk.Frame(self.table_body, bg=bg)
            chk_cell.grid(row=grid_r, column=4, sticky="nsew")
            cb = CanvasCheckbox(chk_cell, checked=step["done"], command=lambda idx=i: self.toggle_step(idx), bg=bg)
            cb.pack(expand=True, pady=2)

            actions_cell = tk.Frame(self.table_body, bg=bg)
            actions_cell.grid(row=grid_r, column=5, sticky="nsew")
            btn_play = tk.Button(
                actions_cell, text="▶", command=lambda idx=i: self.load_step_in_timer(idx, auto_start=False),
                bg=bg, fg=row_th["title"], activebackground=bg, relief=tk.FLAT,
                font=self.f_card_sub, cursor="hand2", padx=4, pady=0
            )
            btn_play.pack(side=tk.LEFT, expand=True)

            has_note = bool(step.get("note", "").strip())
            btn_note = tk.Button(
                actions_cell, text="✎•" if has_note else "✎",
                command=lambda idx=i: self.toggle_step_note(idx),
                bg=bg, fg=row_th["title"] if has_note else COLOR_NOTE_EMPTY,
                activebackground=bg, relief=tk.FLAT,
                font=self.f_card_sub, cursor="hand2", padx=4, pady=0
            )
            btn_note.pack(side=tk.LEFT, expand=True)

            # Gaveta inline discreta (oculta por padrão com grid_remove)
            note_drawer = tk.Frame(
                self.table_body, bg=row_th["card_bg"],
                highlightbackground=row_th["border"], highlightthickness=1, padx=10, pady=6
            )
            note_drawer.grid(row=grid_r + 1, column=0, columnspan=6, sticky="ew", padx=8, pady=(0, 6))
            note_drawer.grid_remove()

            note_hdr = tk.Frame(note_drawer, bg=row_th["card_bg"])
            note_hdr.pack(fill=tk.X, pady=(0, 3))
            note_hdr_lbl = tk.Label(
                note_hdr,
                text=f"Anotação — Ciclo {step['cycle']} • {step['stage']} (ex.: vídeo/minuto, página...)",
                font=(FONT_FAMILY, 8, "bold"), fg=row_th["title"], bg=row_th["card_bg"], anchor=tk.W
            )
            note_hdr_lbl.pack(side=tk.LEFT)

            note_btn_hide = tk.Button(
                note_hdr, text="▲", command=lambda idx=i: self.toggle_step_note(idx),
                bg=row_th["card_bg"], activebackground=row_th["card_bg"], fg=row_th["title"],
                relief=tk.FLAT, font=(FONT_FAMILY, 8, "bold"), cursor="hand2", padx=4, pady=0
            )
            note_btn_hide.pack(side=tk.RIGHT)

            note_btn_clear = tk.Button(
                note_hdr, text="Limpar", command=lambda idx=i: self._clear_step_note(idx),
                bg=row_th["card_bg"], activebackground=row_th["card_bg"], fg="#666666",
                relief=tk.FLAT, font=(FONT_FAMILY, 8), cursor="hand2", padx=4, pady=0
            )
            note_btn_clear.pack(side=tk.RIGHT, padx=(0, 6))

            note_text = tk.Text(
                note_drawer, height=3, wrap=tk.WORD, font=self.f_note,
                bg="#FFFFFF", fg=COLOR_TEXT, relief=tk.SOLID, bd=1, padx=6, pady=4
            )
            note_text.insert("1.0", step.get("note", ""))
            note_text.pack(fill=tk.X)
            note_text.bind("<KeyRelease>", lambda _e, idx=i: self._on_step_note_change(idx))
            note_text.bind("<FocusOut>", lambda _e: self._flush_note_save())

            self.row_widgets.append({
                "cycle_cell": cycle_cell, "color_strip": strip,
                "lbl_cycle": lbl_cycle, "lbl_stage": lbl_stage, "lbl_type": lbl_type,
                "lbl_dur": lbl_dur, "chk_cell": chk_cell, "checkbox": cb,
                "actions_cell": actions_cell, "btn_play": btn_play, "btn_note": btn_note,
                "note_open": False, "note_drawer": note_drawer, "note_hdr": note_hdr,
                "note_hdr_lbl": note_hdr_lbl, "note_btn_clear": note_btn_clear,
                "note_btn_hide": note_btn_hide, "note_text": note_text,
            })

    def _build_summary_table(self):
        for w in self.summary_box.winfo_children():
            w.destroy()
        self.summary_widgets = {}
        self.hdr_summary_labels = []
        th = self.get_active_theme()

        headers = [
            ("Ciclo", tk.W, 2),
            ("Assunto", tk.W, 4),
            ("Etapas", tk.CENTER, 2),
            ("Progresso", tk.E, 2),
            ("Concluído", tk.CENTER, 2),
            ("✎", tk.CENTER, 1),
        ]
        for col, (text, anchor, wt) in enumerate(headers):
            self.summary_box.columnconfigure(col, weight=wt)
            lbl = tk.Label(self.summary_box, text=text, font=self.f_tbl_hdr, fg="#FFFFFF", bg=th["header"], anchor=anchor, padx=5, pady=7)
            lbl.grid(row=0, column=col, sticky="ew")
            self.hdr_summary_labels.append(lbl)

        steps = self.data["steps"]
        cycles = sorted(set(s["cycle"] for s in steps))

        for r_idx, c in enumerate(cycles, start=1):
            grid_r = r_idx * 2
            bg = th["row_alt"] if r_idx % 2 == 0 else COLOR_BG
            c_th = self.get_subject_theme(self.get_cycle_subject(c))

            lbl_c = tk.Label(self.summary_box, text=f"Ciclo {c}", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.W, padx=6, pady=6)
            lbl_c.grid(row=grid_r, column=0, sticky="nsew")

            subj_wrap = tk.Frame(self.summary_box, bg=bg)
            subj_wrap.grid(row=grid_r, column=1, sticky="nsew")
            dot = tk.Canvas(subj_wrap, width=12, height=12, bg=bg, highlightthickness=0, cursor="hand2")
            dot.pack(side=tk.LEFT, padx=(6, 4))
            dot.bind("<Button-1>", lambda _e, cyc=c: self.open_color_picker(self.get_cycle_subject(cyc)))

            lbl_subj = tk.Label(subj_wrap, text=self.get_cycle_subject(c), font=self.f_norm, fg=c_th["title"], bg=bg, anchor=tk.W, pady=6, cursor="xterm")
            lbl_subj.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            lbl_subj.bind("<Button-1>", lambda _e, cyc=c, w=subj_wrap: self.start_cycle_subject_edit(cyc, w))

            lbl_st = tk.Label(self.summary_box, text="0 / 6", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.CENTER, padx=5, pady=6)
            lbl_st.grid(row=grid_r, column=2, sticky="nsew")
            lbl_pct = tk.Label(self.summary_box, text="0.0%", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.E, padx=5, pady=6)
            lbl_pct.grid(row=grid_r, column=3, sticky="nsew")

            chk_wrap = tk.Frame(self.summary_box, bg=bg)
            chk_wrap.grid(row=grid_r, column=4, sticky="nsew")
            cb = CanvasCheckbox(chk_wrap, checked=False, command=lambda cyc=c: self.toggle_cycle(cyc), bg=bg)
            cb.pack(expand=True, pady=2)

            note_cell = tk.Frame(self.summary_box, bg=bg)
            note_cell.grid(row=grid_r, column=5, sticky="nsew")
            has_note = bool(self.get_cycle_note(c).strip())
            btn_note = tk.Button(
                note_cell, text="✎•" if has_note else "✎",
                command=lambda cyc=c: self.toggle_cycle_note(cyc),
                bg=bg, fg=c_th["title"] if has_note else COLOR_NOTE_EMPTY,
                activebackground=bg, relief=tk.FLAT, font=self.f_card_sub, cursor="hand2", padx=3, pady=0
            )
            btn_note.pack(expand=True)

            # Gaveta inline de anotação do ciclo (oculta por padrão)
            note_drawer = tk.Frame(
                self.summary_box, bg=c_th["card_bg"],
                highlightbackground=c_th["border"], highlightthickness=1, padx=8, pady=6
            )
            note_drawer.grid(row=grid_r + 1, column=0, columnspan=6, sticky="ew", padx=6, pady=(0, 6))
            note_drawer.grid_remove()

            note_hdr = tk.Frame(note_drawer, bg=c_th["card_bg"])
            note_hdr.pack(fill=tk.X, pady=(0, 3))
            note_hdr_lbl = tk.Label(
                note_hdr, text=f"Anotação do Ciclo {c}",
                font=(FONT_FAMILY, 8, "bold"), fg=c_th["title"], bg=c_th["card_bg"], anchor=tk.W
            )
            note_hdr_lbl.pack(side=tk.LEFT)

            note_btn_hide = tk.Button(
                note_hdr, text="▲", command=lambda cyc=c: self.toggle_cycle_note(cyc),
                bg=c_th["card_bg"], activebackground=c_th["card_bg"], fg=c_th["title"],
                relief=tk.FLAT, font=(FONT_FAMILY, 8, "bold"), cursor="hand2", padx=4, pady=0
            )
            note_btn_hide.pack(side=tk.RIGHT)

            note_btn_clear = tk.Button(
                note_hdr, text="Limpar", command=lambda cyc=c: self._clear_cycle_note(cyc),
                bg=c_th["card_bg"], activebackground=c_th["card_bg"], fg="#666666",
                relief=tk.FLAT, font=(FONT_FAMILY, 8), cursor="hand2", padx=4, pady=0
            )
            note_btn_clear.pack(side=tk.RIGHT, padx=(0, 6))

            note_text = tk.Text(
                note_drawer, height=3, wrap=tk.WORD, font=self.f_note,
                bg="#FFFFFF", fg=COLOR_TEXT, relief=tk.SOLID, bd=1, padx=6, pady=4
            )
            note_text.insert("1.0", self.get_cycle_note(c))
            note_text.pack(fill=tk.X)
            note_text.bind("<KeyRelease>", lambda _e, cyc=c: self._on_cycle_note_change(cyc))
            note_text.bind("<FocusOut>", lambda _e: self._flush_note_save())

            self.summary_widgets[c] = {
                "lbl_cycle": lbl_c, "subj_wrap": subj_wrap, "dot": dot, "lbl_subject": lbl_subj,
                "lbl_steps": lbl_st, "lbl_pct": lbl_pct, "chk_wrap": chk_wrap, "checkbox": cb,
                "note_cell": note_cell, "btn_note": btn_note, "note_open": False,
                "note_drawer": note_drawer, "note_hdr": note_hdr, "note_hdr_lbl": note_hdr_lbl,
                "note_btn_clear": note_btn_clear, "note_btn_hide": note_btn_hide, "note_text": note_text,
            }

        total_div_row = (len(cycles) + 1) * 2
        tk.Frame(self.summary_box, bg="#444746", height=1).grid(row=total_div_row, column=0, columnspan=6, sticky="ew")

        r_tot = total_div_row + 1
        tot_bg = th["card_bg"]
        lbl_t = tk.Label(self.summary_box, text="Total", font=self.f_bold, fg=COLOR_TEXT, bg=tot_bg, anchor=tk.W, padx=6, pady=7)
        lbl_t.grid(row=r_tot, column=0, columnspan=2, sticky="nsew")
        lbl_tot_st = tk.Label(self.summary_box, text="0 / 24", font=self.f_bold, fg=COLOR_TEXT, bg=tot_bg, anchor=tk.CENTER, padx=5, pady=7)
        lbl_tot_st.grid(row=r_tot, column=2, sticky="nsew")
        lbl_tot_pct = tk.Label(self.summary_box, text="0.0%", font=self.f_bold, fg=COLOR_TEXT, bg=tot_bg, anchor=tk.E, padx=5, pady=7)
        lbl_tot_pct.grid(row=r_tot, column=3, sticky="nsew")
        lbl_tot_cyc = tk.Label(self.summary_box, text="0 / 4", font=self.f_bold, fg=COLOR_TEXT, bg=tot_bg, anchor=tk.CENTER, padx=5, pady=7)
        lbl_tot_cyc.grid(row=r_tot, column=4, columnspan=2, sticky="nsew")

        self.summary_total_widgets = {"lbl_title": lbl_t, "lbl_steps": lbl_tot_st, "lbl_pct": lbl_tot_pct, "lbl_cycles": lbl_tot_cyc}
        self.update_summary_values()

    # ---- Configuração Fina de Ciclos e Tempos ----
    def open_cycle_settings(self):
        th = self.get_active_theme()
        win = tk.Toplevel(self.root)
        win.title("Configurar Tempos e Estrutura dos Ciclos")
        win.geometry("540x485")
        win.resizable(False, False)
        win.configure(bg=COLOR_BG)
        win.transient(self.root)
        win.grab_set()

        cfg = self.get_cycle_config()
        v_sessions = tk.IntVar(value=cfg["sessions_per_cycle"])
        v_study = tk.IntVar(value=cfg["study_min"])
        v_short = tk.IntVar(value=cfg["short_break_min"])
        v_long = tk.IntVar(value=cfg["long_break_min"])
        v_trans = tk.IntVar(value=cfg["transition_sec"])
        v_preserve = tk.BooleanVar(value=True)

        cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
        scope_options = [
            "Todos os ciclos (padrão + atuais)",
            "Somente padrão (novos ciclos e folga)",
        ] + [f"Apenas Ciclo {c}" for c in cycles]
        v_scope = tk.StringVar(value=scope_options[0])

        body = tk.Frame(win, bg=COLOR_BG, padx=20, pady=14)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(body, text="Ajuste Fino de Ciclos e Tempos", font=self.f_bold, fg=th["title"], bg=COLOR_BG).pack(anchor=tk.W, pady=(0, 8))
        tk.Label(body, text="Modelos rápidos (1 clique):", font=self.f_card_sub, fg="#5F6368", bg=COLOR_BG).pack(anchor=tk.W)
        preset_row = tk.Frame(body, bg=COLOR_BG)
        preset_row.pack(fill=tk.X, pady=(4, 12))

        def set_preset(sess, st, sh, lg):
            v_sessions.set(sess)
            v_study.set(st)
            v_short.set(sh)
            v_long.set(lg)
            update_preview()

        for lbl, sess, st, sh, lg in [
            ("Padrão 60/7/20", 3, 60, 7, 20),
            ("Pomodoro 25/5/15", 4, 25, 5, 15),
            ("Blocos 50/10/20", 3, 50, 10, 20),
            ("Sprint 45/5/15", 4, 45, 5, 15),
        ]:
            self._make_btn(preset_row, lbl, lambda a=sess, b=st, c=sh, d=lg: set_preset(a, b, c, d), th["btn_sec"], COLOR_TEXT).pack(side=tk.LEFT, padx=(0, 5))

        grid = tk.Frame(body, bg=COLOR_BG)
        grid.pack(fill=tk.X, pady=(0, 10))
        grid.columnconfigure(0, weight=1)

        fields = [
            ("Sessões de estudo por ciclo:", v_sessions, 1, 10),
            ("Duração de cada Estudo (min):", v_study, 1, 240),
            ("Duração do Intervalo curto (min) [0 = desativar]:", v_short, 0, 120),
            ("Duração do Descanso pós-ciclo (min) [0 = desativar]:", v_long, 0, 180),
            ("Folga de transição entre etapas (segundos) [0 = imediato]:", v_trans, 0, 180),
        ]
        for r, (label, var, mn, mx) in enumerate(fields):
            tk.Label(grid, text=label, font=self.f_norm, fg=COLOR_TEXT, bg=COLOR_BG, anchor=tk.W).grid(row=r, column=0, sticky="w", pady=5)
            sp = tk.Spinbox(grid, from_=mn, to=mx, textvariable=var, width=8, font=self.f_norm, justify=tk.CENTER, command=lambda: update_preview())
            sp.grid(row=r, column=1, sticky="e", pady=5)
            sp.bind("<KeyRelease>", lambda _e: update_preview())

        preview_box = tk.Frame(body, bg=th["card_bg"], highlightbackground=th["border"], highlightthickness=1, padx=10, pady=8)
        preview_box.pack(fill=tk.X, pady=(4, 10))
        lbl_preview = tk.Label(preview_box, text="", font=self.f_card_sub, fg=th["title"], bg=th["card_bg"], justify=tk.LEFT)
        lbl_preview.pack(anchor=tk.W)

        def update_preview(*_args):
            try:
                sess = max(1, int(v_sessions.get()))
                st = max(1, int(v_study.get()))
                sh = max(0, int(v_short.get()))
                lg = max(0, int(v_long.get()))
                tr = max(0, int(v_trans.get()))
            except Exception:
                lbl_preview.config(text="Informe valores inteiros válidos.")
                return
            estudo_tot = sess * st
            pausas_tot = max(0, sess - 1) * sh + lg
            etapas = sess + (max(0, sess - 1) if sh > 0 else 0) + (1 if lg > 0 else 0)
            lbl_preview.config(
                text=f"Resumo por ciclo: {etapas} etapas • {format_hm(estudo_tot)} estudo + {format_hm(pausas_tot)} pausas = {format_hm(estudo_tot + pausas_tot)}  |  Folga: {tr}s"
            )

        update_preview()

        scope_row = tk.Frame(body, bg=COLOR_BG)
        scope_row.pack(fill=tk.X, pady=(2, 6))
        tk.Label(scope_row, text="Aplicar em:", font=self.f_bold, fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Combobox(scope_row, textvariable=v_scope, values=scope_options, state="readonly", width=34).pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Checkbutton(
            body,
            text="Manter etapas já concluídas e anotações (quando compatível)",
            variable=v_preserve, bg=COLOR_BG, activebackground=COLOR_BG, font=self.f_card_sub, highlightthickness=0
        ).pack(anchor=tk.W, pady=(2, 12))

        def apply_settings():
            try:
                new_cfg = {
                    "sessions_per_cycle": max(1, min(10, int(v_sessions.get()))),
                    "study_min": max(1, min(240, int(v_study.get()))),
                    "short_break_min": max(0, min(120, int(v_short.get()))),
                    "long_break_min": max(0, min(180, int(v_long.get()))),
                    "transition_sec": max(0, min(180, int(v_trans.get()))),
                }
            except Exception:
                messagebox.showerror("Valores inválidos", "Verifique os números informados.", parent=win)
                return

            scope = v_scope.get()
            preserve = v_preserve.get()

            if not scope.startswith("Apenas Ciclo "):
                self.data["settings"]["cycle_config"] = dict(new_cfg)
            else:
                self.data["settings"].setdefault("cycle_config", dict(DEFAULT_CYCLE_CONFIG))["transition_sec"] = new_cfg["transition_sec"]

            if scope != "Somente padrão (novos ciclos e folga)":
                if scope.startswith("Apenas Ciclo "):
                    target_cycles = [int(scope.replace("Apenas Ciclo ", "").strip())]
                else:
                    target_cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
                self._apply_config_to_cycles(target_cycles, new_cfg, preserve_done=preserve)

            self.update_transition_checkbox_label()
            self.apply_active_theme()
            self.save_data()
            win.destroy()

        footer = tk.Frame(body, bg=COLOR_BG)
        footer.pack(fill=tk.X)
        self._make_btn(footer, "Aplicar", apply_settings, th["header"], "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(footer, "Cancelar", win.destroy, th["btn_sec"], COLOR_TEXT).pack(side=tk.RIGHT)

    def _apply_config_to_cycles(self, target_cycles, cfg: dict, preserve_done: bool = True):
        self.stop_timer(save=False)
        self._clear_transition()

        all_cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
        new_all_steps = []

        for c in all_cycles:
            old_c_steps = [s for s in self.data["steps"] if s["cycle"] == c]
            if c not in target_cycles:
                new_all_steps.extend(old_c_steps)
                continue

            fresh_steps = create_cycle_from_config(c, cfg)
            if preserve_done:
                for idx_s, st in enumerate(fresh_steps):
                    if idx_s < len(old_c_steps) and old_c_steps[idx_s]["type"] == st["type"]:
                        st["note"] = old_c_steps[idx_s].get("note", "")
                        if old_c_steps[idx_s]["done"]:
                            st["done"] = True
                            st["duration"] = old_c_steps[idx_s]["duration"]
                            st["history_id"] = old_c_steps[idx_s].get("history_id")
            new_all_steps.extend(fresh_steps)

        self.data["steps"] = new_all_steps
        self.timer_step_index = self._find_first_pending_index()
        if self.timer_step_index is not None:
            self.timer_seconds_left = self.data["steps"][self.timer_step_index]["duration"] * 60
        else:
            self.timer_seconds_left = 0

        self.rebuild_tables_full()
        self.update_kpis()

    # ---- Edição de Assuntos e Ações ----
    def apply_subject_to_all_cycles(self):
        subj = self.current_subject_var.get().strip() or "Geral"
        self.current_subject_var.set(subj)
        self.register_subject_name(subj)
        cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
        for c in cycles:
            self.data["cycle_subjects"][str(c)] = subj
            self._sync_cycle_subject_in_history(c, subj)
        self.apply_active_theme()
        self.save_data()
        self._refresh_stats_if_visible()

    def start_cycle_subject_edit(self, cycle_num: int, target_widget: tk.Widget):
        if self.active_edit and self.active_edit.winfo_exists():
            self.active_edit.destroy()

        var = tk.StringVar(value=self.get_cycle_subject(cycle_num))
        cb = ttk.Combobox(self.summary_box, textvariable=var, values=self.get_all_known_subjects(), font=self.f_norm)
        info = target_widget.grid_info()
        cb.grid(row=info["row"], column=info["column"], sticky="nsew", padx=2, pady=2)
        cb.focus_set()
        cb.select_range(0, tk.END)
        self.active_edit = cb

        def commit(_event=None):
            if not cb.winfo_exists():
                return
            val = var.get().strip() or "Geral"
            cb.destroy()
            self.active_edit = None
            self.register_subject_name(val)
            self.data["cycle_subjects"][str(cycle_num)] = val
            self._sync_cycle_subject_in_history(cycle_num, val)
            self.apply_active_theme()
            self.save_data()
            self._refresh_stats_if_visible()

        def cancel(_event=None):
            if cb.winfo_exists():
                cb.destroy()
            self.active_edit = None

        cb.bind("<Return>", commit)
        cb.bind("<<ComboboxSelected>>", commit)
        cb.bind("<FocusOut>", commit)
        cb.bind("<Escape>", cancel)

    def toggle_step(self, index: int):
        step = self.data["steps"][index]
        new_state = not step["done"]
        step["done"] = new_state
        if new_state:
            self._record_step_history(step, source="manual")
        else:
            self._remove_step_history(step)
        self.update_row_visual(index)
        self.update_summary_values()
        self.update_kpis()
        self.save_data()
        self._refresh_stats_if_visible()

    def toggle_cycle(self, cycle_num: int):
        c_indices = [i for i, s in enumerate(self.data["steps"]) if s["cycle"] == cycle_num]
        all_done = all(self.data["steps"][i]["done"] for i in c_indices)
        new_state = not all_done
        for i in c_indices:
            step = self.data["steps"][i]
            if step["done"] != new_state:
                step["done"] = new_state
                if new_state:
                    self._record_step_history(step, source="manual")
                else:
                    self._remove_step_history(step)
            self.update_row_visual(i)
        self.update_summary_values()
        self.update_kpis()
        self.save_data()
        self._refresh_stats_if_visible()

    def start_duration_edit(self, index: int, target_label: tk.Label):
        if self.active_edit and self.active_edit.winfo_exists():
            self.active_edit.destroy()

        step = self.data["steps"][index]
        entry = tk.Entry(self.table_body, font=self.f_norm, bd=1, relief=tk.SOLID, justify=tk.CENTER)
        entry.insert(0, str(step["duration"]))
        entry.select_range(0, tk.END)

        grid_info = target_label.grid_info()
        entry.grid(row=grid_info["row"], column=grid_info["column"], sticky="nsew", padx=4, pady=2)
        entry.focus_set()
        self.active_edit = entry

        def commit(_event=None):
            if not entry.winfo_exists():
                return
            val = entry.get().strip()
            entry.destroy()
            self.active_edit = None
            try:
                num = int(val)
                if num > 0:
                    step["duration"] = num
                    if step.get("history_id"):
                        for r in self.history:
                            if r["id"] == step["history_id"]:
                                r["minutes"] = num
                                self.save_history()
                                break
                    if index == self.timer_step_index and not self.timer_running and not self.in_transition:
                        self.timer_seconds_left = num * 60
                        self.update_timer_label()
            except ValueError:
                pass
            self.update_row_visual(index)
            self.update_kpis()
            self.save_data()
            self._refresh_stats_if_visible()

        def cancel(_event=None):
            if entry.winfo_exists():
                entry.destroy()
            self.active_edit = None

        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", commit)
        entry.bind("<Escape>", cancel)

    def start_timer_clock_edit(self, _event=None):
        was_running = self.timer_running
        if was_running:
            self.stop_timer(save=False)

        if self.in_transition:
            cur_text = f"0:{self.transition_seconds_left:02d}"
        else:
            cur_text = f"{self.timer_seconds_left // 60:02d}:{self.timer_seconds_left % 60:02d}"

        entry = tk.Entry(self.clock_box, font=self.f_card_val, width=6, justify=tk.CENTER, bd=1, relief=tk.SOLID)
        entry.insert(0, cur_text)
        entry.select_range(0, tk.END)
        self.lbl_timer_clock.pack_forget()
        entry.pack()
        entry.focus_set()

        def commit(_e=None):
            if not entry.winfo_exists():
                return
            raw = entry.get().strip()
            entry.destroy()
            self.lbl_timer_clock.pack()
            try:
                if ":" in raw:
                    parts = raw.split(":")
                    total_s = max(1, int(parts[0]) * 60 + int(parts[1]))
                else:
                    total_s = max(1, int(raw) * 60)
                if self.in_transition:
                    self.transition_seconds_left = total_s
                else:
                    self.timer_seconds_left = total_s
            except ValueError:
                pass
            self.update_timer_label()
            self.save_data()
            if was_running:
                self.start_timer()

        def cancel(_e=None):
            if entry.winfo_exists():
                entry.destroy()
            self.lbl_timer_clock.pack()
            if was_running:
                self.start_timer()

        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", commit)
        entry.bind("<Escape>", cancel)

    def add_cycle(self):
        cycles = [s["cycle"] for s in self.data["steps"]]
        next_num = (max(cycles) + 1) if cycles else 1
        subj = self.current_subject_var.get().strip() or "Geral"
        self.register_subject_name(subj)
        self.data["cycle_subjects"][str(next_num)] = subj
        self.data.setdefault("cycle_notes", {})[str(next_num)] = ""
        self.data["steps"].extend(create_cycle_from_config(next_num, self.get_cycle_config()))
        self.rebuild_tables_full()
        self.update_kpis()
        self.save_data()

    def remove_last_cycle(self):
        cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
        if len(cycles) <= 1:
            messagebox.showinfo("Aviso", "É necessário manter pelo menos 1 ciclo.")
            return
        last = cycles[-1]
        if messagebox.askyesno("Remover Ciclo", f"Deseja remover o Ciclo {last}? (O histórico já salvo será preservado)"):
            self.data["steps"] = [s for s in self.data["steps"] if s["cycle"] != last]
            self.data["cycle_subjects"].pop(str(last), None)
            self.data.setdefault("cycle_notes", {}).pop(str(last), None)
            if self.timer_step_index is not None and self.timer_step_index >= len(self.data["steps"]):
                self.stop_timer(save=False)
                self._clear_transition()
                self.timer_step_index = self._find_first_pending_index()
                if self.timer_step_index is not None:
                    self.timer_seconds_left = self.data["steps"][self.timer_step_index]["duration"] * 60
            self.rebuild_tables_full()
            self.apply_active_theme()
            self.update_kpis()
            self.save_data()

    def reset_progress(self):
        if messagebox.askyesno(
            "Resetar Progresso",
            "Deseja iniciar novos ciclos desmarcando as etapas atuais?\n\n(Seu histórico de horas e suas anotações continuarão salvos!)",
        ):
            self.stop_timer(save=False)
            self._clear_transition()
            for s in self.data["steps"]:
                s["done"] = False
                s["history_id"] = None
            self.timer_step_index = 0 if self.data["steps"] else None
            if self.timer_step_index is not None:
                self.timer_seconds_left = self.data["steps"][0]["duration"] * 60
            self.apply_active_theme()
            self.update_kpis()
            self.save_data()

    # ---- Configurações de Som ----
    def open_sound_settings(self):
        th = self.get_active_theme()
        win = tk.Toplevel(self.root)
        win.title("Configurar Sons de Aviso")
        win.geometry("540x310")
        win.resizable(False, False)
        win.configure(bg=COLOR_BG)
        win.transient(self.root)
        win.grab_set()

        sounds = get_available_sounds()
        id_to_label = {sid: label for sid, label, _p in sounds}
        label_to_id = {label: sid for sid, label, _p in sounds}

        def label_for(sid: str):
            if sid in id_to_label:
                return id_to_label[sid]
            if sid.startswith("file:"):
                return f"Personalizado: {os.path.basename(sid[5:])}"
            return id_to_label.get("builtin:sino_suave", "Sino Suave (integrado)")

        step_sound_id = [self.data["settings"].get("sound_step", "builtin:sino_suave")]
        cycle_sound_id = [self.data["settings"].get("sound_cycle", "builtin:acorde_ciclo")]
        all_labels = [label for _sid, label, _p in sounds]

        body = tk.Frame(win, bg=COLOR_BG, padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(body, text="Escolha os toques de aviso", font=self.f_bold, fg=th["title"], bg=COLOR_BG).pack(anchor=tk.W, pady=(0, 10))

        def build_selector(title_text, current_ref):
            tk.Label(body, text=title_text, font=self.f_norm, fg=COLOR_TEXT, bg=COLOR_BG).pack(anchor=tk.W, pady=(4, 2))
            row = tk.Frame(body, bg=COLOR_BG)
            row.pack(fill=tk.X, pady=(0, 10))

            var = tk.StringVar(value=label_for(current_ref[0]))
            cb = ttk.Combobox(row, textvariable=var, values=all_labels, state="readonly", width=32)
            cb.pack(side=tk.LEFT, fill=tk.X, expand=True)

            def on_select(_e=None):
                sel = var.get()
                if sel in label_to_id:
                    current_ref[0] = label_to_id[sel]

            cb.bind("<<ComboboxSelected>>", on_select)

            def choose_file():
                ftypes = [("Arquivos WAV", "*.wav"), ("Todos os Áudios", "*.wav *.ogg *.oga *.mp3 *.flac"), ("Todos", "*.*")] if IS_WINDOWS else [("Arquivos de Áudio", "*.wav *.ogg *.oga *.mp3 *.flac"), ("Todos", "*.*")]
                fpath = filedialog.askopenfilename(parent=win, title="Escolher arquivo de som", filetypes=ftypes)
                if fpath:
                    current_ref[0] = f"file:{fpath}"
                    var.set(f"Personalizado: {os.path.basename(fpath)}")

            self._make_btn(row, "📁 Arquivo...", choose_file, th["btn_sec"], COLOR_TEXT).pack(side=tk.LEFT, padx=(6, 3))
            self._make_btn(row, "▶ Testar", lambda: play_sound_async(current_ref[0], self.root), th["header"], "#FFFFFF").pack(side=tk.LEFT)

        build_selector("Ao terminar cada etapa (Estudo / Intervalo / Descanso):", step_sound_id)
        build_selector("Ao concluir um Ciclo inteiro:", cycle_sound_id)

        if IS_WINDOWS:
            tk.Label(body, text="Dica: no Windows, arquivos .wav funcionam nativamente sem programas extras.", font=self.f_card_sub, fg="#5F6368", bg=COLOR_BG).pack(anchor=tk.W, pady=(2, 6))

        footer = tk.Frame(body, bg=COLOR_BG)
        footer.pack(fill=tk.X, pady=(10, 0))

        def save_and_close():
            self.data["settings"]["sound_step"] = step_sound_id[0]
            self.data["settings"]["sound_cycle"] = cycle_sound_id[0]
            self.save_data()
            win.destroy()

        self._make_btn(footer, "Salvar", save_and_close, th["header"], "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(footer, "Cancelar", win.destroy, th["btn_sec"], COLOR_TEXT).pack(side=tk.RIGHT)

    # ---- Timer Automático com Folga Configurável ----
    def _clear_transition(self):
        self.in_transition = False
        self.transition_seconds_left = 0
        self.transition_next_index = None

    def load_step_in_timer(self, index: int, auto_start: bool = False):
        if not (0 <= index < len(self.data["steps"])):
            return
        self.stop_timer(save=False)
        self._clear_transition()
        self.timer_step_index = index
        self.timer_seconds_left = self.data["steps"][index]["duration"] * 60
        self.apply_active_theme()
        self.save_data()
        if auto_start:
            self.start_timer()

    def skip_to_next_step(self):
        steps = self.data["steps"]
        if not steps:
            return
        was_running = self.timer_running
        if self.in_transition and self.transition_next_index is not None:
            target = self.transition_next_index
        else:
            target = (self.timer_step_index + 1) if self.timer_step_index is not None else 0
            if target >= len(steps):
                target = 0
        self.load_step_in_timer(target, auto_start=was_running)

    def update_timer_label(self):
        th = self.get_active_theme()
        if self.in_transition and self.transition_next_index is not None and 0 <= self.transition_next_index < len(self.data["steps"]):
            nxt = self.data["steps"][self.transition_next_index]
            subj = self.get_cycle_subject(nxt["cycle"])
            self.lbl_timer_step.config(
                text=f"⏳ Folga → Próxima: Ciclo {nxt['cycle']} [{subj}] — {nxt['stage']} ({nxt['type']})",
                fg=COLOR_TRANSITION, font=self.f_bold
            )
            mins = self.transition_seconds_left // 60
            secs = self.transition_seconds_left % 60
            self.lbl_timer_clock.config(text=f"{mins:02d}:{secs:02d}", fg=COLOR_TRANSITION)
            return

        self.lbl_timer_step.config(fg=COLOR_TEXT, font=self.f_norm)
        self.lbl_timer_clock.config(fg=th["title"])

        if self.timer_step_index is not None and 0 <= self.timer_step_index < len(self.data["steps"]):
            s = self.data["steps"][self.timer_step_index]
            subj = self.get_cycle_subject(s["cycle"])
            self.lbl_timer_step.config(text=f"Ciclo {s['cycle']} [{subj}] — {s['stage']} ({s['type']})")
        else:
            self.lbl_timer_step.config(text="Nenhuma etapa selecionada")

        mins = self.timer_seconds_left // 60
        secs = self.timer_seconds_left % 60
        self.lbl_timer_clock.config(text=f"{mins:02d}:{secs:02d}")

    def toggle_timer(self):
        if self.timer_running:
            self.stop_timer()
        else:
            self.start_timer()

    def start_timer(self):
        steps = self.data["steps"]
        if not steps:
            return
        if not self.in_transition:
            if self.timer_step_index is None or not (0 <= self.timer_step_index < len(steps)):
                self.timer_step_index = self._find_first_pending_index()
            if self.timer_seconds_left <= 0 and self.timer_step_index is not None:
                self.timer_seconds_left = steps[self.timer_step_index]["duration"] * 60
                self.update_timer_label()

        self.timer_running = True
        self.btn_timer_toggle.config(text="⏸ Pausar")
        self._tick()

    def stop_timer(self, save: bool = True):
        self.timer_running = False
        self.btn_timer_toggle.config(text="▶ Iniciar")
        if self.timer_after_id:
            self.root.after_cancel(self.timer_after_id)
            self.timer_after_id = None
        if save:
            self.save_data()

    def reset_timer(self):
        self.stop_timer(save=False)
        if self.in_transition and self.transition_next_index is not None:
            target = self.transition_next_index
            self._clear_transition()
            self.load_step_in_timer(target, auto_start=False)
            return
        self._clear_transition()
        if self.timer_step_index is not None and 0 <= self.timer_step_index < len(self.data["steps"]):
            self.timer_seconds_left = self.data["steps"][self.timer_step_index]["duration"] * 60
        else:
            self.timer_seconds_left = 0
        self.update_timer_label()
        self.save_data()

    def _tick(self):
        if not self.timer_running:
            return

        steps = self.data["steps"]

        if self.in_transition:
            if self.transition_seconds_left > 1:
                self.transition_seconds_left -= 1
                self.update_timer_label()
                self.timer_after_id = self.root.after(1000, self._tick)
                return

            next_idx = self.transition_next_index
            self._clear_transition()
            if next_idx is not None and 0 <= next_idx < len(steps):
                self.timer_step_index = next_idx
                self.timer_seconds_left = steps[next_idx]["duration"] * 60
                self.apply_active_theme()
                self.save_data()
                self.timer_after_id = self.root.after(1000, self._tick)
                return

            self.stop_timer(save=True)
            self.update_timer_label()
            return

        if self.timer_seconds_left > 0:
            self.timer_seconds_left -= 1
            self.update_timer_label()
            self.tick_save_counter += 1
            if self.tick_save_counter >= 10:
                self.tick_save_counter = 0
                self.save_data()
            self.timer_after_id = self.root.after(1000, self._tick)
            return

        idx = self.timer_step_index
        cycle_finished = False
        step_desc = ""

        if idx is not None and 0 <= idx < len(steps):
            s = steps[idx]
            subj = self.get_cycle_subject(s["cycle"])
            step_desc = f"Ciclo {s['cycle']} [{subj}] — {s['stage']} ({s['type']})"
            if self.auto_complete_timer.get():
                s["done"] = True
                self._record_step_history(s, source="timer")
                self.update_row_visual(idx)
                self.update_summary_values()
                self.update_kpis()
                self._refresh_stats_if_visible()

            c_steps = [st for st in steps if st["cycle"] == s["cycle"]]
            is_last_of_cycle = (idx == len(steps) - 1) or (steps[idx + 1]["cycle"] != s["cycle"])
            cycle_finished = is_last_of_cycle or all(st["done"] for st in c_steps)

        if cycle_finished:
            play_sound_async(self.data["settings"].get("sound_cycle", "builtin:acorde_ciclo"), self.root)
        else:
            play_sound_async(self.data["settings"].get("sound_step", "builtin:sino_suave"), self.root)

        if self.auto_advance_timer.get() and idx is not None:
            next_idx = None
            for i in range(idx + 1, len(steps)):
                if not steps[i]["done"]:
                    next_idx = i
                    break

            if next_idx is not None:
                next_s = steps[next_idx]
                t_sec = self.get_transition_seconds()
                if t_sec > 0:
                    msg = (
                        f"Concluído: {step_desc}\n"
                        f"Folga de {t_sec}s antes de iniciar: "
                        f"Ciclo {next_s['cycle']} — {next_s['stage']} ({next_s['duration']} min)"
                    )
                    send_desktop_notification("Ciclo de Estudos", msg)

                    self.in_transition = True
                    self.transition_seconds_left = t_sec
                    self.transition_next_index = next_idx
                    self.update_row_visual(idx)
                    self.update_timer_label()
                    self.save_data()
                    self.timer_after_id = self.root.after(1000, self._tick)
                    return
                else:
                    msg = f"Concluído: {step_desc}\nIniciando: Ciclo {next_s['cycle']} — {next_s['stage']} ({next_s['duration']} min)"
                    send_desktop_notification("Ciclo de Estudos", msg)
                    self.timer_step_index = next_idx
                    self.timer_seconds_left = next_s["duration"] * 60
                    self.apply_active_theme()
                    self.save_data()
                    self.timer_after_id = self.root.after(1000, self._tick)
                    return
            else:
                self.stop_timer(save=True)
                send_desktop_notification("Ciclo de Estudos", "Parabéns! Todas as etapas foram concluídas!")
                return

        self.stop_timer(save=True)
        send_desktop_notification("Ciclo de Estudos", f"Etapa finalizada: {step_desc}")


if __name__ == "__main__":
    root = tk.Tk(className="cep-estudos")
    app = CicloEstudosApp(root)
    root.mainloop()
