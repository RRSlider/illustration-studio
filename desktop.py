"""Illustration Studio Dev desktop host. All Studio requests stay on loopback."""

import os, sys, threading, socket, subprocess, time
from pathlib import Path
from PySide6.QtCore import Qt, QUrl, QTimer, QStandardPaths
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
import studio, updater, batch

here = Path(__file__).resolve().parent
app = QApplication(sys.argv[:1])
app.setApplicationName("Illustration Studio Dev")
app.setDesktopFileName("illustration-studio-dev")
app.setWindowIcon(QIcon(str(here / "studio-icon.svg")))
studio.desktop_mode = True
studio.endpoint = "http://127.0.0.1:8188/api/"
server = studio.ThreadingHTTPServer(("127.0.0.1", 0), studio.Handler)
studio.host = "127.0.0.1:" + str(server.server_port)
base = "http://" + studio.host + studio.token
threading.Thread(target=server.serve_forever, daemon=True).start()
windows = set()
downloads = set()
smoke = "--self-test" in sys.argv
updates_enabled = (
    not smoke
    and os.environ.get("STUDIO_DEV_LAUNCHED") == "1"
    and (here.parent / "launch.py").is_file()
)


def check_updates(manual=False):
    if updates_enabled and (
        manual
        or not studio.state["busy"]
        and not (batch.worker and batch.worker.is_alive())
    ):
        threading.Thread(target=updater.check, args=(manual,), daemon=True).start()


profile = QWebEngineProfile.defaultProfile()
if smoke:
    import tempfile, projects

    smoke_dir = tempfile.TemporaryDirectory()
    projects.root = Path(smoke_dir.name)
    import hardware

    hardware.root = projects.root / "performance"
    import postcheck

    postcheck.dbfile = projects.root / "smoke.sqlite"
    observed = set()
    original_action = studio.action

    def observe(d):
        result = original_action(d)
        observed.add(d["action"])
        return result

    studio.action = observe

    def verify(ok):
        print("Studio endpoints:", sorted(observed), flush=True)
        app.exit(
            0
            if ok and {"state", "watchState", "learningDashboard"} <= observed and (not connected() or "options" in observed)
            else 1
        )


def connected():
    try:
        with socket.create_connection(("127.0.0.1", 8188), timeout=0.15):
            return True
    except OSError:
        return False


def save_file(item):
    name = Path(item.suggestedFileName()).name
    dest = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
    )
    path, _ = QFileDialog.getSaveFileName(
        app.activeWindow(), "Save Studio file", str(dest / name)
    )
    if not path:
        item.cancel()
        return
    item.setDownloadDirectory(str(Path(path).parent))
    item.setDownloadFileName(Path(path).name)
    downloads.add(item)

    def finish():
        if item.isFinished():
            downloads.discard(item)
            if item.state().name == "DownloadInterrupted":
                QMessageBox.warning(
                    app.activeWindow(), "Could not save", item.interruptReasonString()
                )

    item.isFinishedChanged.connect(finish)
    item.accept()


profile.downloadRequested.connect(save_file)


