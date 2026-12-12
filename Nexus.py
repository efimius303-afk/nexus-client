import ctypes, hashlib, json, os, random, re, shutil, subprocess, sys, threading, time, uuid, zipfile
from tkinter import filedialog
import customtkinter as ctk
import minecraft_launcher_lib as mclib

if sys.platform.startswith("win"):
    try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception: pass

ctk.set_appearance_mode("dark")

class NexusLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("NEXUS LAUNCHER // v5.1")
        self.geometry("1180x760")
        self.minsize(1000, 680)
        self.configure(fg_color="#090D16")

        self.base_dir = r"C:\cheat2.02"
        self.mc_dir = os.path.join(self.base_dir, "client_game")
        self.cfg_path = os.path.join(self.base_dir, "nexus_config.json")
        self.acc_path = os.path.join(self.base_dir, "nexus_accounts.json")
        self.vault_dir = os.path.join(self.base_dir, "vault")
        self.vault_db_path = os.path.join(self.vault_dir, "vault_index.json")
        self.menu_music_dir = os.path.join(self.base_dir, "music")
        self.battle_music_dir = os.path.join(self.base_dir, "battle")

        self.available_versions = ["1.21.11", "1.21.10", "1.21.9", "1.21.8", "1.21.7", "1.21.6", "1.21.5", "1.21.4", "1.21.3", "1.21.2", "1.21.1", "1.21", "1.20.6", "1.20.5", "1.20.1"]
        self.available_loaders = ["Fabric", "Quilt", "Forge", "Vanilla", "OptiFine"]
        self.resolutions = ["1920x1080", "1600x900", "1366x768", "1280x720"]
        self.hotkeys = {"R / К": 0x52, "N / Т": 0x4E, "F8": 0x77, "F9": 0x78}

        self.cfg = {
            "username": "Player1337", "auth_mode": "cracked", "nexus_user": "", "pro_active": False,
            "ram": 3, "potato": True, "full": False, "resolution": "1920x1080", "version": "1.21.1",
            "loader": "Fabric", "music": True, "combat_duration": 15, "hotkey": "R / К",
            "auto_copy_mod": True, "auto_clean_logs": False
        }

        for d in (self.base_dir, self.mc_dir, self.vault_dir, self.menu_music_dir, self.battle_music_dir):
            os.makedirs(d, exist_ok=True)

        self.cfg.update(self._load_json(self.cfg_path, {}))
        self.accounts = self._load_json(self.acc_path, {})
        self.vault_items = self._load_json(self.vault_db_path, [])
        self.music_playing = self.cfg.get("music", True)
        self.current_track, self.current_file, self.mc_process = None, None, None
        self.stop_music_flag, self.watcher_running, self.hotkey_running, self.was_game_running = False, False, False, False
        self.combat_timer = 0
        self.player_nick = self._get_active_username().lower()

        self.ui()
        self.set_icon()
        self.show_tab("play")
        self.start_log_watcher()
        self.start_music_thread()
        self.start_hotkey_listener()
        self.start_process_monitor()

    def _load_json(self, path, default):
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f: return json.load(f)
            except Exception: pass
        return default

    def _save_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)

    def _save_accounts(self): self._save_json(self.acc_path, self.accounts)
    def _save_vault(self): self._save_json(self.vault_db_path, self.vault_items)
    def _save_cfg(self): self._save_json(self.cfg_path, self.cfg)
    def _hash_pw(self, pw): return hashlib.sha256(pw.encode("utf-8")).hexdigest()

    def _get_active_username(self):
        if self.cfg.get("auth_mode") == "nexus" and self.cfg.get("nexus_user"): return self.cfg["nexus_user"]
        return self.cfg.get("username", "Player1337").strip() or "Player1337"

    def _is_game_running(self): return self.mc_process is not None and self.mc_process.poll() is None

    def start_process_monitor(self):
        def monitor():
            while True:
                running = self._is_game_running()
                if self.was_game_running and not running and self.cfg.get("auto_clean_logs", False):
                    self.after(500, lambda: self.clean_logs(silent=True))
                self.was_game_running = running
                time.sleep(1)
        threading.Thread(target=monitor, daemon=True).start()

    def _mci(self, cmd):
        if sys.platform.startswith("win"):
            try:
                buf = ctypes.create_unicode_buffer(255)
                ctypes.windll.winmm.mciSendStringW(cmd, buf, 254, 0)
                return buf.value
            except Exception: pass
        return ""

    def _play_audio(self, path):
        self._stop_audio()
        if path and os.path.exists(path):
            self._mci(f'open "{os.path.normpath(path)}" type mpegvideo alias nexus_bgm')
            self._mci("play nexus_bgm")

    def _stop_audio(self):
        if self._mci("status nexus_bgm mode") != "":
            self._mci("stop nexus_bgm")
            self._mci("close nexus_bgm")

    def get_random_track(self, folder, exclude=None):
        if not os.path.exists(folder): return None
        tracks = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith((".wav", ".mp3", ".wma"))]
        if not tracks: return None
        if exclude and len(tracks) > 1:
            flt = [t for t in tracks if os.path.normpath(t) != os.path.normpath(exclude)]
            if flt: tracks = flt
        return random.choice(tracks)

    def next_track(self):
        if not self.music_playing or (self._is_game_running() and self.combat_timer <= 0): return
        mode = "battle" if self.combat_timer > 0 else "menu"
        nt = self.get_random_track(self.battle_music_dir if mode == "battle" else self.menu_music_dir, self.current_file)
        if nt:
            self.current_track, self.current_file = mode, nt
            self.after(0, lambda p=nt: self._play_audio(p))

    def start_hotkey_listener(self):
        if self.hotkey_running or not sys.platform.startswith("win"): return
        self.hotkey_running = True
        def listener():
            was = False
            while True:
                try:
                    vk = self.hotkeys.get(self.cfg.get("hotkey", "R / К"), 0x52)
                    pressed = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
                    if pressed and not was: self.next_track()
                    was = pressed
                except Exception: pass
                time.sleep(0.05)
        threading.Thread(target=listener, daemon=True).start()

    def start_music_thread(self):
        self.stop_music_flag = False
        threading.Thread(target=self._music_loop, daemon=True).start()

    def _music_loop(self):
        while not self.stop_music_flag:
            if not self.music_playing:
                self.after(0, self._stop_audio)
                self.current_file = self.current_track = None
                time.sleep(1)
                continue
            if self.combat_timer > 0: self.combat_timer -= 1
            target = "battle" if self.combat_timer > 0 else ("menu" if not self._is_game_running() else "none")
            if target == "none":
                if self.current_track or self.current_file:
                    self.current_track = self.current_file = None
                    self.after(0, self._stop_audio)
            elif self.current_track != target or not self.current_file:
                self.current_track = target
                tf = self.get_random_track(self.battle_music_dir if target == "battle" else self.menu_music_dir, self.current_file)
                self.current_file = tf
                self.after(0, lambda p=tf: self._play_audio(p) if p else self._stop_audio())
            else:
                def chk(p=self.current_file, tm=target):
                    if self.music_playing and p and self._mci("status nexus_bgm mode") != "playing":
                        nxt = self.get_random_track(self.battle_music_dir if tm == "battle" else self.menu_music_dir, p) or p
                        self.current_file = nxt
                        self._play_audio(nxt)
                self.after(0, chk)
            time.sleep(1)

    def toggle_music(self):
        self.music_playing = not self.music_playing
        if self.music_playing:
            self.music_btn.configure(text="🔊  Музыка ВКЛ")
            self.current_file = self.current_track = None
            self.start_music_thread()
        else:
            self.music_btn.configure(text="🔇  Музыка ВЫКЛ")
            self.stop_music_flag = True
            self._stop_audio()
        self.cfg["music"] = self.music_playing
        self._save_cfg()
    def set_icon(self):
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
        if sys.platform.startswith("win") and os.path.exists(icon_path):
            try: self.iconbitmap(icon_path)
            except Exception: pass

    def ui(self):
        self.sidebar = ctk.CTkFrame(self, width=230, corner_radius=0, fg_color="#0D1322")
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        title_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        title_row.pack(pady=(30, 0), padx=20, fill="x")
        ctk.CTkLabel(title_row, text="NEXUS", font=("Segoe UI", 32, "bold"), text_color="#38BDF8").pack(side="left")
        self.pro_badge = ctk.CTkLabel(
            title_row, text="PRO", font=("Segoe UI", 11, "bold"),
            fg_color="#F59E0B" if self.cfg.get("pro_active") else "#1E293B",
            text_color="#090D16" if self.cfg.get("pro_active") else "#64748B",
            corner_radius=6, padx=6, pady=2
        )
        self.pro_badge.pack(side="left", padx=(8, 0), pady=(6, 0))

        ctk.CTkLabel(self.sidebar, text="LAUNCHER v5.1", font=("Segoe UI", 12, "bold"), text_color="#64748B").pack(pady=(0, 24), padx=20, anchor="w")

        self.nav_play = self.create_nav_btn(self.sidebar, "  Играть", "▶", lambda: self.show_tab("play"))
        self.nav_mods = self.create_nav_btn(self.sidebar, "  Моды", "📁", lambda: self.show_tab("mods"))
        self.nav_vault = self.create_nav_btn(self.sidebar, "  Хранилище", "📦", lambda: self.show_tab("vault"))
        self.nav_pro = self.create_nav_btn(self.sidebar, "  PRO Подписка", "⭐", lambda: self.show_tab("pro"))
        self.nav_settings = self.create_nav_btn(self.sidebar, "  Настройки", "⚙", lambda: self.show_tab("settings"))
        self.nav_logs = self.create_nav_btn(self.sidebar, "  Логи", "📄", lambda: self.show_tab("logs"))

        bottom_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_frame.pack(side="bottom", fill="x", padx=12, pady=18)

        self.music_btn = ctk.CTkButton(
            bottom_frame, text="🔊  Музыка ВКЛ" if self.music_playing else "🔇  Музыка ВЫКЛ",
            height=38, fg_color="#1E293B", hover_color="#334155",
            anchor="w", font=("Segoe UI", 12, "bold"), command=self.toggle_music
        )
        self.music_btn.pack(fill="x", pady=(0, 8))

        acc_frame = ctk.CTkFrame(bottom_frame, fg_color="#111827", corner_radius=12)
        acc_frame.pack(fill="x")
        self.acc_type_lbl = ctk.CTkLabel(
            acc_frame, text="NEXUS ID" if self.cfg.get("auth_mode") == "nexus" else "CRACKED АККАУНТ",
            font=("Segoe UI", 10, "bold"),
            text_color="#38BDF8" if self.cfg.get("auth_mode") == "nexus" else "#64748B"
        )
        self.acc_type_lbl.pack(anchor="w", padx=15, pady=(8, 0))
        self.acc_label = ctk.CTkLabel(acc_frame, text=self._get_active_username(), font=("Segoe UI", 15, "bold"), text_color="#E2E8F0")
        self.acc_label.pack(anchor="w", padx=15, pady=(0, 10))

        self.main = ctk.CTkFrame(self, fg_color="#090D16")
        self.main.pack(side="right", fill="both", expand=True, padx=32, pady=25)

        self.tab_play, self.tab_mods, self.tab_vault, self.tab_pro, self.tab_settings, self.tab_logs = [
            ctk.CTkFrame(self.main, fg_color="transparent") for _ in range(6)
        ]

        self.build_play_tab()
        self.build_mods_tab()
        self.build_vault_tab()
        self.build_pro_tab()
        self.build_settings_tab()
        self.build_logs_tab()

    def create_nav_btn(self, parent, text, icon_char, command):
        btn = ctk.CTkButton(
            parent, text=f"{icon_char}  {text}", height=44, corner_radius=10,
            fg_color="transparent", hover_color="#1E293B", anchor="w",
            font=("Segoe UI Symbol", 15, "bold"), text_color="#94A3B8", command=command
        )
        btn.pack(fill="x", padx=12, pady=2)
        return btn

    def show_tab(self, tab):
        for t in (self.tab_play, self.tab_mods, self.tab_vault, self.tab_pro, self.tab_settings, self.tab_logs):
            t.pack_forget()
        for b in (self.nav_play, self.nav_mods, self.nav_vault, self.nav_pro, self.nav_settings, self.nav_logs):
            b.configure(fg_color="transparent", text_color="#94A3B8", font=("Segoe UI Symbol", 15, "normal"))

        mapping = {
            "play": (self.tab_play, self.nav_play), "mods": (self.tab_mods, self.nav_mods),
            "vault": (self.tab_vault, self.nav_vault), "pro": (self.tab_pro, self.nav_pro),
            "settings": (self.tab_settings, self.nav_settings), "logs": (self.tab_logs, self.nav_logs)
        }
        if tab in mapping:
            mapping[tab][0].pack(fill="both", expand=True)
            mapping[tab][1].configure(fg_color="#2563EB", text_color="#FFFFFF", font=("Segoe UI Symbol", 15, "bold"))
            if tab == "mods": self.refresh_mods_list()
            elif tab == "vault": self.refresh_vault_list()

    def create_card(self, parent, title):
        frame = ctk.CTkFrame(parent, fg_color="#111827", corner_radius=15, border_width=1, border_color="#1E293B")
        frame.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(frame, text=title, font=("Segoe UI", 11, "bold"), text_color="#38BDF8").pack(anchor="w", padx=20, pady=(12, 8))
        return frame

    def build_play_tab(self):
        ctk.CTkLabel(self.tab_play, text="ГЛАВНОЕ МЕНЮ", font=("Segoe UI", 24, "bold"), text_color="#FFFFFF").pack(anchor="w", pady=(0, 12))

        prof_frame = self.create_card(self.tab_play, "ПРОФИЛЬ И АВТОРИЗАЦИЯ")
        self.auth_seg = ctk.CTkSegmentedButton(
            prof_frame, values=["Cracked", "Nexus ID"], command=self.on_auth_mode_change,
            selected_color="#2563EB", font=("Segoe UI", 13, "bold")
        )
        self.auth_seg.set("Nexus ID" if self.cfg.get("auth_mode") == "nexus" else "Cracked")
        self.auth_seg.pack(anchor="w", padx=20, pady=(0, 8))

        self.auth_container = ctk.CTkFrame(prof_frame, fg_color="transparent")
        self.auth_container.pack(fill="x", padx=20, pady=(0, 12))
        self.render_auth_controls()

        ver_frame = self.create_card(self.tab_play, "ВЕРСИЯ И ЗАГРУЗЧИК")
        ver_row = ctk.CTkFrame(ver_frame, fg_color="transparent")
        ver_row.pack(fill="x", padx=20, pady=(0, 14))

        self.version_menu = ctk.CTkOptionMenu(
            ver_row, values=self.available_versions, height=40, fg_color="#090D16",
            button_color="#1E293B", button_hover_color="#334155", dropdown_fg_color="#1E293B", font=("Segoe UI", 14)
        )
        self.version_menu.set(self.cfg.get("version", "1.21.1"))
        self.version_menu.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.loader_menu = ctk.CTkOptionMenu(
            ver_row, values=self.available_loaders, width=180, height=40, fg_color="#090D16",
            button_color="#1E293B", button_hover_color="#334155", dropdown_fg_color="#1E293B", font=("Segoe UI", 14, "bold")
        )
        self.loader_menu.set(self.cfg.get("loader", "Fabric"))
        self.loader_menu.pack(side="right")

        opt_frame = self.create_card(self.tab_play, "ОПТИМИЗАЦИЯ")
        ram_row = ctk.CTkFrame(opt_frame, fg_color="transparent")
        ram_row.pack(fill="x", padx=20, pady=(0, 5))
        ctk.CTkLabel(ram_row, text="Выделение памяти", font=("Segoe UI", 13)).pack(side="left")
        self.ram_lbl = ctk.CTkLabel(ram_row, text=f"{int(self.cfg['ram'])} ГБ", font=("Segoe UI", 13, "bold"), text_color="#38BDF8")
        self.ram_lbl.pack(side="right")

        self.ram = ctk.CTkSlider(
            opt_frame, from_=1, to=16, number_of_steps=15, button_color="#38BDF8",
            progress_color="#2563EB", command=lambda v: self.ram_lbl.configure(text=f"{int(v)} ГБ")
        )
        self.ram.set(self.cfg["ram"])
        self.ram.pack(fill="x", padx=20, pady=(0, 8))

        self.potato = ctk.CTkSwitch(opt_frame, text="Режим «Микроволновка» (FPS Boost)", progress_color="#2563EB", font=("Segoe UI", 13))
        if self.cfg["potato"]: self.potato.select()
        self.potato.pack(anchor="w", padx=20, pady=3)

        self.full = ctk.CTkSwitch(opt_frame, text="Запуск на весь экран", progress_color="#2563EB", font=("Segoe UI", 13))
        if self.cfg["full"]: self.full.select()
        self.full.pack(anchor="w", padx=20, pady=(3, 12))

        status_frame = ctk.CTkFrame(self.tab_play, fg_color="transparent")
        status_frame.pack(fill="x", side="bottom", pady=(5, 0))
        self.prog = ctk.CTkProgressBar(status_frame, height=8, fg_color="#1E293B", progress_color="#38BDF8", corner_radius=4)
        self.prog.set(0)
        self.prog.pack(fill="x", pady=(0, 6))
        self.stat = ctk.CTkLabel(status_frame, text="Готов к запуску", font=("Segoe UI", 12), text_color="#94A3B8")
        self.stat.pack(anchor="w")

        self.btn = ctk.CTkButton(
            self.tab_play, text="ЗАПУСТИТЬ ИГРУ", height=54, corner_radius=15,
            fg_color="#2563EB", hover_color="#1D4ED8", font=("Segoe UI", 20, "bold"), command=self.start
        )
        self.btn.pack(fill="x", side="bottom", pady=(8, 8))
    def on_auth_mode_change(self, val):
        self.cfg["auth_mode"] = "nexus" if val == "Nexus ID" else "cracked"
        self._save_cfg(); self.render_auth_controls(); self.update_acc_label()

    def render_auth_controls(self):
        for w in self.auth_container.winfo_children(): w.destroy()
        if self.cfg.get("auth_mode") == "cracked":
            self.nick = ctk.CTkEntry(self.auth_container, height=38, fg_color="#090D16", border_color="#1E293B", placeholder_text="Никнейм")
            self.nick.insert(0, self.cfg.get("username", "Player1337")); self.nick.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self.nick.bind("<KeyRelease>", lambda e: self.update_acc_label())
            ctk.CTkButton(self.auth_container, text="Рандом", width=100, height=38, fg_color="#1E293B", command=self.random_nick).pack(side="right")
        else:
            logged = self.cfg.get("nexus_user", "")
            if logged:
                ctk.CTkLabel(self.auth_container, text=f"Вход выполнен: {logged}", font=("Segoe UI", 14, "bold"), text_color="#10B981").pack(side="left")
                ctk.CTkButton(self.auth_container, text="Выйти", width=110, height=36, fg_color="#EF4444", command=self.nexus_logout).pack(side="right")
            else:
                self.nx_login_entry = ctk.CTkEntry(self.auth_container, height=36, width=170, fg_color="#090D16", placeholder_text="Логин"); self.nx_login_entry.pack(side="left", padx=(0, 6))
                self.nx_pass_entry = ctk.CTkEntry(self.auth_container, height=36, width=170, fg_color="#090D16", placeholder_text="Пароль", show="*"); self.nx_pass_entry.pack(side="left", padx=(0, 6))
                ctk.CTkButton(self.auth_container, text="Вход", width=85, height=36, fg_color="#2563EB", command=self.nexus_login).pack(side="left", padx=(0, 6))
                ctk.CTkButton(self.auth_container, text="Рег.", width=85, height=36, fg_color="#1E293B", command=self.nexus_register).pack(side="left")

    def nexus_register(self):
        l, p = self.nx_login_entry.get().strip(), self.nx_pass_entry.get().strip()
        if len(l) < 3 or len(p) < 3 or l.lower() in {k.lower() for k in self.accounts}: return self.stat.configure(text="Ошибка регистрации")
        self.accounts[l] = {"password": self._hash_pw(p), "uuid": str(uuid.uuid4()), "created": int(time.time())}
        self._save_accounts(); self.cfg["nexus_user"] = l; self._save_cfg(); self.render_auth_controls(); self.update_acc_label()

    def nexus_login(self):
        l, p = self.nx_login_entry.get().strip(), self.nx_pass_entry.get().strip()
        if self.accounts.get(l, {}).get("password") != self._hash_pw(p): return self.stat.configure(text="Неверный логин или пароль")
        self.cfg["nexus_user"] = l; self._save_cfg(); self.render_auth_controls(); self.update_acc_label()

    def nexus_logout(self):
        self.cfg["nexus_user"] = ""; self._save_cfg(); self.render_auth_controls(); self.update_acc_label()

    def update_acc_label(self):
        if self.cfg.get("auth_mode") == "cracked" and hasattr(self, "nick"):
            u = self.nick.get().strip() or "Player1337"
            self.cfg["username"] = u; self.acc_label.configure(text=u); self.acc_type_lbl.configure(text="CRACKED АККАУНТ", text_color="#64748B")
        else:
            self.acc_label.configure(text=self.cfg.get("nexus_user") or "Не выполнен вход"); self.acc_type_lbl.configure(text="NEXUS ID", text_color="#38BDF8")

    def random_nick(self):
        if hasattr(self, "nick"): self.nick.delete(0, "end"); self.nick.insert(0, f"Nexus_{random.randint(1000, 9999)}"); self.update_acc_label()

    def build_vault_tab(self):
        ctk.CTkLabel(self.tab_vault, text="ХРАНИЛИЩЕ КОНТЕНТА", font=("Segoe UI", 24, "bold")).pack(anchor="w", pady=(0, 12))
        up = self.create_card(self.tab_vault, "ЗАГРУЗИТЬ МОД ИЛИ РЕСУРСПАК")
        row = ctk.CTkFrame(up, fg_color="transparent"); row.pack(fill="x", padx=20, pady=(0, 14))
        self.vault_type_menu = ctk.CTkOptionMenu(row, values=["Мод (.jar)", "Ресурспак (.zip)"], width=160, height=36, fg_color="#090D16", button_color="#1E293B"); self.vault_type_menu.pack(side="left", padx=(0, 8))
        self.vault_ver_menu = ctk.CTkOptionMenu(row, values=self.available_versions, width=120, height=36, fg_color="#090D16", button_color="#1E293B"); self.vault_ver_menu.set("1.21.1"); self.vault_ver_menu.pack(side="left", padx=(0, 8))
        self.vault_ldr_menu = ctk.CTkOptionMenu(row, values=self.available_loaders + ["Любой"], width=130, height=36, fg_color="#090D16", button_color="#1E293B"); self.vault_ldr_menu.set("Fabric"); self.vault_ldr_menu.pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="+ Выбрать и загрузить", height=36, fg_color="#2563EB", font=("Segoe UI", 13, "bold"), command=self.upload_to_vault).pack(side="right", fill="x", expand=True)
        self.vault_scroll = ctk.CTkScrollableFrame(self.tab_vault, fg_color="#111827", corner_radius=12); self.vault_scroll.pack(fill="both", expand=True)

    def upload_to_vault(self):
        is_mod = self.vault_type_menu.get().startswith("Мод")
        fp = filedialog.askopenfilename(filetypes=[("Java Mod", "*.jar")] if is_mod else [("Resource Pack", "*.zip")])
        if not fp: return
        fn = os.path.basename(fp); sid = f"{int(time.time())}_{fn}"
        shutil.copy2(fp, os.path.join(self.vault_dir, sid))
        self.vault_items.append({"id": sid, "name": fn, "kind": "mod" if is_mod else "rp", "version": self.vault_ver_menu.get(), "loader": "Любой" if not is_mod else self.vault_ldr_menu.get()})
        self._save_vault(); self.refresh_vault_list()

    def refresh_vault_list(self):
        for w in self.vault_scroll.winfo_children(): w.destroy()
        if not self.vault_items: return ctk.CTkLabel(self.vault_scroll, text="В хранилище пока пусто", text_color="#64748B").pack(pady=30)
        for it in reversed(self.vault_items):
            row = ctk.CTkFrame(self.vault_scroll, fg_color="#1E293B", corner_radius=8); row.pack(fill="x", pady=3, padx=5)
            tag = "МОД" if it["kind"] == "mod" else "РЕСУРСПАК"
            ctk.CTkLabel(row, text=f"[{tag}] {it['name']} • {it['version']} ({it['loader']})", font=("Segoe UI", 12, "bold")).pack(side="left", padx=12, pady=10)
            ctk.CTkButton(row, text="Удалить", width=75, height=30, fg_color="#EF4444", command=lambda x=it: self.delete_from_vault(x)).pack(side="right", padx=8)
            ctk.CTkButton(row, text="В клиент", width=95, height=30, fg_color="#10B981", command=lambda x=it: self.install_from_vault(x)).pack(side="right", padx=4)

    def install_from_vault(self, it):
        src = os.path.join(self.vault_dir, it["id"]); sub = "mods" if it["kind"] == "mod" else "resourcepacks"
        os.makedirs(os.path.join(self.mc_dir, sub), exist_ok=True)
        if os.path.exists(src): shutil.copy2(src, os.path.join(self.mc_dir, sub, it["name"])); self.stat.configure(text=f"Установлено: {it['name']}")

    def delete_from_vault(self, it):
        p = os.path.join(self.vault_dir, it["id"])
        if os.path.exists(p): os.remove(p)
        self.vault_items = [x for x in self.vault_items if x["id"] != it["id"]]; self._save_vault(); self.refresh_vault_list()
    def build_pro_tab(self):
        ctk.CTkLabel(self.tab_pro, text="NEXUS PRO ПОДПИСКА", font=("Segoe UI", 24, "bold"), text_color="#FFFFFF").pack(anchor="w", pady=(0, 15))
        card = self.create_card(self.tab_pro, "БЕСПЛАТНЫЙ ДОСТУП НА ВРЕМЯ БЕТА-ТЕСТА")
        ctk.CTkLabel(
            card,
            text="Что открывает статус PRO:\n• Продвинутый профиль JVM (Low-Latency G1GC Pro)\n• Поддержка кастомного разрешения окна в полноэкранном режиме\n• Золотой бейдж PRO в профиле лаунчера\n• Приоритетное авто-обновление сборок модов",
            font=("Segoe UI", 14), text_color="#E2E8F0", justify="left"
        ).pack(anchor="w", padx=20, pady=(0, 15))
        self.pro_status_lbl = ctk.CTkLabel(
            card, text="Статус: АКТИВНА (Бесплатно)" if self.cfg.get("pro_active") else "Статус: Не активирована",
            font=("Segoe UI", 15, "bold"), text_color="#10B981" if self.cfg.get("pro_active") else "#F59E0B"
        )
        self.pro_status_lbl.pack(anchor="w", padx=20, pady=(0, 15))
        self.pro_btn = ctk.CTkButton(
            card, text="Отключить PRO" if self.cfg.get("pro_active") else "Активировать PRO бесплатно", height=45,
            fg_color="#1E293B" if self.cfg.get("pro_active") else "#F59E0B",
            text_color="#FFFFFF" if self.cfg.get("pro_active") else "#090D16",
            hover_color="#334155" if self.cfg.get("pro_active") else "#D97706",
            font=("Segoe UI", 14, "bold"), command=self.toggle_pro
        )
        self.pro_btn.pack(anchor="w", padx=20, pady=(0, 20))

    def toggle_pro(self):
        active = not self.cfg.get("pro_active", False)
        self.cfg["pro_active"] = active
        self._save_cfg()
        self.pro_badge.configure(fg_color="#F59E0B" if active else "#1E293B", text_color="#090D16" if active else "#64748B")
        self.pro_status_lbl.configure(text="Статус: АКТИВНА (Бесплатно)" if active else "Статус: Не активирована", text_color="#10B981" if active else "#F59E0B")
        self.pro_btn.configure(
            text="Отключить PRO" if active else "Активировать PRO бесплатно",
            fg_color="#1E293B" if active else "#F59E0B",
            text_color="#FFFFFF" if active else "#090D16",
            hover_color="#334155" if active else "#D97706"
        )

    def build_settings_tab(self):
        ctk.CTkLabel(self.tab_settings, text="НАСТРОЙКИ ЛАУНЧЕРА", font=("Segoe UI", 24, "bold"), text_color="#FFFFFF").pack(anchor="w", pady=(0, 15))

        audio_card = self.create_card(self.tab_settings, "АУДИО И БОЕВОЙ РЕЖИМ")
        dur_row = ctk.CTkFrame(audio_card, fg_color="transparent")
        dur_row.pack(fill="x", padx=20, pady=(0, 5))
        ctk.CTkLabel(dur_row, text="Длительность боевой музыки после удара:", font=("Segoe UI", 13)).pack(side="left")
        self.dur_lbl = ctk.CTkLabel(dur_row, text=f"{int(self.cfg['combat_duration'])} сек", font=("Segoe UI", 13, "bold"), text_color="#38BDF8")
        self.dur_lbl.pack(side="right")

        self.dur_slider = ctk.CTkSlider(
            audio_card, from_=5, to=60, number_of_steps=55, button_color="#38BDF8",
            progress_color="#2563EB", command=self.on_dur_change
        )
        self.dur_slider.set(self.cfg["combat_duration"])
        self.dur_slider.pack(fill="x", padx=20, pady=(0, 12))

        hk_row = ctk.CTkFrame(audio_card, fg_color="transparent")
        hk_row.pack(fill="x", padx=20, pady=(0, 15))
        ctk.CTkLabel(hk_row, text="Клавиша переключения трека:", font=("Segoe UI", 13)).pack(side="left")
        self.hk_menu = ctk.CTkOptionMenu(hk_row, values=list(self.hotkeys.keys()), width=140, fg_color="#090D16", button_color="#1E293B", command=self.on_hk_change)
        self.hk_menu.set(self.cfg.get("hotkey", "R / К"))
        self.hk_menu.pack(side="right")

        game_card = self.create_card(self.tab_settings, "ПАРАМЕТРЫ КЛИЕНТА И СБОРКИ")
        res_row = ctk.CTkFrame(game_card, fg_color="transparent")
        res_row.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(res_row, text="Разрешение экрана:", font=("Segoe UI", 13)).pack(side="left")
        self.res_menu = ctk.CTkOptionMenu(res_row, values=self.resolutions, width=140, fg_color="#090D16", button_color="#1E293B", command=self.on_res_change)
        self.res_menu.set(self.cfg.get("resolution", "1920x1080"))
        self.res_menu.pack(side="right")

        self.autocopy_sw = ctk.CTkSwitch(
            game_card, text="Автокопировать мод из cheat-template-1.21/build/libs перед запуском",
            progress_color="#2563EB", font=("Segoe UI", 13), command=self.on_autocopy_change
        )
        if self.cfg.get("auto_copy_mod", True): self.autocopy_sw.select()
        self.autocopy_sw.pack(anchor="w", padx=20, pady=(5, 8))

        self.autoclean_sw = ctk.CTkSwitch(
            game_card, text="Автоочистка старых логов (при запуске и после выхода из игры)",
            progress_color="#2563EB", font=("Segoe UI", 13), command=self.on_autoclean_change
        )
        if self.cfg.get("auto_clean_logs", False): self.autoclean_sw.select()
        self.autoclean_sw.pack(anchor="w", padx=20, pady=(4, 15))

        dir_row = ctk.CTkFrame(game_card, fg_color="transparent")
        dir_row.pack(fill="x", padx=20, pady=(0, 15))
        ctk.CTkButton(dir_row, text="📁 music", height=38, fg_color="#1E293B", hover_color="#334155", command=lambda: os.startfile(self.menu_music_dir)).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(dir_row, text="⚔ battle", height=38, fg_color="#1E293B", hover_color="#334155", command=lambda: os.startfile(self.battle_music_dir)).pack(side="left", expand=True, fill="x", padx=4)
        ctk.CTkButton(dir_row, text="📦 vault", height=38, fg_color="#1E293B", hover_color="#334155", command=lambda: os.startfile(self.vault_dir)).pack(side="left", expand=True, fill="x", padx=4)
        ctk.CTkButton(dir_row, text="📂 client", height=38, fg_color="#1E293B", hover_color="#334155", command=lambda: os.startfile(self.mc_dir)).pack(side="right", expand=True, fill="x", padx=(4, 0))

    def on_dur_change(self, val):
        sec = int(val); self.dur_lbl.configure(text=f"{sec} сек")
        self.cfg["combat_duration"] = sec; self._save_cfg()

    def on_hk_change(self, val): self.cfg["hotkey"] = val; self._save_cfg()
    def on_res_change(self, val): self.cfg["resolution"] = val; self._save_cfg()
    def on_autocopy_change(self): self.cfg["auto_copy_mod"] = bool(self.autocopy_sw.get()); self._save_cfg()
    def on_autoclean_change(self): self.cfg["auto_clean_logs"] = bool(self.autoclean_sw.get()); self._save_cfg()

    def build_mods_tab(self):
        header = ctk.CTkFrame(self.tab_mods, fg_color="transparent")
        header.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(header, text="УПРАВЛЕНИЕ МОДАМИ", font=("Segoe UI", 24, "bold"), text_color="#FFFFFF").pack(side="left")
        ctk.CTkButton(header, text="Обновить", width=120, height=35, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 12, "bold"), command=self.refresh_mods_list).pack(side="right")

        btn_frame = ctk.CTkFrame(self.tab_mods, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkButton(btn_frame, text="📁 Открыть mods", height=42, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 13), command=lambda: self.open_folder("mods")).pack(side="left", expand=True, fill="x", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="🚫 Открыть nosovmod", height=42, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 13), command=lambda: self.open_folder("nosovmod")).pack(side="left", expand=True, fill="x", padx=5)
        ctk.CTkButton(btn_frame, text="🧹 Очистить логи", height=42, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 13), command=self.clean_logs).pack(side="right", expand=True, fill="x", padx=(5, 0))

        self.mods_scroll = ctk.CTkScrollableFrame(self.tab_mods, fg_color="#111827", corner_radius=10)
        self.mods_scroll.pack(fill="both", expand=True)

    def refresh_mods_list(self):
        for w in self.mods_scroll.winfo_children(): w.destroy()
        mods_dir = os.path.join(self.mc_dir, "mods")
        nosov_dir = os.path.join(self.mc_dir, "nosovmod")
        os.makedirs(mods_dir, exist_ok=True); os.makedirs(nosov_dir, exist_ok=True)
        all_mods = [(f, loc, os.path.getsize(os.path.join(d, f))) for d, loc in ((mods_dir, "mods"), (nosov_dir, "nosovmod")) for f in os.listdir(d) if f.endswith(".jar")]
        if not all_mods:
            ctk.CTkLabel(self.mods_scroll, text="Модов не найдено", text_color="#64748B", font=("Segoe UI", 14)).pack(pady=30); return
        for fname, location, size in sorted(all_mods):
            row = ctk.CTkFrame(self.mods_scroll, fg_color="#1E293B", corner_radius=8)
            row.pack(fill="x", pady=3, padx=5)
            is_active = (location == "mods")
            ctk.CTkLabel(row, text="●", font=("Segoe UI", 20), text_color="#10B981" if is_active else "#EF4444", width=30).pack(side="left", padx=(10, 5), pady=10)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(info, text=fname, font=("Segoe UI", 12, "bold"), text_color="#E2E8F0", anchor="w").pack(anchor="w")
            ctk.CTkLabel(info, text=f"{size / 1024:.1f} KB | {location.upper()}", font=("Segoe UI", 10), text_color="#64748B", anchor="w").pack(anchor="w")
            ctk.CTkButton(
                row, text="ВКЛ" if is_active else "ВЫКЛ", width=70, height=32,
                fg_color="#10B981" if is_active else "#EF4444", hover_color="#059669" if is_active else "#DC2626",
                font=("Segoe UI", 11, "bold"), command=lambda f=fname, loc=location: self.toggle_mod(f, loc)
            ).pack(side="right", padx=10)

    def toggle_mod(self, fname, current_loc):
        mods_dir, nosov_dir = os.path.join(self.mc_dir, "mods"), os.path.join(self.mc_dir, "nosovmod")
        try:
            shutil.move(os.path.join(mods_dir if current_loc == "mods" else nosov_dir, fname), os.path.join(nosov_dir if current_loc == "mods" else mods_dir, fname))
            self.refresh_mods_list()
        except Exception: pass

    def build_logs_tab(self):
        header = ctk.CTkFrame(self.tab_logs, fg_color="transparent")
        header.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(header, text="ЖИВЫЕ ЛОГИ КЛИЕНТА", font=("Segoe UI", 24, "bold"), text_color="#FFFFFF").pack(side="left")
        ctk.CTkButton(header, text="Открыть latest.log", width=140, height=35, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 12, "bold"), command=self.open_latest_log).pack(side="right", padx=(8, 0))
        ctk.CTkButton(header, text="Очистить окно", width=120, height=35, fg_color="#1E293B", hover_color="#334155", font=("Segoe UI", 12, "bold"), command=self.clear_log_box).pack(side="right")

        self.log_box = ctk.CTkTextbox(self.tab_logs, fg_color="#111827", border_width=1, border_color="#1E293B", font=("Consolas", 12), text_color="#CBD5E1")
        self.log_box.pack(fill="both", expand=True)
        self.log_box.insert("0.0", "[NEXUS] Ожидание запуска клиента...\n")
        self.log_box.configure(state="disabled")

    def append_log_line(self, text):
        if not hasattr(self, "log_box"): return
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        if int(self.log_box.index("end-1c").split(".")[0]) > 400: self.log_box.delete("1.0", "50.0")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def clear_log_box(self):
        self.log_box.configure(state="normal"); self.log_box.delete("1.0", "end"); self.log_box.configure(state="disabled")

    def open_latest_log(self):
        lf = os.path.join(self.mc_dir, "logs", "latest.log")
        if os.path.exists(lf): os.startfile(lf)

    def open_folder(self, folder_name):
        path = os.path.join(self.mc_dir, folder_name)
        os.makedirs(path, exist_ok=True); os.startfile(path)

    def clean_logs(self, silent=False):
        logs_path = os.path.join(self.mc_dir, "logs")
        count = 0
        if os.path.exists(logs_path):
            for f in os.listdir(logs_path):
                try: os.remove(os.path.join(logs_path, f)); count += 1
                except Exception: pass
        if not silent: self.stat.configure(text=f"Удалено логов: {count}")

    def get_mod_info(self, jar_path):
        try:
            with zipfile.ZipFile(jar_path, "r") as z:
                names = z.namelist()
                if "fabric.mod.json" in names:
                    with z.open("fabric.mod.json") as f:
                        return "Fabric", json.load(f).get("depends", {}).get("minecraft", "*")
                if "quilt.mod.json" in names:
                    with z.open("quilt.mod.json") as f:
                        deps = json.load(f).get("quilt_loader", {}).get("depends", [])
                        mc = next((d.get("versions", "*") for d in deps if isinstance(d, dict) and d.get("id") == "minecraft"), "*")
                        return "Quilt", mc
                if "META-INF/mods.toml" in names or "META-INF/neoforge.mods.toml" in names:
                    return "Forge", "*"
        except Exception: pass
        return "Unknown", "*"

    def _parse_ver(self, v_str):
        nums = [int(x) for x in re.findall(r"\d+", str(v_str))]
        while len(nums) < 3: nums.append(0)
        return tuple(nums[:3])

    def _check_single_rule(self, mc_version, rule):
        rule = str(rule).strip()
        if not rule or rule == "*": return True
        mc_t = self._parse_ver(mc_version)
        tokens = re.findall(r"(?:>=|<=|>|<|~|\^|=)?\s*\d+(?:\.\d+)*(?:\.x|\.\*)?", rule)
        if not tokens: return True
        for tok in tokens:
            tok = tok.replace(" ", "")
            if tok.startswith(">=") and mc_t < self._parse_ver(tok[2:]): return False
            elif tok.startswith("<=") and mc_t > self._parse_ver(tok[2:]): return False
            elif tok.startswith(">") and not tok.startswith(">=") and mc_t <= self._parse_ver(tok[1:]): return False
            elif tok.startswith("<") and not tok.startswith("<=") and mc_t >= self._parse_ver(tok[1:]): return False
            elif tok.startswith("~"):
                b = self._parse_ver(tok[1:])
                if not (b <= mc_t < (b[0], b[1] + 1, 0)): return False
            elif tok.startswith("^"):
                b = self._parse_ver(tok[1:])
                if not (b <= mc_t < (b[0] + 1, 0, 0)): return False
            elif tok.endswith((".x", ".*")):
                pn = [int(x) for x in re.findall(r"\d+", tok[:-2])]
                if mc_t[:len(pn)] != tuple(pn): return False
            elif not tok.startswith((">", "<", "~", "^")) and mc_t != self._parse_ver(tok.lstrip("=")): return False
        return True

    def is_compatible(self, mc_version, selected_loader, mod_loader, version_range):
        if selected_loader in ("Vanilla", "OptiFine"): return False
        if mod_loader != "Unknown" and mod_loader != selected_loader:
            if not (selected_loader == "Quilt" and mod_loader == "Fabric"): return False
        if version_range == "*" or not version_range: return True
        if isinstance(version_range, list):
            return any(self._check_single_rule(mc_version, item) for item in version_range)
        branches = re.split(r",|\|\|", str(version_range))
        return any(self._check_single_rule(mc_version, b) for b in branches if b.strip())

    def manage_mods(self, selected_version, selected_loader):
        mods_dir, nosov_dir = os.path.join(self.mc_dir, "mods"), os.path.join(self.mc_dir, "nosovmod")
        os.makedirs(mods_dir, exist_ok=True); os.makedirs(nosov_dir, exist_ok=True)
        for fname in os.listdir(mods_dir):
            if fname.endswith(".jar"):
                m_ldr, vr = self.get_mod_info(os.path.join(mods_dir, fname))
                if not self.is_compatible(selected_version, selected_loader, m_ldr, vr):
                    shutil.move(os.path.join(mods_dir, fname), os.path.join(nosov_dir, fname))
        for fname in os.listdir(nosov_dir):
            if fname.endswith(".jar"):
                m_ldr, vr = self.get_mod_info(os.path.join(nosov_dir, fname))
                if self.is_compatible(selected_version, selected_loader, m_ldr, vr):
                    shutil.move(os.path.join(nosov_dir, fname), os.path.join(mods_dir, fname))
    def apply_potato(self):
        options_path = os.path.join(self.mc_dir, "options.txt")
        data = {}
        if os.path.exists(options_path):
            with open(options_path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if ":" in line:
                        k, v = line.strip().split(":", 1)
                        data[k] = v

        data.update({
            "renderDistance": "4", "simulationDistance": "5", "graphicsMode": "0",
            "ao": "false", "particles": "2", "renderClouds": "false",
            "entityShadows": "false", "biomeBlendRadius": "0", "mipmapLevels": "0",
            "enableVsync": "false", "maxFps": "260", "prioritizeChunkUpdates": "0",
            "entityDistanceScaling": "0.5"
        })

        with open(options_path, "w", encoding="utf-8") as f:
            for k, v in data.items():
                f.write(f"{k}:{v}\n")

    def start(self):
        if self.cfg.get("auth_mode") == "nexus" and not self.cfg.get("nexus_user"):
            self.stat.configure(text="Сначала войдите в Nexus ID или выберите Cracked!"); return

        self.btn.configure(state="disabled", text="ЗАГРУЗКА...")
        self.prog.set(0.1)
        self.stat.configure(text="Подготовка к запуску...")
        self.player_nick = self._get_active_username().lower()
        threading.Thread(target=self.run, daemon=True).start()

    def _is_combat_event(self, text):
        if "dealt_damage_counter" in text or "Loading " in text or "ResourceManager" in text:
            return False
        low = text.lower()
        nick = self.player_nick
        combat_markers = (
            "[nexus_combat]", "health:", "took ", "ударил", "нанёс",
            "нанес", "получил урон", "вступил в бой", "режим боя"
        )
        if any(m in low for m in combat_markers): return True
        if nick and nick in low:
            pvp_verbs = (
                "was slain by", "was shot by", "was killed by", "was blown up by",
                "hit the ground", "fell from", "burned to death",
                "убит", "убил", "повержен", "атакован", "hp", "❤"
            )
            if any(v in low for v in pvp_verbs): return True
        if "[chat]" in low and re.search(r"(\b\d+(\.\d+)?\s*(hp|хп|❤)|\[\d+/\d+\])", low):
            return True
        return False

    def start_log_watcher(self):
        if self.watcher_running: return
        self.watcher_running = True

        def watcher():
            log_file = os.path.join(self.mc_dir, "logs", "latest.log")
            last_size = os.path.getsize(log_file) if os.path.exists(log_file) else 0
            while True:
                if os.path.exists(log_file):
                    try:
                        current_size = os.path.getsize(log_file)
                        if current_size < last_size: last_size = 0
                        if current_size > last_size:
                            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                                f.seek(last_size)
                                new_data = f.read()
                                last_size = f.tell()
                            for line in new_data.splitlines():
                                self.after(0, lambda ln=line: self.append_log_line(ln))
                                if self._is_combat_event(line):
                                    self.combat_timer = int(self.cfg.get("combat_duration", 15))
                    except Exception: pass
                time.sleep(0.25)

        threading.Thread(target=watcher, daemon=True).start()

    def _find_version_id(self, sv, ldr):
        versions_dir = os.path.join(self.mc_dir, "versions")
        os.makedirs(versions_dir, exist_ok=True)
        for vname in os.listdir(versions_dir):
            vjson = os.path.join(versions_dir, vname, vname + ".json")
            if not os.path.isfile(vjson): continue
            low = vname.lower()
            if ldr == "Vanilla" and vname == sv: return vname
            if ldr == "Fabric" and low.startswith("fabric-loader-") and low.endswith("-" + sv): return vname
            if ldr == "Quilt" and low.startswith("quilt-loader-") and low.endswith("-" + sv): return vname
            if ldr == "Forge" and sv in low and "forge" in low: return vname
            if ldr == "OptiFine" and sv in low and "optifine" in low: return vname
        return None

    def run(self):
        max_val = [100]
        try:
            u = self._get_active_username()
            r = int(self.ram.get())
            pot = bool(self.potato.get())
            fl = bool(self.full.get())
            sv = self.version_menu.get()
            ldr = self.loader_menu.get()

            self.cfg.update({"ram": r, "potato": pot, "full": fl, "version": sv, "loader": ldr, "music": self.music_playing})
            if self.cfg.get("auth_mode") == "cracked": self.cfg["username"] = u
            self._save_cfg()

            if self.cfg.get("auto_clean_logs", False): self.clean_logs(silent=True)

            self.after(0, lambda: (self.stat.configure(text="Фильтрация модов..."), self.prog.set(0.25)))
            self.manage_mods(sv, ldr)

            if pot: self.apply_potato()

            if self.cfg.get("auto_copy_mod", True) and ldr in ("Fabric", "Quilt"):
                build_libs = os.path.join(self.base_dir, "cheat-template-1.21", "build", "libs")
                mods_dir = os.path.join(self.mc_dir, "mods")
                if os.path.isdir(build_libs):
                    for fname in os.listdir(build_libs):
                        if fname.endswith(".jar") and "-sources" not in fname and "-dev" not in fname:
                            m_ldr, vr = self.get_mod_info(os.path.join(build_libs, fname))
                            if self.is_compatible(sv, ldr, m_ldr, vr):
                                shutil.copy(os.path.join(build_libs, fname), os.path.join(mods_dir, fname))
                            break

            cb = {
                "setStatus": lambda t: self.after(0, lambda text=t[:42]: self.stat.configure(text=text)),
                "setProgress": lambda p: self.after(0, lambda val=min(1.0, p / max(1, max_val[0])): self.prog.set(val)),
                "setMax": lambda m: max_val.__setitem__(0, m)
            }

            vid = self._find_version_id(sv, ldr)
            if vid is None:
                self.after(0, lambda: (self.stat.configure(text=f"Установка {ldr} {sv}..."), self.prog.set(0.3)))
                if ldr == "Vanilla":
                    mclib.install.install_minecraft_version(sv, self.mc_dir, callback=cb)
                elif ldr == "Fabric":
                    mclib.fabric.install_fabric(sv, self.mc_dir, callback=cb)
                elif ldr == "Quilt":
                    mclib.quilt.install_quilt(sv, self.mc_dir, callback=cb)
                elif ldr == "Forge":
                    fv = mclib.forge.find_forge_version(sv)
                    if not fv: raise RuntimeError(f"Forge для {sv} не найден")
                    mclib.forge.install_forge_version(fv, self.mc_dir, callback=cb)
                elif ldr == "OptiFine":
                    raise RuntimeError(f"Установите OptiFine {sv} в {self.mc_dir} (кнопка Install в .jar)")
                vid = self._find_version_id(sv, ldr)
            else:
                self.after(0, lambda: (self.stat.configure(text=f"{ldr} {sv} готов, запуск..."), self.prog.set(0.75)))

            if vid is None: raise RuntimeError(f"Профиль {ldr} {sv} не найден")

            jvm_args = [
                f"-Xmx{r}G", f"-Xms{min(1, r)}G", "-XX:+UseG1GC",
                "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=50",
                "-XX:+DisableExplicitGC", "-XX:+UnlockExperimentalVMOptions",
                "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20",
                "-XX:G1HeapRegionSize=32M"
            ]
            if self.cfg.get("pro_active"): jvm_args.append("-XX:+UseStringDeduplication")

            player_uuid = (
                self.accounts[u]["uuid"]
                if self.cfg.get("auth_mode") == "nexus" and u in self.accounts
                else str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{u}"))
            )

            opts = {"username": u, "uuid": player_uuid, "token": "0", "jvmArguments": jvm_args}
            if fl:
                w, h = self.cfg.get("resolution", "1920x1080").split("x")
                opts.update({"customResolution": True, "resolutionWidth": w, "resolutionHeight": h})

            self.mc_process = subprocess.Popen(mclib.command.get_minecraft_command(vid, self.mc_dir, opts), cwd=self.mc_dir)
            self.after(0, lambda: (self.prog.set(1.0), self.stat.configure(text=f"Запущено: {ldr} {sv}!")))

        except Exception as e:
            err = str(e)[:100]
            self.after(0, lambda msg=err: (self.prog.set(0), self.stat.configure(text=f"Ошибка: {msg}")))
        finally:
            self.after(0, lambda: self.btn.configure(state="normal", text="ЗАПУСТИТЬ ИГРУ"))


if __name__ == "__main__":
    NexusLauncher().mainloop()
