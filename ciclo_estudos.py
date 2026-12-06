#!/usr/bin/env python3
import csv
import json
import math
import os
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

# Cores
COLOR_BG = "#FFFFFF"
COLOR_HEADER = "#2E537D"
COLOR_TITLE = "#1F4E79"
COLOR_CARD_BG = "#F4F6F9"
COLOR_CARD_BORDER = "#8FA3B8"
COLOR_ROW_ALT = "#F2F6FC"
COLOR_ROW_DONE = "#EDEDED"
COLOR_ROW_ACTIVE = "#E3F0FF"
COLOR_TEXT = "#202124"
COLOR_TEXT_MUTED = "#7A7A7A"
COLOR_ACCENT = "#2E537D"
COLOR_ACCENT_LIGHT = "#4A7BB0"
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
            "cycle": cycle_num,
            "stage": f"Sessão {s}",
            "type": "Estudo",
            "duration": study_min,
            "done": False,
            "history_id": None,
        })
        if s < sessions:
            if short_min > 0:
                steps.append({
                    "cycle": cycle_num,
                    "stage": f"Intervalo {s}",
                    "type": "Intervalo",
                    "duration": short_min,
                    "done": False,
                    "history_id": None,
                })
        else:
            if long_min > 0:
                steps.append({
                    "cycle": cycle_num,
                    "stage": f"Intervalo {s}",
                    "type": "Descanso",
                    "duration": long_min,
                    "done": False,
                    "history_id": None,
                })
    return steps