class Page(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        if not main:
            return False
        return (
            url.toString().split("#")[0] == base
            or url.toString() == "about:blank"
            or url.toString().startswith("blob:http://" + studio.host + "/")
        )

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            print("Interface error at line", line, flush=True)


class Window(QMainWindow):
    def __init__(self, section=""):
        super().__init__()
        windows.add(self)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Illustration Studio Dev")
        size = app.primaryScreen().availableGeometry()
        self.resize(
            min(1360, int(size.width() * 0.94)), min(940, int(size.height() * 0.9))
        )
        self.web = QWebEngineView(self)
        self.page = Page(profile, self.web)
        self.web.setPage(self.page)
        self.proof_active = False
        self.page.printRequested.connect(self.save_proof)
        self.page.pdfPrintingFinished.connect(self.proof_done)
        self.web.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.page.settings().setAttribute(
            QWebEngineSettings.WebAttribute.NavigateOnDropEnabled, False
        )
        self.page.newWindowRequested.connect(self.popup)
        self.setCentralWidget(self.web)
        menu = self.menuBar().addMenu("&File")
        for text, frag, keys in [
            ("New workspace", "", "Ctrl+N"),
            ("New tagger window", "#analyzer", "Ctrl+T"),
            ("New Manga window", "#manga", "Ctrl+M"),
        ]:
            a = menu.addAction(text)
            a.setShortcut(QKeySequence(keys))
            a.triggered.connect(lambda checked=False, f=frag: Window(f))
        self.flushing = False
        self.saved = False
        menu.addAction(
            "Projects…",
            lambda: self.page.runJavaScript(
                "document.getElementById('openLibrary').click()"
            ),
            QKeySequence("Ctrl+O"),
        )
        menu.addAction(
            "Save project",
            lambda: self.page.runJavaScript(
                "document.getElementById('quickSave').click()"
            ),
            QKeySequence("Ctrl+S"),
        )
        menu.addSeparator()
        self.transferring = False
        menu.addAction("Back up project…", lambda: self.transfer(False))
        menu.addAction("Restore backup…", lambda: self.transfer(True))
        menu.addAction("Install LoRA…", self.install_lora)
        # Keep desktop file operations behind a native file picker.
        menu.addSeparator()
        menu.addAction("Close window", self.close, QKeySequence("Ctrl+W"))
        view = self.menuBar().addMenu("&View")
        for name, key, step in [
            ("Zoom in", "Ctrl+=", 0.1),
            ("Zoom out", "Ctrl+-", -0.1),
            ("Actual size", "Ctrl+0", 0),
        ]:
            a = view.addAction(name)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(
                lambda checked=False, d=step: self.web.setZoomFactor(
                    min(2, max(0.5, self.web.zoomFactor() + d)) if d else 1
                )
            )
        view.addAction("Toggle full screen", self.full, QKeySequence("F11"))
        tabs = self.menuBar().addMenu("&Tabs")
        for i, label in enumerate(("Generate", "References", "Tagger", "Learning", "LoRA", "Manga", "Review"), 1):
            action = tabs.addAction(label)
            action.setShortcut(QKeySequence(f"Ctrl+{i}"))
            action.triggered.connect(
                lambda checked=False, tab=label.lower(): self.page.runJavaScript(
                    f"switchWorkspace('{tab}', {{focus:true}})"
                )
            )
        tabs.addSeparator()
        for label, key, delta in [
            ("Next tab", "Ctrl+Tab", 1),
            ("Previous tab", "Ctrl+Shift+Tab", -1),
        ]:
            action = tabs.addAction(label)
            action.setShortcut(QKeySequence(key))
            action.triggered.connect(
                lambda checked=False, step=delta: self.page.runJavaScript(f"stepWorkspace({step})")
            )
        if updates_enabled:
            menu = self.menuBar().addMenu("&Updates")
            status = menu.addAction(updater.status)
            status.setEnabled(False)
            menu.addAction("Check development now", lambda: check_updates(True))
            auto = menu.addAction("Automatically update on restart")
            auto.setCheckable(True)
            restore = menu.addAction(
                "Use previous build on next launch and pause updates"
            )

            def sync():
                cfg = updater.config(here.parent)
                status.setText(updater.status)
                auto.setChecked(cfg.get("enabled", True))
                auto.setEnabled(not updater.busy)
                restore.setEnabled(bool(cfg.get("previous")) and not updater.busy)

            def toggle(enabled, rollback=False):
                if updater.change(enabled, rollback):
                    updater.status = (
                        "Previous build selected. Reopen Dev."
                        if rollback
                        else (
                            "Automatic updates on"
                            if enabled
                            else "Automatic updates paused"
                        )
                    )
                    if enabled:
                        check_updates()
                sync()

            auto.triggered.connect(toggle)
            restore.triggered.connect(lambda: toggle(False, True))
            menu.aboutToShow.connect(sync)
            timer = QTimer(self)
            timer.timeout.connect(sync)
            timer.start(2000)
            sync()
        self.statusBar().showMessage("Opening local workspace…")
        self.page.loadFinished.connect(self.loaded)
        self.web.load(QUrl(base + section))
        if not smoke:
            self.show()

    def transfer(self, restore):
        import projects
        if self.transferring:
            return
        if restore:
            path, _ = QFileDialog.getOpenFileName(self,"Restore as a new project","","Studio backup (*.studio-backup.zip *.zip)")
        else:
            path, _ = QFileDialog.getSaveFileName(self,"Save private project backup","Project.studio-backup.zip","Studio backup (*.zip)")
        if not path:
            return
        if not restore and Path(path).exists():
            QMessageBox.warning(self,"Choose a new name","Existing backups are preserved. Choose an unused filename.")
            return
        self.transferring = True
        self.statusBar().showMessage("Restoring a copy…" if restore else "Saving private backup…")
        result = []
        def finish():
            if not result:
                QTimer.singleShot(200,finish)
                return
            self.transferring=False
            ok, value=result[0]
            self.statusBar().showMessage("Transfer complete" if ok else "Transfer failed")
            if not ok:
                QMessageBox.warning(self,"Workspace transfer failed",value)
            elif restore:
                Window(f"#workspace-{value[0]}-{value[1]}")
            else:
                QMessageBox.information(self,"Backup saved","Keep this file private. It includes images, prompts and retained history.")
        def work(pid):
            try:
                value=projects.restore(path) if restore else projects.backup(pid,path)
                result.append((True,value))
            except Exception as exc:
                result.append((False,str(exc)))
        def wait_for_save(value):
            if not value:
                if time.monotonic()-start>120:
                    result.append((False,"Save timed out. Check project status."))
                else:
                    QTimer.singleShot(150,lambda:self.page.runJavaScript("window.backupStatus",wait_for_save))
            elif value.startswith("!"):
                result.append((False,value[1:]))
            else:
                threading.Thread(target=work,args=(value,),daemon=True).start()
        start=time.monotonic()
        if restore:
            threading.Thread(target=work,args=(None,),daemon=True).start()
        else:
            self.page.runJavaScript("""window.backupStatus='';
                saveArtistOwner().then(id=>window.backupStatus=id).catch(e=>window.backupStatus='!'+e.message);void 0""")
            wait_for_save(None)
        finish()

    def install_lora(self):
        import json, shutil
        selected, _ = QFileDialog.getOpenFileName(self, "Choose a trusted LoRA", "", "LoRA (*.safetensors)")
        if not selected:
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose the ComfyUI folder containing models")
        if not folder:
            return
        source = Path(selected)
        dest = Path(folder) / "models" / "loras" / source.name
        try:
            if not dest.parent.is_dir() or source.suffix.lower() != ".safetensors":
                raise ValueError("Check the ComfyUI folder and LoRA filename.")
            with source.open("rb") as reader:
                size = int.from_bytes(reader.read(8), "little")
                if not 1 <= size <= 16*1024*1024 or size+8 >= source.stat().st_size:
                    raise ValueError("Unexpected safetensors header.")
                header = json.loads(reader.read(size))
                if not isinstance(header,dict) or not any("lora" in k.lower() for k in header):
                    raise ValueError("Could not identify LoRA tensors.")
                reader.seek(0)
                with dest.open("xb") as writer:
                    try:
                        shutil.copyfileobj(reader, writer)
                        writer.flush()
                    except OSError:
                        writer.close()
                        dest.unlink(missing_ok=True)
                        raise
            self.page.runJavaScript("document.getElementById('refresh').click()")
            QMessageBox.information(self, "LoRA installed", f"Copied to {dest}. Choose a mixer slot in LoRA.")
        except FileExistsError:
            QMessageBox.warning(self, "File already exists", "Choose a distinct filename. Existing weights are unchanged.")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Could not install LoRA", str(exc))

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def popup(self, request):
        if request.requestedUrl().toString().split("#")[0] == base:
            Window("#" + request.requestedUrl().fragment())

    def save_proof(self):
        if self.proof_active:
            return
        self.proof_active = True
        path, _ = QFileDialog.getSaveFileName(
            self, "Save chapter proof", "chapter-proof.pdf", "PDF (*.pdf)"
        )
        if path:
            self.page.printToPdf(path)
        else:
            self.proof_done("", False)

    def proof_done(self, path, ok):
        self.proof_active = False
        self.page.runJavaScript("window.proofFinished?.()")
        if path and not ok:
            QMessageBox.warning(
                self, "PDF export failed", "Check the destination and free space."
            )

    def loaded(self, ok):
        if ok:
            self.page.runJavaScript(
                "window.desktopProof=true;document.getElementById('mgPrint').textContent='Save proof PDF'"
            )
        self.statusBar().showMessage(
            "Studio ready   •   Ctrl+1–7 switch tabs   •   Ctrl+Tab next tab   •   Ctrl+N new workspace"
            if ok
            else "Studio could not load"
        )
        if smoke:
            print("Desktop loaded:", ok, "ComfyUI:", connected(), flush=True)
            self.page.runJavaScript("document.querySelector('[data-jump=learningPanel]').click()")
            QTimer.singleShot(3500, lambda: verify(ok))

    def closeEvent(self, event):
        if smoke:
            return
        if self.transferring or self.proof_active or downloads or studio.state["busy"]:
            QMessageBox.information(
                self,
                "Studio is working",
                "Wait for active saves and renders to finish before closing.",
            )
            event.ignore()
            return
        if self.saved:
            windows.discard(self)
            event.accept()
            return
        event.ignore()
        if self.flushing:
            return
        self.flushing = True
        self.web.setEnabled(False)
        self.statusBar().showMessage("Saving project before closing…")
        self.page.runJavaScript(
            "window.closeResult=''; if(window.finishProject){window.finishProject()}else{window.closeResult='Project service unavailable.'}"
        )
        self.flush_start = time.monotonic()
        self.check_save()

    def check_save(self):
        self.page.runJavaScript("window.closeResult", self.after_save)

    def after_save(self, result):
        if not result and time.monotonic() - self.flush_start < 120:
            QTimer.singleShot(150, self.check_save)
            return
        self.flushing = False
        self.web.setEnabled(True)
        if result != "ok":
            self.statusBar().showMessage("Check the project save status.")
            self.page.runJavaScript("if(window.finishProject)closingProject=false")
            answer = QMessageBox.warning(
                self,
                "Project could not be saved",
                (result or "Save timed out.")
                + "\nReturn to Studio to retry, or discard unsaved edits?",
                QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Discard,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        self.saved = True
        self.close()


if (
    not smoke
    and not connected()
    and sys.platform.startswith("linux")
    and "--local-cpu" in sys.argv
):
    starter = Path.home() / "AI/ComfyUI-CPU/start.sh"
    if starter.is_file() and os.access(starter, os.X_OK):
        result = subprocess.run(
            [
                "systemd-run",
                "--user",
                "--unit=illustration-comfy-cpu",
                "--collect",
                str(starter),
            ],
            capture_output=True,
        )
        if result.returncode == 0:
            from PySide6.QtWidgets import QProgressDialog

            waiting = QProgressDialog(
                "Starting the local ComfyUI engine…", "Open Studio now", 0, 0
            )
            waiting.setWindowTitle("Illustration Studio Dev")
            waiting.show()
            for _ in range(100):
                app.processEvents()
                if connected() or waiting.wasCanceled():
                    break
                time.sleep(0.15)
            waiting.close()
watch_stop = threading.Event()
if not smoke:
    import gallery_sources
    threading.Thread(target=gallery_sources.watch_loop,args=(studio,watch_stop),daemon=True).start()
window = Window("#artists" if "--artists" in sys.argv else "#matches" if "--matches" in sys.argv else "#watch" if "--watch" in sys.argv else "#batch" if "--batch" in sys.argv else "")
if updates_enabled:
    QTimer.singleShot(4000, check_updates)
    update_timer = QTimer()
    update_timer.timeout.connect(check_updates)
    update_timer.start(21600000)
if smoke:
    QTimer.singleShot(20000, lambda: app.exit(2))
code = app.exec()
watch_stop.set()
batch.stop.set()
server.shutdown()
server.server_close()
if smoke:
    smoke_dir.cleanup()
if "tagger" in sys.modules:
    sys.modules["tagger"].release()
sys.exit(code)
