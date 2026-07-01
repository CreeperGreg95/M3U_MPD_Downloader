# Version 1.0

import os
import re
import json
import time
import hashlib
import signal
import threading
import urllib.request
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ==============================================================================
# CONFIGURATION DU SERVEUR D'ORIGINE (À modifier uniquement dans le code source)
# ==============================================================================
DEP_SERVER_URL = "http://votre-serveur-originel.com/dep"
# ==============================================================================

class YtdlpApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Téléchargeur de Flux DASH/M3U8")
        self.root.geometry("650x650")
        self.root.minsize(550, 550)
        
        # Répertoire de base choisi par l'utilisateur
        self.app_dir = tk.StringVar(value="")
        
        # Variables de contrôle du processus actif
        self.process = None
        self.is_paused = False
        self.is_cancelled = False
        
        # Variables de téléchargement des dépendances
        self.current_download_file = tk.StringVar(value="")
        self.download_speed = tk.StringVar(value="0 KB/s")
        self.download_percent = tk.StringVar(value="0 %")
        self.verification_status = tk.StringVar(value="Statut : Non vérifié. Veuillez choisir un répertoire.")
        
        # Variables de l'interface principale
        self.video_url = tk.StringVar()
        self.referer_url = tk.StringVar(value="https://motogp.com")
        self.download_choice = tk.IntVar(value=3) # 1: Vidéo seule, 2: Audio seul, 3: Les deux
        self.must_merge = tk.BooleanVar(value=True)
        self.output_name = tk.StringVar(value="ma_video") # Nom du fichier final modifiable
        
        # Écrans (Frames)
        self.setup_frame = None
        self.main_frame = None
        
        # Lancement de l'interface initiale
        self.show_setup_interface()

    # --- CALCUL SHA-256 ---
    def get_file_sha256(self, filepath):
        sha256_hash = hashlib.sha256()
        try:
            with open(filepath, "rb") as f:
                for byte_block in iter(lambda: f.read(65536), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except FileNotFoundError:
            return None

    # --- ÉCRAN 1 : INTERFACE DE CONFIGURATION ET VALIDATION ---
    def show_setup_interface(self):
        if self.main_frame:
            self.main_frame.pack_forget()
            
        self.setup_frame = ttk.Frame(self.root, padding="20")
        self.setup_frame.pack(fill=tk.BOTH, expand=True)
        
        # Titre
        lbl_title = ttk.Label(self.setup_frame, text="Vérification des composants requis", font=('Helvetica', 12, 'bold'))
        lbl_title.pack(anchor=tk.W, pady=(0, 15))
        
        # Choix du répertoire de l'application
        dir_frame = ttk.Frame(self.setup_frame)
        dir_frame.pack(fill=tk.X, pady=10)
        ttk.Label(dir_frame, text="Répertoire de l'application (contient FFmpeg, YT-DLP, etc.) :").pack(anchor=tk.W)
        
        dir_select_frame = ttk.Frame(dir_frame)
        dir_select_frame.pack(fill=tk.X, pady=2)
        ttk.Entry(dir_select_frame, textvariable=self.app_dir, state="readonly").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.btn_browse_app = ttk.Button(dir_select_frame, text="Choisir le répertoire de l'app", command=self.browse_app_folder)
        self.btn_browse_app.pack(side=tk.RIGHT)
        
        # Bouton principal de vérification
        self.btn_verify = ttk.Button(self.setup_frame, text="Vérifier la conformité des fichiers", command=self.start_verification_thread)
        self.btn_verify.pack(fill=tk.X, pady=10, ipady=3)
        
        # Libellé d'état
        self.lbl_status = ttk.Label(self.setup_frame, textvariable=self.verification_status, wraplength=500, font=('Helvetica', 10, 'italic'))
        self.lbl_status.pack(anchor=tk.W, pady=10)
        
        # Bouton manuel pour lancer le téléchargement si nécessaire (désactivé par défaut)
        self.btn_start_dep_download = ttk.Button(self.setup_frame, text="Télécharger / Mettre à jour les outils requis", command=self.start_dependency_download, state=tk.DISABLED)
        self.btn_start_dep_download.pack(fill=tk.X, pady=5, ipady=3)
        
        # --- Zone de téléchargement (masquée par défaut) ---
        self.download_panel = ttk.LabelFrame(self.setup_frame, text=" Téléchargement en cours ", padding="10")
        
        # Widgets de progression de dépendances
        self.lbl_down_file = ttk.Label(self.download_panel, textvariable=self.current_download_file, font=('Helvetica', 10, 'bold'))
        self.lbl_down_file.pack(anchor=tk.W, pady=2)
        
        self.dep_progress_bar = ttk.Progressbar(self.download_panel, orient=tk.HORIZONTAL, mode='determinate')
        self.dep_progress_bar.pack(fill=tk.X, pady=10)
        
        stats_frame = ttk.Frame(self.download_panel)
        stats_frame.pack(fill=tk.X)
        ttk.Label(stats_frame, text="Pourcentage : ").pack(side=tk.LEFT)
        ttk.Label(stats_frame, textvariable=self.download_percent, font=('Helvetica', 9, 'bold')).pack(side=tk.LEFT, padx=(0, 20))
        ttk.Label(stats_frame, text="Débit : ").pack(side=tk.LEFT)
        ttk.Label(stats_frame, textvariable=self.download_speed, font=('Helvetica', 9, 'bold')).pack(side=tk.LEFT)

    def browse_app_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.app_dir.set(folder)
            self.verification_status.set("Répertoire sélectionné. Veuillez cliquer sur 'Vérifier la conformité des fichiers'.")
            self.btn_start_dep_download.config(state=tk.DISABLED)

    def start_verification_thread(self):
        folder = self.app_dir.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Attention", "Veuillez choisir un répertoire de l'app valide.")
            return
        
        self.btn_verify.config(state=tk.DISABLED)
        self.btn_browse_app.config(state=tk.DISABLED)
        self.btn_start_dep_download.config(state=tk.DISABLED)
        self.verification_status.set("Vérification en cours...")
        
        threading.Thread(target=self.verify_files_thread, daemon=True).start()

    def verify_files_thread(self):
        folder = self.app_dir.get().strip()
        server = DEP_SERVER_URL.rstrip("/")
        binaries = ["yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe"]
        
        hashes = {}
        try:
            hash_url = f"{server}/hashes.json"
            req = urllib.request.Request(hash_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=5) as response:
                hashes = json.loads(response.read().decode('utf-8'))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showwarning(
                "Avertissement", 
                f"Impossible de joindre le serveur d'origine ({e}).\n"
                "La conformité sera évaluée uniquement sur la présence des fichiers physiques."
            ))
        
        self.missing_or_outdated = []
        for b in binaries:
            filepath = os.path.join(folder, b)
            if not os.path.isfile(filepath):
                self.missing_or_outdated.append(b)
            elif hashes and b in hashes:
                local_hash = self.get_file_sha256(filepath)
                if local_hash != hashes[b]:
                    self.missing_or_outdated.append(b)
        
        if self.missing_or_outdated:
            self.root.after(0, self.on_verification_missing_files)
        else:
            self.root.after(0, self.show_main_interface)

    def on_verification_missing_files(self):
        self.btn_verify.config(state=tk.NORMAL)
        self.btn_browse_app.config(state=tk.NORMAL)
        missing_list = ", ".join(self.missing_or_outdated)
        self.verification_status.set(f"Statut : Des composants sont manquants ou obsolètes ({missing_list}).")
        self.btn_start_dep_download.config(state=tk.NORMAL)

    def start_dependency_download(self):
        self.btn_start_dep_download.config(state=tk.DISABLED)
        self.btn_verify.config(state=tk.DISABLED)
        self.btn_browse_app.config(state=tk.DISABLED)
        self.download_panel.pack(fill=tk.X, pady=10)
        
        threading.Thread(target=self.download_dependencies_thread, daemon=True).start()

    def download_dependencies_thread(self):
        folder = self.app_dir.get().strip()
        server = DEP_SERVER_URL.rstrip("/")
        
        for b in self.missing_or_outdated:
            url = f"{server}/{b}"
            dest = os.path.join(folder, b)
            self.root.after(0, lambda file=b: self.current_download_file.set(f"Fichier : {file}"))
            
            success = self.download_binary_with_progress(url, dest)
            if not success:
                self.root.after(0, self.on_verification_failed)
                return
        
        self.root.after(0, lambda: self.download_panel.pack_forget())
        self.root.after(0, self.start_verification_thread)

    def download_binary_with_progress(self, url, dest_path):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req) as response:
                total_size = int(response.info().get('Content-Length', 0))
                bytes_downloaded = 0
                
                start_time = time.time()
                last_time = start_time
                last_bytes = 0
                
                with open(dest_path, 'wb') as f:
                    while True:
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        bytes_downloaded += len(chunk)
                        
                        current_time = time.time()
                        elapsed = current_time - last_time
                        
                        if elapsed >= 0.5:
                            speed_bytes = (bytes_downloaded - last_bytes) / elapsed
                            speed_str = self.format_speed(speed_bytes)
                            last_time = current_time
                            last_bytes = bytes_downloaded
                            self.root.after(0, lambda s=speed_str: self.download_speed.set(s))
                            
                        percent = (bytes_downloaded / total_size) * 100 if total_size else 0
                        self.root.after(0, lambda p=percent: self.dep_progress_bar.config(value=p))
                        self.root.after(0, lambda p=percent: self.download_percent.set(f"{p:.1f} %"))
            return True
        except Exception as e:
            self.root.after(0, lambda err=e: messagebox.showerror("Erreur", f"Erreur de téléchargement : {err}"))
            return False

    def format_speed(self, bytes_per_sec):
        if bytes_per_sec >= 1024 * 1024:
            return f"{bytes_per_sec / (1024 * 1024):.2f} MB/s"
        elif bytes_per_sec >= 1024:
            return f"{bytes_per_sec / 1024:.2f} KB/s"
        else:
            return f"{bytes_per_sec:.2f} B/s"

    def on_verification_failed(self):
        self.btn_verify.config(state=tk.NORMAL)
        self.btn_browse_app.config(state=tk.NORMAL)
        self.btn_start_dep_download.config(state=tk.NORMAL)
        self.download_panel.pack_forget()
        messagebox.showerror("Erreur", "Le téléchargement des dépendances a échoué. Vérifiez votre connexion internet.")

    # --- ÉCRAN 2 : INTERFACE PRINCIPALE DE TÉLÉCHARGEMENT ---
    def show_main_interface(self):
        if self.setup_frame:
            self.setup_frame.pack_forget()
            
        self.main_frame = ttk.Frame(self.root, padding="15")
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Configuration des colonnes pour un alignement propre des boutons
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.columnconfigure(1, weight=1)
        self.main_frame.columnconfigure(2, weight=1)
        
        # --- BLOC : Configuration d'entrée & sortie ---
        config_frame = ttk.LabelFrame(self.main_frame, text=" Source et Destination ", padding="10")
        config_frame.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        config_frame.columnconfigure(1, weight=1)
        
        ttk.Label(config_frame, text="Dossier App :").grid(row=0, column=0, sticky=tk.W, padx=5, pady=2)
        lbl_folder = ttk.Label(config_frame, text=self.app_dir.get(), font=('Helvetica', 9, 'italic'), foreground="gray")
        lbl_folder.grid(row=0, column=1, columnspan=2, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(config_frame, text="Lien (.mpd / .m3u8) :").grid(row=1, column=0, sticky=tk.W, padx=5, pady=2)
        ttk.Entry(config_frame, textvariable=self.video_url).grid(row=1, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=5, pady=2)
        
        ttk.Label(config_frame, text="Referer (Optionnel) :").grid(row=2, column=0, sticky=tk.W, padx=5, pady=2)
        ttk.Entry(config_frame, textvariable=self.referer_url).grid(row=2, column=1, columnspan=2, sticky=(tk.W, tk.E), padx=5, pady=2)
        
        ttk.Label(config_frame, text="Nom fichier final :").grid(row=3, column=0, sticky=tk.W, padx=5, pady=2)
        entry_name = ttk.Entry(config_frame, textvariable=self.output_name, width=35)
        entry_name.grid(row=3, column=1, sticky=tk.W, padx=5, pady=2)
        ttk.Label(config_frame, text=".mp4").grid(row=3, column=2, sticky=tk.W, padx=5, pady=2)

        # --- BLOC : Choix de téléchargement ---
        options_frame = ttk.LabelFrame(self.main_frame, text=" Options de Téléchargement ", padding="10")
        options_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Radiobutton(options_frame, text="Télécharger uniquement la vidéo (Destination : /videos)", variable=self.download_choice, value=1, command=self.toggle_merge_checkbox).grid(row=0, column=0, sticky=tk.W, padx=5, pady=2)
        ttk.Radiobutton(options_frame, text="Télécharger uniquement l'audio (Destination : /audios)", variable=self.download_choice, value=2, command=self.toggle_merge_checkbox).grid(row=1, column=0, sticky=tk.W, padx=5, pady=2)
        ttk.Radiobutton(options_frame, text="Télécharger les deux (Destination : /final)", variable=self.download_choice, value=3, command=self.toggle_merge_checkbox).grid(row=2, column=0, sticky=tk.W, padx=5, pady=2)
        
        self.chk_merge = ttk.Checkbutton(options_frame, text="Fusionner l'audio et la vidéo (FFmpeg)", variable=self.must_merge)
        self.chk_merge.grid(row=3, column=0, sticky=tk.W, padx=25, pady=2)

        # --- BLOC : Boutons de contrôle (Télécharger, Pause, Annuler) ---
        self.btn_download = ttk.Button(self.main_frame, text="Télécharger", command=self.start_download)
        self.btn_download.grid(row=2, column=0, padx=5, pady=15, ipady=5, sticky=(tk.W, tk.E))
        
        self.btn_pause = ttk.Button(self.main_frame, text="Pause", command=self.toggle_pause, state=tk.DISABLED)
        self.btn_pause.grid(row=2, column=1, padx=5, pady=15, ipady=5, sticky=(tk.W, tk.E))
        
        self.btn_cancel = ttk.Button(self.main_frame, text="Annuler", command=self.cancel_download, state=tk.DISABLED)
        self.btn_cancel.grid(row=2, column=2, padx=5, pady=15, ipady=5, sticky=(tk.W, tk.E))

        # --- BLOC : Barre de progression et statistiques ---
        progress_frame = ttk.LabelFrame(self.main_frame, text=" État & Progression ", padding="10")
        progress_frame.grid(row=3, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        progress_frame.columnconfigure(1, weight=1)
        
        # Ligne d'information sur le fichier ou fragment actif
        ttk.Label(progress_frame, text="Fichier/Flux actif :").grid(row=0, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_active_file = ttk.Label(progress_frame, text="Aucun", font=('Helvetica', 9, 'bold'), foreground="blue")
        self.lbl_active_file.grid(row=0, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(progress_frame, text="Étape :").grid(row=1, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_stage = ttk.Label(progress_frame, text="En attente...", font=('Helvetica', 10, 'bold'))
        self.lbl_stage.grid(row=1, column=1, sticky=tk.W, padx=5, pady=2)
        
        self.progress_bar = ttk.Progressbar(progress_frame, orient=tk.HORIZONTAL, mode='determinate')
        self.progress_bar.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E), padx=5, pady=10)
        
        ttk.Label(progress_frame, text="Pourcentage :").grid(row=3, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_percent = ttk.Label(progress_frame, text="0 %")
        self.lbl_percent.grid(row=3, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(progress_frame, text="Débit :").grid(row=4, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_speed = ttk.Label(progress_frame, text="0 KB/s")
        self.lbl_speed.grid(row=4, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(progress_frame, text="Fragments :").grid(row=5, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_fragments = ttk.Label(progress_frame, text="0 / 0")
        self.lbl_fragments.grid(row=5, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(progress_frame, text="Temps estimé (ETA) :").grid(row=6, column=0, sticky=tk.W, padx=5, pady=2)
        self.lbl_eta = ttk.Label(progress_frame, text="--:--:--")
        self.lbl_eta.grid(row=6, column=1, sticky=tk.W, padx=5, pady=2)

    def toggle_merge_checkbox(self):
        if self.download_choice.get() in (1, 2):
            self.chk_merge.configure(state=tk.DISABLED)
            self.must_merge.set(False)
        else:
            self.chk_merge.configure(state=tk.NORMAL)
            self.must_merge.set(True)

    # --- CONTROLES PAUSE / REPRENDRE ---
    def toggle_pause(self):
        if not self.process:
            return
        pid = self.process.pid
        
        if not self.is_paused:
            # Mettre en pause (Suspendre le processus)
            try:
                if os.name == 'nt':
                    import ctypes
                    handle = ctypes.windll.kernel32.OpenProcess(0x0800, False, pid) # Access specifier: 0x0800
                    if handle:
                        ctypes.windll.ntdll.NtSuspendProcess(handle)
                        ctypes.windll.kernel32.CloseHandle(handle)
                else:
                    os.kill(pid, signal.SIGSTOP)
                
                self.is_paused = True
                self.btn_pause.config(text="Reprendre")
                self.lbl_stage.config(text="Mise en pause...")
            except Exception as e:
                messagebox.showerror("Erreur", f"Impossible de mettre en pause : {e}")
        else:
            # Reprendre le téléchargement
            try:
                if os.name == 'nt':
                    import ctypes
                    handle = ctypes.windll.kernel32.OpenProcess(0x0800, False, pid)
                    if handle:
                        ctypes.windll.ntdll.NtResumeProcess(handle)
                        ctypes.windll.kernel32.CloseHandle(handle)
                else:
                    os.kill(pid, signal.SIGCONT)
                
                self.is_paused = False
                self.btn_pause.config(text="Pause")
                self.lbl_stage.config(text="Reprise du téléchargement...")
            except Exception as e:
                messagebox.showerror("Erreur", f"Impossible de relancer le processus : {e}")

    # --- CONTROLE ANNULER ---
    def cancel_download(self):
        if not self.process:
            return
        if messagebox.askyesno("Confirmation", "Voulez-vous vraiment annuler le téléchargement en cours ?"):
            self.is_cancelled = True
            
            # Si le processus était en pause, on doit le réveiller avant de le tuer
            if self.is_paused:
                self.toggle_pause()
                
            try:
                self.process.kill()
            except Exception:
                pass
            
            self.lbl_stage.config(text="Téléchargement annulé.")
            self.lbl_active_file.config(text="Aucun")
            self.progress_bar.stop()
            self.progress_bar.config(mode='determinate', value=0)
            self.lbl_percent.config(text="0 %")
            self.lbl_speed.config(text="0 KB/s")
            self.lbl_fragments.config(text="0 / 0")
            self.lbl_eta.config(text="--:--:--")
            
            self.btn_download.config(state=tk.NORMAL)
            self.btn_pause.config(state=tk.DISABLED, text="Pause")
            self.btn_cancel.config(state=tk.DISABLED)
            self.is_paused = False

    def start_download(self):
        if not self.video_url.get().strip():
            messagebox.showwarning("Attention", "Veuillez entrer une URL valide.")
            return
        if not self.output_name.get().strip():
            messagebox.showwarning("Attention", "Veuillez entrer un nom de fichier final valide.")
            return
            
        self.btn_download.config(state=tk.DISABLED)
        self.btn_pause.config(state=tk.NORMAL, text="Pause")
        self.btn_cancel.config(state=tk.NORMAL)
        self.lbl_stage.config(text="Initialisation...")
        
        self.is_paused = False
        self.is_cancelled = False
        self.process = None
        
        threading.Thread(target=self.download_thread, daemon=True).start()

    def download_thread(self):
        folder = self.app_dir.get().strip()
        ytdlp_path = os.path.join(folder, "yt-dlp.exe")
        
        final_dir = os.path.join(folder, "final")
        video_dir = os.path.join(folder, "videos")
        audio_dir = os.path.join(folder, "audios")
        temp_dir = os.path.join(folder, "fragments")
        
        os.makedirs(final_dir, exist_ok=True)
        os.makedirs(video_dir, exist_ok=True)
        os.makedirs(audio_dir, exist_ok=True)
        os.makedirs(temp_dir, exist_ok=True)
        
        choice = self.download_choice.get()
        merge = self.must_merge.get()
        
        if choice == 1:
            home_dir = video_dir
        elif choice == 2:
            home_dir = audio_dir
        else:
            home_dir = final_dir
            
        cmd = [
            ytdlp_path, 
            "-N", "12", 
            "--newline",
            "-P", f"home:{home_dir}",
            "-P", f"temp:{temp_dir}"
        ]
        
        if self.referer_url.get().strip():
            cmd.extend(["--referer", self.referer_url.get().strip()])
            
        if choice == 1:
            cmd.extend(["-f", "bestvideo"])
            self.lbl_stage.config(text="Téléchargement : Vidéo seule")
        elif choice == 2:
            cmd.extend(["-f", "bestaudio"])
            self.lbl_stage.config(text="Téléchargement : Audio seul")
        elif choice == 3:
            if merge:
                cmd.extend(["-f", "bestvideo+bestaudio"])
                self.lbl_stage.config(text="Téléchargement : Vidéo + Audio (Fusion active)")
            else:
                cmd.extend(["-f", "bestvideo,bestaudio"])
                self.lbl_stage.config(text="Téléchargement : Vidéo + Audio (Pas de fusion)")
        
        cmd.extend(["-o", f"{self.output_name.get()}.%(ext)s"])
        cmd.extend(["--ffmpeg-location", folder])
        cmd.append(self.video_url.get().strip())
        
        percent_pat = re.compile(r'(\d+\.\d+)%')
        speed_pat = re.compile(r'at\s+(\S+iB/s|\S+B/s)')
        eta_pat = re.compile(r'ETA\s+(\S+)')
        frag_pat = re.compile(r'frag\s+(\d+)/(\d+)')
        
        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                encoding='utf-8',
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            
            while True:
                line = self.process.stdout.readline()
                if not line:
                    break
                
                # Récupération du nom du fichier ou fragment en cours
                if "Destination:" in line:
                    dest_file = line.split("Destination:", 1)[1].strip()
                    filename = os.path.basename(dest_file)
                    self.lbl_active_file.config(text=filename)
                elif "already been downloaded" in line:
                    match_dl = re.search(r'\[download\]\s+(.*?)\s+has already been downloaded', line)
                    if match_dl:
                        self.lbl_active_file.config(text=os.path.basename(match_dl.group(1).strip()))
                
                if "[merger]" in line or "Merging formats" in line:
                    self.lbl_stage.config(text="Fusion des fichiers (FFmpeg)...")
                    self.lbl_active_file.config(text="Assemblage final...")
                    self.progress_bar.config(mode='indeterminate')
                    self.progress_bar.start()
                
                percent_match = percent_pat.search(line)
                speed_match = speed_pat.search(line)
                eta_match = eta_pat.search(line)
                frag_match = frag_pat.search(line)
                
                if percent_match:
                    p = float(percent_match.group(1))
                    self.progress_bar.config(mode='determinate', value=p)
                    self.lbl_percent.config(text=f"{p} %")
                
                if speed_match:
                    self.lbl_speed.config(text=speed_match.group(1))
                    
                if eta_match:
                    self.lbl_eta.config(text=eta_match.group(1))
                    
                if frag_match:
                    self.lbl_fragments.config(text=f"{frag_match.group(1)} / {frag_match.group(2)}")
                    
            self.process.wait()
            
            # Ne rien afficher d'autre si l'utilisateur a annulé lui-même
            if self.is_cancelled:
                return
                
            if self.process.returncode == 0:
                self.root.after(0, self.download_success)
            else:
                self.root.after(0, lambda: self.download_failed(f"Code de retour : {self.process.returncode}"))
                
        except Exception as e:
            if not self.is_cancelled:
                self.root.after(0, lambda: self.download_failed(str(e)))

    def download_success(self):
        self.progress_bar.stop()
        self.progress_bar.config(mode='determinate', value=100)
        self.lbl_stage.config(text="Téléchargement terminé !")
        self.lbl_percent.config(text="100 %")
        self.lbl_active_file.config(text="Aucun")
        
        self.btn_download.config(state=tk.NORMAL)
        self.btn_pause.config(state=tk.DISABLED, text="Pause")
        self.btn_cancel.config(state=tk.DISABLED)
        messagebox.showinfo("Succès", f"Fichier enregistré sous '{self.output_name.get()}.mp4'")

    def download_failed(self, err_msg):
        self.progress_bar.stop()
        self.lbl_stage.config(text="Une erreur est survenue.")
        self.lbl_active_file.config(text="Aucun")
        
        self.btn_download.config(state=tk.NORMAL)
        self.btn_pause.config(state=tk.DISABLED, text="Pause")
        self.btn_cancel.config(state=tk.DISABLED)
        messagebox.showerror("Erreur", f"Échec du téléchargement :\n{err_msg}")

if __name__ == "__main__":
    root = tk.Tk()
    app = YtdlpApp(root)
    root.mainloop()