def default_data():
    cfg = dict(DEFAULT_CYCLE_CONFIG)
    steps = []
    cycle_subjects = {}
    for c in range(1, 5):
        steps.extend(create_cycle_from_config(c, cfg))
        cycle_subjects[str(c)] = "Geral"
    return {
        "steps": steps,
        "cycle_subjects": cycle_subjects,
        "saved_subjects": ["Geral"],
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
        samples = []
        for i in range(int(sr * 1.2)):
            t = i / sr
            env = math.exp(-3.5 * t)
            val = 0.5 * math.sin(2 * math.pi * 880 * t) + 0.25 * math.sin(2 * math.pi * 1760 * t)
            samples.append(val * env * 0.6)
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
            val = 0.0
            for start, freq in notes:
                if t >= start:
                    lt = t - start
                    val += math.sin(2 * math.pi * freq * lt) * math.exp(-2.8 * lt) * 0.28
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

    # Linux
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
        else:
            if shutil.which("notify-send"):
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
                "O CEP foi criado para transformar seus estudos em blocos organizados e sustentáveis. "
                "Em vez de estudar sem rumo até cansar, você alterna sessões de foco profundo com pausas curtas "
                "e descansos estratégicos ao fim de cada ciclo."
            ),
            "items": [
                ("Ritmo consistente", "Por padrão, cada ciclo tem 3 sessões de 60 min de estudo, 2 pausas curtas de 7 min e 1 descanso de 20 min."),
                ("Progresso sempre salvo", "Tudo é salvo automaticamente no seu computador. Você pode fechar o app ou desligar o PC sem perder nada."),
                ("Histórico real de evolução", "Cada sessão de estudo concluída alimenta gráficos e estatísticas por dia, semana, mês, ano e assunto."),
            ],
        },
        {
            "icon": "📋",
            "title": "Painéis de Progresso e Tabela de Etapas",
            "subtitle": "Acompanhe sua meta do dia em tempo real",
            "intro": (
                "Na aba principal ('Ciclos de Estudo'), o topo mostra 4 cartões de resumo que se atualizam "
                "instantaneamente conforme você avança:"
            ),
            "items": [
                ("Cartões no topo", "Mostram o Progresso Geral (%), Ciclos Concluídos, Horas Estudadas (somente blocos de Estudo) e o Tempo Total Planejado (estudo + pausas)."),
                ("Tabela à esquerda", "Lista todas as etapas. Marque o checkbox ao concluir — etapas feitas ficam riscadas. Clique na Duração (min) para editar qualquer linha individualmente."),
                ("Botão ▶ na linha", "Carrega imediatamente aquela etapa no cronômetro do rodapé. A etapa ativa no timer fica destacada em azul claro."),
            ],
        },
        {
            "icon": "📚",
            "title": "Assuntos e Resumo por Ciclo",
            "subtitle": "Organize e separe o que você está estudando",
            "intro": (
                "No painel da direita você dá nome aos seus ciclos para depois filtrar quanto tempo dedicou "
                "a cada matéria ou projeto:"
            ),
            "items": [
                ("Assunto para todos os ciclos", "Digite ou escolha um assunto (ex.: Matemática, Programação, Inglês) e clique em 'Aplicar a todos'."),
                ("Assunto individual por ciclo", "Quer estudar matérias diferentes no mesmo dia? Clique diretamente no Assunto de um ciclo específico na tabela 'Resumo por Ciclo'."),
                ("Concluir ciclo inteiro", "A caixinha 'Concluído' na direita mostra quando um ciclo bateu 100% — e também permite marcar ou desmarcar um ciclo inteiro de uma só vez."),
            ],
        },
        {
            "icon": "⏱️",
            "title": "Timer Automático, Folga e Ajuste Fino",
            "subtitle": "Controle total sem precisar ficar olhando o relógio",
            "intro": (
                "A barra fixa no rodapé acompanha você em qualquer aba e conduz todo o fluxo de estudo e descanso:"
            ),
            "items": [
                ("Auto-avançar com folga", "Ao terminar uma etapa, o app conclui automaticamente, toca o som escolhido, aguarda a folga de 15s (não contada nas horas de estudo) e inicia a próxima etapa."),
                ("Ajuste fino (⚙️ Configurar)", "No topo, clique em '⚙️ Configurar' para mudar nº de sessões, tempos de estudo/pausa, tempo de folga ou aplicar modelos prontos (como Pomodoro 25/5)."),
                ("Toques e edição rápida", "Use '🔊 Sons' para escolher toques diferentes para fim de etapa e fim de ciclo. Você também pode clicar direto nos números do relógio (60:00) para ajustar o tempo restante na hora."),
            ],
        },
        {
            "icon": "📊",
            "title": "Estatísticas e Histórico Permanente",
            "subtitle": "Visualize sua constância e filtre por assunto",
            "intro": (
                "Clique na segunda aba ('📊 Estatísticas e Histórico') sempre que quiser ver sua evolução completa:"
            ),
            "items": [
                ("Filtro Global ou por Assunto", "Veja suas horas de Hoje, Esta Semana, Este Mês, Este Ano e Total Geral — incluindo sua sequência de dias seguidos estudando."),
                ("Gráficos interativos", "Alterne entre Últimos 7 dias, Últimos 30 dias, Últimos 12 meses e Comparativo por Assunto."),
                ("Resetar Progresso com segurança", "No dia seguinte, clique em 'Resetar Progresso' na aba de Ciclos para começar novos ciclos zerados: todo o seu histórico permanece salvo na aba Estatísticas (onde você também pode exportar CSV ou lançar sessões manuais)."),
            ],
        },
    ]

    def __init__(self, parent: tk.Tk, app: "CicloEstudosApp", first_run: bool = False):
        super().__init__(parent)
        self.app = app
        self.first_run = first_run
        self.step_idx = 0
        self.dont_show_var = tk.BooleanVar(value=True)

        self.title("Guia Rápido — Como usar o CEP")
        self.geometry("680x500")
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

        # Centraliza sobre a janela principal
        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - 680) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - 500) // 2
        self.geometry(f"+{max(40, px)}+{max(40, py)}")

    def _make_btn(self, parent, text, cmd, bg, fg):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief=tk.FLAT,
            font=self.app.f_card_sub, padx=12, pady=6, cursor="hand2"
        )

    def _build_ui(self):
        # Banner azul no topo
        self.banner = tk.Frame(self, bg=COLOR_TITLE, padx=24, pady=16)
        self.banner.pack(fill=tk.X)

        top_line = tk.Frame(self.banner, bg=COLOR_TITLE)
        top_line.pack(fill=tk.X)
        self.lbl_step_badge = tk.Label(top_line, text="PASSO 1 DE 5", font=(FONT_FAMILY, 9, "bold"), fg="#BFD7ED", bg=COLOR_TITLE)
        self.lbl_step_badge.pack(side=tk.LEFT)

        self.lbl_title = tk.Label(self.banner, text="", font=(FONT_FAMILY, 15, "bold"), fg="#FFFFFF", bg=COLOR_TITLE, anchor=tk.W)
        self.lbl_title.pack(fill=tk.X, pady=(4, 2))
        self.lbl_subtitle = tk.Label(self.banner, text="", font=(FONT_FAMILY, 10), fg="#DCE8F5", bg=COLOR_TITLE, anchor=tk.W)
        self.lbl_subtitle.pack(fill=tk.X)

        # Corpo
        self.body = tk.Frame(self, bg=COLOR_BG, padx=24, pady=14)
        self.body.pack(fill=tk.BOTH, expand=True)

        self.lbl_intro = tk.Label(
            self.body, text="", font=self.app.f_norm, fg=COLOR_TEXT, bg=COLOR_BG,
            wraplength=625, justify=tk.LEFT, anchor=tk.W
        )
        self.lbl_intro.pack(fill=tk.X, pady=(0, 12))

        self.cards_container = tk.Frame(self.body, bg=COLOR_BG)
        self.cards_container.pack(fill=tk.BOTH, expand=True)

        # Rodapé com navegação
        tk.Frame(self, bg="#E2E8F0", height=1).pack(fill=tk.X)
        footer = tk.Frame(self, bg=COLOR_CARD_BG, padx=20, pady=12)
        footer.pack(fill=tk.X)

        left_f = tk.Frame(footer, bg=COLOR_CARD_BG)
        left_f.pack(side=tk.LEFT)

        if self.first_run:
            tk.Checkbutton(
                left_f, text="Não mostrar ao abrir", variable=self.dont_show_var,
                bg=COLOR_CARD_BG, activebackground=COLOR_CARD_BG, font=self.app.f_card_sub, highlightthickness=0
            ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_btn(left_f, "Pular", self._finish, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT)

        self.lbl_dots = tk.Label(footer, text="", font=(FONT_FAMILY, 11), fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_dots.pack(side=tk.LEFT, expand=True)

        right_f = tk.Frame(footer, bg=COLOR_CARD_BG)
        right_f.pack(side=tk.RIGHT)
        self.btn_prev = self._make_btn(right_f, "← Anterior", self._prev_step, "#E9EEF5", COLOR_TEXT)
        self.btn_prev.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_next = self._make_btn(right_f, "Próximo →", self._next_step, COLOR_ACCENT, "#FFFFFF")
        self.btn_next.pack(side=tk.LEFT)

    def _render_step(self):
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
                self.cards_container, bg=COLOR_CARD_BG,
                highlightbackground="#D6E0EB", highlightthickness=1, padx=12, pady=8
            )
            card.pack(fill=tk.X, pady=(0, 8))
            tk.Label(card, text=f"▸ {heading}", font=self.app.f_bold, fg=COLOR_TITLE, bg=COLOR_CARD_BG, anchor=tk.W).pack(fill=tk.X)
            tk.Label(
                card, text=desc, font=self.app.f_card_sub, fg=COLOR_TEXT, bg=COLOR_CARD_BG,
                wraplength=600, justify=tk.LEFT, anchor=tk.W
            ).pack(fill=tk.X, pady=(2, 0))

        dots = "  ".join("●" if i == self.step_idx else "○" for i in range(total))
        self.lbl_dots.config(text=dots)

        self.btn_prev.config(state=tk.NORMAL if self.step_idx > 0 else tk.DISABLED)
        if self.step_idx == total - 1:
            self.btn_next.config(text="✓ Começar a Estudar!")
        else:
            self.btn_next.config(text="Próximo →")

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
# ABA 2: PAINEL DE ESTATÍSTICAS E HISTÓRICO
# ==============================================================================
class StatsPanel(tk.Frame):
    def __init__(self, parent, app: "CicloEstudosApp"):
        super().__init__(parent, bg=COLOR_BG)
        self.app = app
        self.filter_subject = tk.StringVar(value="Todos os assuntos (Global)")
        self.chart_mode = tk.StringVar(value="7d")
        self._build_ui()

    def _make_btn(self, parent, text, cmd, bg, fg):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief=tk.FLAT,
            font=self.app.f_card_sub, padx=10, pady=5, cursor="hand2"
        )

    def _build_ui(self):
        main = tk.Frame(self, bg=COLOR_BG, padx=20, pady=12)
        main.pack(fill=tk.BOTH, expand=True)

        top = tk.Frame(main, bg=COLOR_BG)
        top.pack(fill=tk.X)

        tk.Label(
            top, text="Painel de Estudos — Estatísticas e Histórico",
            font=self.app.f_title, fg=COLOR_TITLE, bg=COLOR_BG
        ).pack(side=tk.LEFT)

        flt = tk.Frame(top, bg=COLOR_BG)
        flt.pack(side=tk.RIGHT)
        tk.Label(flt, text="Filtrar assunto:", font=self.app.f_bold, fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT, padx=(0, 6))
        self.cb_filter = ttk.Combobox(flt, textvariable=self.filter_subject, state="readonly", width=26)
        self.cb_filter.pack(side=tk.LEFT)
        self.cb_filter.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        tk.Frame(main, bg=COLOR_TITLE, height=2).pack(fill=tk.X, pady=(6, 10))

        kpi_row = tk.Frame(main, bg=COLOR_BG)
        kpi_row.pack(fill=tk.X, pady=(0, 10))
        self.kpi_labels = {}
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
            card = tk.Frame(kpi_row, bg=COLOR_CARD_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1)
            card.grid(row=0, column=idx, sticky="nsew", padx=pad)
            tk.Label(card, text=title, font=self.app.f_card_title, fg="#444", bg=COLOR_CARD_BG).pack(pady=(6, 1))
            lbl_v = tk.Label(card, text="0.0 h", font=self.app.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
            lbl_v.pack()
            lbl_s = tk.Label(card, text="0 sessões", font=self.app.f_card_sub, fg="#5F6368", bg=COLOR_CARD_BG)
            lbl_s.pack(pady=(1, 6))
            self.kpi_labels[key] = (lbl_v, lbl_s)

        chart_wrap = tk.Frame(main, bg=COLOR_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1)
        chart_wrap.pack(fill=tk.X, pady=(0, 10))

        chart_hdr = tk.Frame(chart_wrap, bg=COLOR_CARD_BG, padx=10, pady=5)
        chart_hdr.pack(fill=tk.X)
        self.lbl_chart_title = tk.Label(chart_hdr, text="Evolução de Estudos", font=self.app.f_bold, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_chart_title.pack(side=tk.LEFT)

        mode_btns = tk.Frame(chart_hdr, bg=COLOR_CARD_BG)
        mode_btns.pack(side=tk.RIGHT)
        self.mode_buttons = {}
        for mode_id, mode_lbl in [("7d", "7 Dias"), ("30d", "30 Dias"), ("12m", "12 Meses"), ("subj", "Por Assunto")]:
            b = self._make_btn(mode_btns, mode_lbl, lambda m=mode_id: self.set_chart_mode(m), "#E9EEF5", COLOR_TEXT)
            b.pack(side=tk.LEFT, padx=2)
            self.mode_buttons[mode_id] = b

        self.chart_canvas = tk.Canvas(chart_wrap, height=185, bg=COLOR_BG, highlightthickness=0)
        self.chart_canvas.pack(fill=tk.X, padx=8, pady=5)
        self.chart_canvas.bind("<Configure>", lambda _e: self.draw_chart())

        nb = ttk.Notebook(main)
        nb.pack(fill=tk.BOTH, expand=True)

        tab_subj = tk.Frame(nb, bg=COLOR_BG, padx=6, pady=6)
        nb.add(tab_subj, text="  Resumo por Assunto  ")

        subj_cols = ("subject", "today", "week", "month", "total", "sessions", "share")
        self.tree_subj = ttk.Treeview(tab_subj, columns=subj_cols, show="headings", selectmode="browse")
        headers_subj = [
            ("subject", "Assunto (clique duplo para filtrar)", 240, tk.W),
            ("today", "Hoje", 95, tk.CENTER),
            ("week", "Semana", 95, tk.CENTER),
            ("month", "Mês", 95, tk.CENTER),
            ("total", "Total", 130, tk.CENTER),
            ("sessions", "Sessões", 80, tk.CENTER),
            ("share", "% Global", 85, tk.CENTER),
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
        self._make_btn(hist_bar, "+ Registrar Manual", self.open_manual_log_dialog, "#2E537D", "#FFFFFF").pack(side=tk.LEFT, padx=(0, 5))
        self._make_btn(hist_bar, "🗑️ Excluir Selecionado", self.delete_selected_record, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=(0, 5))
        self._make_btn(hist_bar, "📤 Exportar CSV", self.export_csv, "#E9EEF5", COLOR_TEXT).pack(side=tk.RIGHT)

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

    def set_chart_mode(self, mode: str):
        self.chart_mode.set(mode)
        self._update_mode_buttons()
        self.draw_chart()

    def _update_mode_buttons(self):
        cur = self.chart_mode.get()
        for m, btn in self.mode_buttons.items():
            if m == cur:
                btn.config(bg=COLOR_ACCENT, fg="#FFFFFF", activebackground=COLOR_ACCENT, activeforeground="#FFFFFF")
            else:
                btn.config(bg="#E9EEF5", fg=COLOR_TEXT, activebackground="#E9EEF5", activeforeground=COLOR_TEXT)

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

        self._update_mode_buttons()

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

    def draw_chart(self):
        c = self.chart_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50 or h < 50:
            return

        mode = self.chart_mode.get()
        records = self._get_filtered_history() if mode != "subj" else self.app.history
        today = datetime.now().date()

        labels, values_h = [], []

        if mode == "7d":
            self.lbl_chart_title.config(text=f"Horas Estudadas — Últimos 7 dias ({self.filter_subject.get()})")
            day_map = {today - timedelta(days=i): 0 for i in range(6, -1, -1)}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d in day_map:
                    day_map[d] += int(r.get("minutes", 0))
            for d, mins in day_map.items():
                labels.append(f"{WEEKDAYS_PT[d.weekday()]}\n{d.strftime('%d/%m')}")
                values_h.append(mins / 60.0)

        elif mode == "30d":
            self.lbl_chart_title.config(text=f"Horas Estudadas — Últimos 30 dias ({self.filter_subject.get()})")
            day_map = {today - timedelta(days=i): 0 for i in range(29, -1, -1)}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d in day_map:
                    day_map[d] += int(r.get("minutes", 0))
            for idx, (d, mins) in enumerate(day_map.items()):
                labels.append(d.strftime("%d") if (idx % 2 == 0 or idx == 29) else "")
                values_h.append(mins / 60.0)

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
            m_map = {k: 0 for k in month_keys}
            for r in records:
                d = self._parse_date(r.get("date", ""))
                if d and (d.year, d.month) in m_map:
                    m_map[(d.year, d.month)] += int(r.get("minutes", 0))
            for (yr, mo), mins in m_map.items():
                labels.append(f"{MONTHS_PT[mo - 1]}\n{str(yr)[2:]}")
                values_h.append(mins / 60.0)

        elif mode == "subj":
            self.lbl_chart_title.config(text="Horas Estudadas — Comparativo por Assunto (Global)")
            s_map = {}
            for r in self.app.history:
                s = r.get("subject", "Geral")
                s_map[s] = s_map.get(s, 0) + int(r.get("minutes", 0))
            for s, mins in sorted(s_map.items(), key=lambda x: x[1], reverse=True)[:10]:
                labels.append(s if len(s) <= 13 else s[:12] + "…")
                values_h.append(mins / 60.0)

        if not values_h or max(values_h) <= 0:
            c.create_text(
                w // 2, h // 2,
                text="Nenhum registro de estudo encontrado para este filtro/período.",
                font=self.app.f_norm, fill=COLOR_TEXT_MUTED
            )
            return

        pad_left, pad_right, pad_top, pad_bottom = 44, 18, 22, 34
        plot_w = max(1, w - pad_left - pad_right)
        plot_h = max(1, h - pad_top - pad_bottom)
        ceil_v = max(1.0, math.ceil(max(values_h) * 2) / 2.0)

        for s in range(5):
            frac = s / 4
            y = pad_top + plot_h * (1 - frac)
            c.create_line(pad_left, y, w - pad_right, y, fill="#E5E9F0", dash=(2, 2) if s > 0 else ())
            c.create_text(pad_left - 6, y, text=f"{ceil_v * frac:.1f}h", anchor=tk.E, font=(FONT_FAMILY, 8), fill="#5F6368")

        n = len(values_h)
        slot_w = plot_w / n
        bar_w = min(46, max(6, slot_w * 0.58))

        for i, (lbl, val) in enumerate(zip(labels, values_h)):
            cx = pad_left + slot_w * (i + 0.5)
            bar_h = (val / ceil_v) * plot_h
            y0, y1 = pad_top + plot_h - bar_h, pad_top + plot_h
            x0, x1 = cx - bar_w / 2, cx + bar_w / 2

            if val > 0:
                fill_col = COLOR_ACCENT if mode != "subj" or i % 2 == 0 else COLOR_ACCENT_LIGHT
                c.create_rectangle(x0, y0, x1, y1, fill=fill_col, outline="")
                if mode != "30d" or val >= ceil_v * 0.15:
                    txt = f"{val:.1f}h" if mode != "30d" else f"{val:.1f}"
                    c.create_text(cx, y0 - 8, text=txt, font=(FONT_FAMILY, 8, "bold"), fill=COLOR_TITLE)

            if lbl:
                c.create_text(cx, y1 + 15, text=lbl, font=(FONT_FAMILY, 8), fill=COLOR_TEXT, justify=tk.CENTER)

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
            self.tree_subj.insert(
                "", tk.END, iid=s,
                values=(
                    s,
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
            self.refresh()
            dlg.destroy()

        row_b = tk.Frame(body, bg=COLOR_BG)
        row_b.pack(fill=tk.X)
        self._make_btn(row_b, "Salvar", save_manual, COLOR_ACCENT, "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(row_b, "Cancelar", dlg.destroy, "#E9EEF5", COLOR_TEXT).pack(side=tk.RIGHT)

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
        self.root.geometry("1180x780")
        self.root.minsize(960, 640)
        self.root.configure(bg=COLOR_BG)

        ensure_builtin_sounds()
        self.data = self.load_data()
        self.history = self.load_history()
        self._migrate_initial_history_if_needed()

        self.row_widgets = []
        self.summary_widgets = {}
        self.summary_total_widgets = {}
        self.active_edit = None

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
        self.update_kpis()
        self.update_timer_label()
        self.update_transition_checkbox_label()
        self.stats_panel.refresh()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Abre o tutorial automaticamente na primeira execução
        if not self.data["settings"].get("tutorial_seen", False):
            self.root.after(300, lambda: self.open_tutorial(first_run=True))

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
                        }
                        for s in loaded["steps"]
                    ]
                if isinstance(loaded.get("cycle_subjects"), dict):
                    base["cycle_subjects"] = {str(k): str(v) for k, v in loaded["cycle_subjects"].items()}
                else:
                    cycles = sorted(set(s["cycle"] for s in base["steps"]))
                    base["cycle_subjects"] = {str(c): "Geral" for c in cycles}

                if isinstance(loaded.get("saved_subjects"), list) and loaded["saved_subjects"]:
                    base["saved_subjects"] = [str(x) for x in loaded["saved_subjects"]]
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
        self.data["settings"]["auto_complete"] = self.auto_complete_timer.get()
        self.data["settings"]["auto_advance"] = self.auto_advance_timer.get()
        if self.in_transition and self.transition_next_index is not None and 0 <= self.transition_next_index < len(self.data["steps"]):
            self.data["timer"]["step_index"] = self.transition_next_index
            self.data["timer"]["seconds_left"] = self.data["steps"][self.transition_next_index]["duration"] * 60
        else:
            self.data["timer"]["step_index"] = self.timer_step_index
            self.data["timer"]["seconds_left"] = self.timer_seconds_left
        self.data["current_subject"] = self.current_subject_var.get().strip() or "Geral"
        atomic_write_json(DATA_FILE, self.data)

    def save_history(self):
        atomic_write_json(HISTORY_FILE, self.history)

    def get_cycle_subject(self, cycle_num: int) -> str:
        return self.data.setdefault("cycle_subjects", {}).get(str(cycle_num), "Geral")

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
        self.save_data()
        self.save_history()
        self.root.destroy()

    def _build_ui(self):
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

        tk.Label(
            top_bar, text="Ciclo de Estudos — Controle e Progresso",
            font=self.f_title, fg=COLOR_TITLE, bg=COLOR_BG
        ).pack(side=tk.LEFT)

        btn_frame = tk.Frame(top_bar, bg=COLOR_BG)
        btn_frame.pack(side=tk.RIGHT)

        self._make_btn(btn_frame, "+ Ciclo", self.add_cycle, "#2E537D", "#FFFFFF").pack(side=tk.LEFT, padx=3)
        self._make_btn(btn_frame, "- Ciclo", self.remove_last_cycle, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)
        self._make_btn(btn_frame, "⚙️ Configurar", self.open_cycle_settings, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)
        self._make_btn(btn_frame, "🔊 Sons", self.open_sound_settings, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)
        self._make_btn(btn_frame, "Resetar Progresso", self.reset_progress, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)
        self._make_btn(btn_frame, "❓ Ajuda", lambda: self.open_tutorial(first_run=False), "#E9EEF5", COLOR_TITLE).pack(side=tk.LEFT, padx=(3, 0))

        tk.Frame(main, bg=COLOR_TITLE, height=2).pack(fill=tk.X, pady=(6, 12))

        kpi_frame = tk.Frame(main, bg=COLOR_BG)
        kpi_frame.pack(fill=tk.X, pady=(0, 12))
        kpi_frame.columnconfigure(0, weight=3)
        kpi_frame.columnconfigure(1, weight=2)
        kpi_frame.columnconfigure(2, weight=2)
        kpi_frame.columnconfigure(3, weight=3)

        c1 = self._make_card(kpi_frame, 0, padx=(0, 6))
        tk.Label(c1, text="Progresso Geral", font=self.f_card_title, fg="#444", bg=COLOR_CARD_BG).pack(pady=(8, 2))
        self.lbl_prog_pct = tk.Label(c1, text="0.0%", font=self.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_prog_pct.pack(pady=(0, 6))
        self.prog_canvas = tk.Canvas(c1, height=16, bg="#E2E8F0", highlightthickness=0)
        self.prog_canvas.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.prog_canvas.bind("<Configure>", lambda _e: self._draw_progress_bar())

        c2 = self._make_card(kpi_frame, 1, padx=(0, 6))
        tk.Label(c2, text="Ciclos Concluídos", font=self.f_card_title, fg="#444", bg=COLOR_CARD_BG).pack(pady=(8, 2))
        self.lbl_cycles_done = tk.Label(c2, text="0 / 4", font=self.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_cycles_done.pack()
        self.lbl_steps_done = tk.Label(c2, text="Etapas: 0 / 24", font=self.f_card_sub, fg="#5F6368", bg=COLOR_CARD_BG)
        self.lbl_steps_done.pack(pady=(2, 8))

        c3 = self._make_card(kpi_frame, 2, padx=(0, 12))
        tk.Label(c3, text="Horas Estudadas", font=self.f_card_title, fg="#444", bg=COLOR_CARD_BG).pack(pady=(8, 2))
        self.lbl_hours_done = tk.Label(c3, text="0.0 h", font=self.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_hours_done.pack()
        self.lbl_hours_total = tk.Label(c3, text="de 12.0 h de estudo", font=self.f_card_sub, fg="#5F6368", bg=COLOR_CARD_BG)
        self.lbl_hours_total.pack(pady=(2, 8))

        c4 = self._make_card(kpi_frame, 3, padx=(0, 0))
        tk.Label(c4, text="Tempo Total Planejado", font=self.f_card_title, fg="#444", bg=COLOR_CARD_BG).pack(pady=(8, 2))
        self.lbl_planned_total = tk.Label(c4, text="14h 16min", font=self.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG)
        self.lbl_planned_total.pack()
        self.lbl_planned_sub = tk.Label(c4, text="12h estudo + 2h 16min pausas", font=self.f_card_sub, fg="#5F6368", bg=COLOR_CARD_BG)
        self.lbl_planned_sub.pack(pady=(2, 8))

        content = tk.Frame(main, bg=COLOR_BG)
        content.pack(fill=tk.BOTH, expand=True)

        left_wrap = tk.Frame(content, bg=COLOR_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1)
        left_wrap.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))

        hdr_left = tk.Frame(left_wrap, bg=COLOR_HEADER)
        hdr_left.pack(fill=tk.X)
        cols = [
            ("Ciclo", tk.W, 2),
            ("Etapa", tk.W, 3),
            ("Tipo", tk.W, 2),
            ("Duração (min)", tk.CENTER, 2),
            ("Concluído", tk.CENTER, 2),
            ("Timer", tk.CENTER, 1),
        ]
        for idx, (text, anchor, wt) in enumerate(cols):
            hdr_left.columnconfigure(idx, weight=wt, uniform="left_tbl")
            tk.Label(
                hdr_left, text=text, font=self.f_tbl_hdr, fg="#FFFFFF", bg=COLOR_HEADER, anchor=anchor, padx=8, pady=7
            ).grid(row=0, column=idx, sticky="ew")

        scroll_box = tk.Frame(left_wrap, bg=COLOR_BG)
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

        right_wrap = tk.Frame(content, bg=COLOR_BG, width=440)
        right_wrap.pack(side=tk.RIGHT, fill=tk.Y)
        right_wrap.pack_propagate(False)

        subj_bar = tk.Frame(right_wrap, bg=COLOR_CARD_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1, padx=10, pady=8)
        subj_bar.pack(fill=tk.X, pady=(0, 10))

        tk.Label(subj_bar, text="Assunto dos ciclos:", font=self.f_bold, fg=COLOR_TITLE, bg=COLOR_CARD_BG).pack(anchor=tk.W, pady=(0, 4))
        subj_row = tk.Frame(subj_bar, bg=COLOR_CARD_BG)
        subj_row.pack(fill=tk.X)
        self.cb_default_subject = ttk.Combobox(subj_row, textvariable=self.current_subject_var, values=self.get_all_known_subjects())
        self.cb_default_subject.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.cb_default_subject.bind("<Return>", lambda _e: self.apply_subject_to_all_cycles())
        self._make_btn(subj_row, "Aplicar a todos", self.apply_subject_to_all_cycles, "#2E537D", "#FFFFFF").pack(side=tk.RIGHT)

        self.summary_box = tk.Frame(right_wrap, bg=COLOR_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1)
        self.summary_box.pack(fill=tk.X)

        tk.Label(
            right_wrap,
            text="Dicas rápidas:\n• Use '⚙️ Configurar' para editar tempos, nº de sessões e folga.\n• Clique na duração de qualquer linha ou no relógio do timer\n  para ajustar o tempo na hora. Clique em '❓ Ajuda' para ver o guia.",
            font=self.f_card_sub, fg="#5F6368", bg=COLOR_BG, justify=tk.LEFT
        ).pack(anchor=tk.W, pady=(10, 0))

        # ---- RODAPÉ FIXO: Timer Integrado ----
        timer_wrap = tk.Frame(outer, bg=COLOR_BG, padx=12, pady=10)
        timer_wrap.pack(fill=tk.X)

        self.timer_bar = tk.Frame(timer_wrap, bg=COLOR_CARD_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1, padx=12, pady=8)
        self.timer_bar.pack(fill=tk.X)

        tk.Label(self.timer_bar, text="⏱ Timer:", font=self.f_bold, fg=COLOR_TITLE, bg=COLOR_CARD_BG).pack(side=tk.LEFT)
        self.lbl_timer_step = tk.Label(self.timer_bar, text="Nenhuma etapa", font=self.f_norm, fg=COLOR_TEXT, bg=COLOR_CARD_BG)
        self.lbl_timer_step.pack(side=tk.LEFT, padx=(6, 14))

        self.clock_box = tk.Frame(self.timer_bar, bg=COLOR_CARD_BG)
        self.clock_box.pack(side=tk.LEFT, padx=(0, 12))
        self.lbl_timer_clock = tk.Label(self.clock_box, text="60:00", font=self.f_card_val, fg=COLOR_TITLE, bg=COLOR_CARD_BG, cursor="xterm")
        self.lbl_timer_clock.pack()
        self.lbl_timer_clock.bind("<Button-1>", self.start_timer_clock_edit)

        self.btn_timer_toggle = self._make_btn(self.timer_bar, "▶ Iniciar", self.toggle_timer, "#2E537D", "#FFFFFF")
        self.btn_timer_toggle.pack(side=tk.LEFT, padx=3)
        self._make_btn(self.timer_bar, "↺ Reiniciar", self.reset_timer, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)
        self._make_btn(self.timer_bar, "⏭ Próxima", self.skip_to_next_step, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=3)

        self.chk_auto_advance = tk.Checkbutton(
            self.timer_bar, text="Auto-avançar (15s folga)", variable=self.auto_advance_timer, command=self.save_data,
            bg=COLOR_CARD_BG, activebackground=COLOR_CARD_BG, font=self.f_card_sub, highlightthickness=0
        )
        self.chk_auto_advance.pack(side=tk.RIGHT, padx=(8, 0))

        tk.Checkbutton(
            self.timer_bar, text="Concluir ao zerar", variable=self.auto_complete_timer, command=self.save_data,
            bg=COLOR_CARD_BG, activebackground=COLOR_CARD_BG, font=self.f_card_sub, highlightthickness=0
        ).pack(side=tk.RIGHT)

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
            self.canvas.yview_scroll(-2, "units")

    def _on_mousewheel_down(self, event):
        if event.widget.winfo_toplevel() == self.root and self._is_cycles_tab_active():
            self.canvas.yview_scroll(2, "units")

    def _on_mousewheel_win(self, event):
        if event.widget.winfo_toplevel() == self.root and self._is_cycles_tab_active():
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _make_card(self, parent, col, padx):
        frame = tk.Frame(parent, bg=COLOR_CARD_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1)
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
            self.prog_canvas.create_rectangle(0, 0, fill_w, h, fill="#2E537D", outline="")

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
        is_done = step["done"]
        is_break = step["type"] != "Estudo"
        is_active = (index == self.timer_step_index) and not self.in_transition

        if is_done:
            return COLOR_ROW_DONE, COLOR_TEXT_MUTED, (self.f_strike_italic if is_break else self.f_strike)
        if is_active:
            return COLOR_ROW_ACTIVE, COLOR_TITLE, (self.f_italic if is_break else self.f_bold)
        if is_break:
            return COLOR_ROW_ALT, COLOR_TEXT, self.f_italic
        return COLOR_BG, COLOR_TEXT, self.f_norm

    def update_row_visual(self, index: int):
        if index is None or not (0 <= index < len(self.row_widgets)):
            return
        step = self.data["steps"][index]
        w = self.row_widgets[index]
        bg, fg, fnt = self._row_style(index)

        w["lbl_cycle"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_stage"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_type"].config(bg=bg, fg=fg, font=fnt)
        w["lbl_dur"].config(text=str(step["duration"]), bg=bg, fg=fg, font=fnt)
        w["chk_cell"].config(bg=bg)
        w["checkbox"].set_bg(bg)
        w["checkbox"].set_checked(step["done"])
        w["timer_cell"].config(bg=bg)
        w["btn_play"].config(bg=bg, activebackground=bg)

    def update_summary_values(self):
        steps = self.data["steps"]
        cycles = sorted(set(s["cycle"] for s in steps))
        total_done = 0
        total_all = len(steps)
        concluded_cycles = 0

        for c in cycles:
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
                sw["lbl_subject"].config(text=self.get_cycle_subject(c))
                sw["lbl_steps"].config(text=f"{c_done} / {c_total}")
                sw["lbl_pct"].config(text=f"{c_pct:.1f}%")
                sw["checkbox"].set_checked(c_finished)

        total_pct = (total_done / total_all * 100) if total_all else 0.0
        if self.summary_total_widgets:
            self.summary_total_widgets["lbl_steps"].config(text=f"{total_done} / {total_all}")
            self.summary_total_widgets["lbl_pct"].config(text=f"{total_pct:.1f}%")
            self.summary_total_widgets["lbl_cycles"].config(text=f"{concluded_cycles} / {len(cycles)}")

    def rebuild_tables_full(self):
        self._build_left_table()
        self._build_summary_table()

    def _build_left_table(self):
        for w in self.table_body.winfo_children():
            w.destroy()
        self.row_widgets = []

        weights = [2, 3, 2, 2, 2, 1]
        for idx, wt in enumerate(weights):
            self.table_body.columnconfigure(idx, weight=wt, uniform="left_tbl")

        for i, step in enumerate(self.data["steps"]):
            bg, fg, fnt = self._row_style(i)

            lbl_cycle = tk.Label(self.table_body, text=f"Ciclo {step['cycle']}", font=fnt, fg=fg, bg=bg, anchor=tk.W, padx=8, pady=5)
            lbl_cycle.grid(row=i, column=0, sticky="nsew")

            lbl_stage = tk.Label(self.table_body, text=step["stage"], font=fnt, fg=fg, bg=bg, anchor=tk.W, padx=8, pady=5)
            lbl_stage.grid(row=i, column=1, sticky="nsew")

            lbl_type = tk.Label(self.table_body, text=step["type"], font=fnt, fg=fg, bg=bg, anchor=tk.W, padx=8, pady=5)
            lbl_type.grid(row=i, column=2, sticky="nsew")

            lbl_dur = tk.Label(self.table_body, text=str(step["duration"]), font=fnt, fg=fg, bg=bg, anchor=tk.CENTER, padx=8, pady=5, cursor="xterm")
            lbl_dur.grid(row=i, column=3, sticky="nsew")
            lbl_dur.bind("<Button-1>", lambda _e, idx=i, w=lbl_dur: self.start_duration_edit(idx, w))

            chk_cell = tk.Frame(self.table_body, bg=bg)
            chk_cell.grid(row=i, column=4, sticky="nsew")
            cb = CanvasCheckbox(chk_cell, checked=step["done"], command=lambda idx=i: self.toggle_step(idx), bg=bg)
            cb.pack(expand=True, pady=2)

            timer_cell = tk.Frame(self.table_body, bg=bg)
            timer_cell.grid(row=i, column=5, sticky="nsew")
            btn_play = tk.Button(
                timer_cell, text="▶", command=lambda idx=i: self.load_step_in_timer(idx, auto_start=False),
                bg=bg, fg=COLOR_TITLE, activebackground=bg, relief=tk.FLAT,
                font=self.f_card_sub, cursor="hand2", padx=2, pady=0
            )
            btn_play.pack(expand=True)

            self.row_widgets.append({
                "lbl_cycle": lbl_cycle, "lbl_stage": lbl_stage, "lbl_type": lbl_type,
                "lbl_dur": lbl_dur, "chk_cell": chk_cell, "checkbox": cb,
                "timer_cell": timer_cell, "btn_play": btn_play,
            })

    def _build_summary_table(self):
        for w in self.summary_box.winfo_children():
            w.destroy()
        self.summary_widgets = {}

        headers = [
            ("Ciclo", tk.W, 2),
            ("Assunto", tk.W, 4),
            ("Etapas", tk.CENTER, 2),
            ("Progresso", tk.E, 2),
            ("Concluído", tk.CENTER, 2),
        ]
        for col, (text, anchor, wt) in enumerate(headers):
            self.summary_box.columnconfigure(col, weight=wt)
            tk.Label(
                self.summary_box, text=text, font=self.f_tbl_hdr, fg="#FFFFFF", bg=COLOR_HEADER, anchor=anchor, padx=6, pady=7
            ).grid(row=0, column=col, sticky="ew")

        steps = self.data["steps"]
        cycles = sorted(set(s["cycle"] for s in steps))

        for r_idx, c in enumerate(cycles, start=1):
            bg = COLOR_ROW_ALT if r_idx % 2 == 0 else COLOR_BG
            tk.Label(self.summary_box, text=f"Ciclo {c}", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.W, padx=6, pady=6).grid(row=r_idx, column=0, sticky="nsew")

            lbl_subj = tk.Label(self.summary_box, text=self.get_cycle_subject(c), font=self.f_norm, fg=COLOR_TITLE, bg=bg, anchor=tk.W, padx=6, pady=6, cursor="xterm")
            lbl_subj.grid(row=r_idx, column=1, sticky="nsew")
            lbl_subj.bind("<Button-1>", lambda _e, cyc=c, w=lbl_subj: self.start_cycle_subject_edit(cyc, w))

            lbl_st = tk.Label(self.summary_box, text="0 / 6", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.CENTER, padx=6, pady=6)
            lbl_st.grid(row=r_idx, column=2, sticky="nsew")
            lbl_pct = tk.Label(self.summary_box, text="0.0%", font=self.f_norm, fg=COLOR_TEXT, bg=bg, anchor=tk.E, padx=6, pady=6)
            lbl_pct.grid(row=r_idx, column=3, sticky="nsew")

            chk_wrap = tk.Frame(self.summary_box, bg=bg)
            chk_wrap.grid(row=r_idx, column=4, sticky="nsew")
            cb = CanvasCheckbox(chk_wrap, checked=False, command=lambda cyc=c: self.toggle_cycle(cyc), bg=bg)
            cb.pack(expand=True, pady=2)

            self.summary_widgets[c] = {"lbl_subject": lbl_subj, "lbl_steps": lbl_st, "lbl_pct": lbl_pct, "checkbox": cb}

        total_row = len(cycles) + 1
        tk.Frame(self.summary_box, bg="#444746", height=1).grid(row=total_row, column=0, columnspan=5, sticky="ew")

        r_tot = total_row + 1
        tk.Label(self.summary_box, text="Total", font=self.f_bold, fg=COLOR_TEXT, bg=COLOR_ROW_ALT, anchor=tk.W, padx=6, pady=7).grid(row=r_tot, column=0, columnspan=2, sticky="nsew")
        lbl_tot_st = tk.Label(self.summary_box, text="0 / 24", font=self.f_bold, fg=COLOR_TEXT, bg=COLOR_ROW_ALT, anchor=tk.CENTER, padx=6, pady=7)
        lbl_tot_st.grid(row=r_tot, column=2, sticky="nsew")
        lbl_tot_pct = tk.Label(self.summary_box, text="0.0%", font=self.f_bold, fg=COLOR_TEXT, bg=COLOR_ROW_ALT, anchor=tk.E, padx=6, pady=7)
        lbl_tot_pct.grid(row=r_tot, column=3, sticky="nsew")
        lbl_tot_cyc = tk.Label(self.summary_box, text="0 / 4", font=self.f_bold, fg=COLOR_TEXT, bg=COLOR_ROW_ALT, anchor=tk.CENTER, padx=6, pady=7)
        lbl_tot_cyc.grid(row=r_tot, column=4, sticky="nsew")

        self.summary_total_widgets = {"lbl_steps": lbl_tot_st, "lbl_pct": lbl_tot_pct, "lbl_cycles": lbl_tot_cyc}
        self.update_summary_values()

    # ---- Configuração Fina de Ciclos e Tempos ----
    def open_cycle_settings(self):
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

        tk.Label(body, text="Ajuste Fino de Ciclos e Tempos", font=self.f_bold, fg=COLOR_TITLE, bg=COLOR_BG).pack(anchor=tk.W, pady=(0, 8))

        tk.Label(body, text="Modelos rápidos (1 clique):", font=self.f_card_sub, fg="#5F6368", bg=COLOR_BG).pack(anchor=tk.W)
        preset_row = tk.Frame(body, bg=COLOR_BG)
        preset_row.pack(fill=tk.X, pady=(4, 12))

        def set_preset(sess, st, sh, lg):
            v_sessions.set(sess)
            v_study.set(st)
            v_short.set(sh)
            v_long.set(lg)
            update_preview()

        presets = [
            ("Padrão 60/7/20", 3, 60, 7, 20),
            ("Pomodoro 25/5/15", 4, 25, 5, 15),
            ("Blocos 50/10/20", 3, 50, 10, 20),
            ("Sprint 45/5/15", 4, 45, 5, 15),
        ]
        for lbl, sess, st, sh, lg in presets:
            self._make_btn(preset_row, lbl, lambda a=sess, b=st, c=sh, d=lg: set_preset(a, b, c, d), "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=(0, 5))

        grid = tk.Frame(body, bg=COLOR_BG)
        grid.pack(fill=tk.X, pady=(0, 10))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=0)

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

        preview_box = tk.Frame(body, bg=COLOR_CARD_BG, highlightbackground=COLOR_CARD_BORDER, highlightthickness=1, padx=10, pady=8)
        preview_box.pack(fill=tk.X, pady=(4, 10))
        lbl_preview = tk.Label(preview_box, text="", font=self.f_card_sub, fg=COLOR_TITLE, bg=COLOR_CARD_BG, justify=tk.LEFT)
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
            text="Manter etapas já concluídas (quando compatível) — o histórico salvo nunca é apagado",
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
            self.update_timer_label()
            self.save_data()
            win.destroy()

        footer = tk.Frame(body, bg=COLOR_BG)
        footer.pack(fill=tk.X)
        self._make_btn(footer, "Aplicar", apply_settings, COLOR_ACCENT, "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(footer, "Cancelar", win.destroy, "#E9EEF5", COLOR_TEXT).pack(side=tk.RIGHT)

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
                    if idx_s < len(old_c_steps) and old_c_steps[idx_s]["type"] == st["type"] and old_c_steps[idx_s]["done"]:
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
        self.update_timer_label()

    # ---- Edição de Assuntos e Ações ----
    def apply_subject_to_all_cycles(self):
        subj = self.current_subject_var.get().strip() or "Geral"
        self.current_subject_var.set(subj)
        self.register_subject_name(subj)
        cycles = sorted(set(s["cycle"] for s in self.data["steps"]))
        for c in cycles:
            self.data["cycle_subjects"][str(c)] = subj
            self._sync_cycle_subject_in_history(c, subj)
        self.update_summary_values()
        self.update_timer_label()
        self.save_data()
        self._refresh_stats_if_visible()

    def start_cycle_subject_edit(self, cycle_num: int, target_label: tk.Label):
        if self.active_edit and self.active_edit.winfo_exists():
            self.active_edit.destroy()

        var = tk.StringVar(value=self.get_cycle_subject(cycle_num))
        cb = ttk.Combobox(self.summary_box, textvariable=var, values=self.get_all_known_subjects(), font=self.f_norm)
        info = target_label.grid_info()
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
            self.update_summary_values()
            self.update_timer_label()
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
            if self.timer_step_index is not None and self.timer_step_index >= len(self.data["steps"]):
                self.stop_timer(save=False)
                self._clear_transition()
                self.timer_step_index = self._find_first_pending_index()
                if self.timer_step_index is not None:
                    self.timer_seconds_left = self.data["steps"][self.timer_step_index]["duration"] * 60
            self.rebuild_tables_full()
            self.update_kpis()
            self.update_timer_label()
            self.save_data()

    def reset_progress(self):
        if messagebox.askyesno(
            "Resetar Progresso",
            "Deseja iniciar novos ciclos desmarcando as etapas atuais?\n\n(Todo o seu histórico de horas estudadas continuará salvo na aba Estatísticas!)",
        ):
            self.stop_timer(save=False)
            self._clear_transition()
            for i, s in enumerate(self.data["steps"]):
                s["done"] = False
                s["history_id"] = None
                self.update_row_visual(i)
            old_idx = self.timer_step_index
            self.timer_step_index = 0 if self.data["steps"] else None
            if self.timer_step_index is not None:
                self.timer_seconds_left = self.data["steps"][0]["duration"] * 60
                self.update_row_visual(old_idx)
                self.update_row_visual(self.timer_step_index)
            self.update_summary_values()
            self.update_kpis()
            self.update_timer_label()
            self.save_data()

    # ---- Configurações de Som ----
    def open_sound_settings(self):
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

        tk.Label(body, text="Escolha os toques de aviso", font=self.f_bold, fg=COLOR_TITLE, bg=COLOR_BG).pack(anchor=tk.W, pady=(0, 10))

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

            self._make_btn(row, "📁 Arquivo...", choose_file, "#E9EEF5", COLOR_TEXT).pack(side=tk.LEFT, padx=(6, 3))
            self._make_btn(row, "▶ Testar", lambda: play_sound_async(current_ref[0], self.root), "#2E537D", "#FFFFFF").pack(side=tk.LEFT)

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

        self._make_btn(footer, "Salvar", save_and_close, "#2E537D", "#FFFFFF").pack(side=tk.RIGHT, padx=(6, 0))
        self._make_btn(footer, "Cancelar", win.destroy, "#E9EEF5", COLOR_TEXT).pack(side=tk.RIGHT)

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
        old_idx = self.timer_step_index
        self.timer_step_index = index
        self.timer_seconds_left = self.data["steps"][index]["duration"] * 60
        self.update_row_visual(old_idx)
        self.update_row_visual(index)
        self.update_timer_label()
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
        self.lbl_timer_clock.config(fg=COLOR_TITLE)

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
                old_idx = self.timer_step_index
                self.timer_step_index = next_idx
                self.timer_seconds_left = steps[next_idx]["duration"] * 60
                self.update_row_visual(old_idx)
                self.update_row_visual(next_idx)
                self.update_timer_label()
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
                    old_idx = self.timer_step_index
                    self.timer_step_index = next_idx
                    self.timer_seconds_left = next_s["duration"] * 60
                    self.update_row_visual(old_idx)
                    self.update_row_visual(next_idx)
                    self.update_timer_label()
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
    root = tk.Tk()
    app = CicloEstudosApp(root)
    root.mainloop()
