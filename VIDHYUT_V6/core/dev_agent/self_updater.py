"""Conservative Windows self-update handoff for Vidhyut.

The running executable is never overwritten in-process. A tested onedir build is
staged beside the install directory; a small CMD helper waits for Vidhyut to exit,
swaps folders, starts the new build and restores the previous folder if startup
fails quickly. No download, elevation, security-policy bypass or forced process kill.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from core import config
from core.dev_agent import runner, scanner


def _clean_env():
    import re
    return {k: v for k, v in os.environ.items()
            if not re.search(r'(KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)', k, re.I)}


def status(source_root: Path | None = None) -> str:
    frozen = bool(getattr(sys, 'frozen', False))
    install = Path(sys.executable).resolve().parent if frozen else None
    root = Path(source_root).resolve() if source_root else None
    lines = [f'Platform: {sys.platform}', f'Running as packaged EXE: {frozen}']
    if install:
        lines.append(f'Install folder: {install}')
        lines.append(f'VIDHYUT.exe present: {(install / "VIDHYUT.exe").is_file()}')
    if root:
        lines.append(f'Source workspace: {root}')
        lines.append(f'main.py present: {(root / "main.py").is_file()}')
        lines.append(f'assets folder present: {(root / "assets").is_dir()}')
    lines.append('Self-update is available only on Windows from a complete source workspace.')
    lines.append('The update helper waits for you to close Vidhyut; it never force-kills the app.')
    return '\n'.join(lines)


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _write_handoff(helper: Path, pid: int, install: Path, stage: Path, backup: Path) -> None:
    # Keep all paths on one volume so folder renames are atomic.
    exe_name = 'VIDHYUT.exe'
    lines = [
        '@echo off', 'setlocal',
        f'set "APP_PID={int(pid)}"',
        f'set "INSTALL={install}"',
        f'set "STAGE={stage}"',
        f'set "BACKUP={backup}"',
        ':wait_for_app',
        'tasklist /FI "PID eq %APP_PID%" 2>NUL | find "%APP_PID%" >NUL',
        'if not errorlevel 1 (timeout /t 2 /nobreak >NUL & goto wait_for_app)',
        'if exist "%BACKUP%" (echo Backup already exists; aborting. & exit /b 2)',
        'move "%INSTALL%" "%BACKUP%" >NUL',
        'if errorlevel 1 (echo Could not back up install folder. & exit /b 3)',
        'move "%STAGE%" "%INSTALL%" >NUL',
        'if errorlevel 1 goto rollback',
        f'powershell.exe -NoProfile -Command "$p=Start-Process -FilePath (%s) -PassThru; Start-Sleep -Seconds 90; if($p.HasExited){{exit 1}}else{{exit 0}}"' % _ps_quote(str(install / exe_name)),
        'if not errorlevel 1 (echo Update started successfully. Previous version kept at "%BACKUP%". & exit /b 0)',
        ':rollback',
        'if exist "%INSTALL%" rmdir /s /q "%INSTALL%"',
        'if exist "%BACKUP%" move "%BACKUP%" "%INSTALL%" >NUL',
        f'if exist "%INSTALL%\\{exe_name}" start "" "%INSTALL%\\{exe_name}"',
        'echo Update failed. Previous version restored.',
        'exit /b 4',
    ]
    helper.write_text('\r\n'.join(lines) + '\r\n', encoding='utf-8')


def build_and_schedule(source_root: Path, approver) -> str:
    """Build tested Vidhyut on Windows and schedule a user-close-triggered swap."""
    if os.name != 'nt':
        return 'Self-update build/swap can only run on Windows. Source checks can still run on this system.'
    root = Path(source_root).expanduser().resolve()
    if not (root / 'main.py').is_file() or not (root / 'requirements.txt').is_file():
        return 'Choose the complete Vidhyut source folder as Dev Agent workspace (it must contain main.py and requirements.txt).'
    if not (root / 'assets').is_dir():
        return 'Vidhyut assets folder is missing; refusing to build an incomplete update.'
    if not getattr(sys, 'frozen', False):
        return 'This handoff is for updating an installed Vidhyut EXE. Run it from the installed EXE.'
    install = Path(sys.executable).resolve().parent
    current_exe = install / 'VIDHYUT.exe'
    marker = install / 'VIDHYUT_INSTALL_ROOT.txt'
    if install.name.casefold() != 'vidhyut' or not current_exe.is_file():
        return 'For safety, self-update only supports the dedicated onedir install folder named Vidhyut containing Vidhyut.exe.'
    if not marker.is_file() or marker.read_text(encoding='utf-8', errors='ignore').strip() != 'VIDHYUT_INSTALL_ROOT_V1':
        return 'Install marker is missing. Start this V6 onedir build once from its dedicated Vidhyut folder; then self-update can verify the install location.'
    try:
        if not os.access(install.parent, os.W_OK):
            return 'Install folder parent is not writable. Install Vidhyut in a user-writable folder; no admin elevation is attempted.'
    except OSError as exc:
        return f'Cannot verify install-folder permissions: {exc}'

    report = scanner.scan_project(root)
    if report.errors:
        return 'Self-update blocked: source scan found errors. Fix them first.\n' + report.text(30)
    tests = runner.run(root)
    if tests.status != 'pass':
        return 'Self-update blocked: automated tests must PASS first.\n' + tests.text()
    pyinstaller = shutil.which('pyinstaller')
    if not pyinstaller:
        return 'PyInstaller is not installed in the current Vidhyut environment. Install project requirements and PyInstaller, then retry.'
    if not approver('VIDHYUT: build and stage self-update',
                    {'Source': str(root), 'Installed app': str(current_exe), 'Tests': tests.status.upper()},
                    'Builds a new onedir EXE from this source. It does not replace the running app now. A helper waits until you close Vidhyut, backs up the old folder, swaps the build, restarts, and restores the backup if startup fails within 90 seconds.'):
        return 'USER DENIED self-update.'

    dist = root / 'dist'
    work = root / 'build'
    spec = root
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed',
           '--name', 'VIDHYUT', '--distpath', str(dist), '--workpath', str(work), '--specpath', str(spec),
           '--add-data', f'{root / "assets"};assets', '--collect-all', 'playwright',
           '--collect-data', 'googleapiclient', '--collect-submodules', 'googleapiclient',
           '--collect-all', 'google.genai', '--collect-all', 'edge_tts', '--collect-all', 'yt_dlp',
           '--collect-all', 'imageio_ffmpeg', '--collect-data', 'tzdata', '--collect-all', 'reportlab',
           '--collect-all', 'docx', '--collect-all', 'openpyxl', '--collect-all', 'pptx',
           '--collect-all', 'pycaw', '--collect-all', 'comtypes', '--hidden-import', 'send2trash',
           '--hidden-import', 'services.tasks_service', '--hidden-import', 'ui.image_studio',
           '--hidden-import', 'msal', '--hidden-import', 'psutil', '--hidden-import', 'cryptography.fernet',
           '--hidden-import', 'PyQt6.QtMultimedia', '--hidden-import', 'keyring.backends.Windows', 'main.py']
    try:
        proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=900,
                              shell=False, env=_clean_env(),
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        return 'Self-update build timed out after 15 minutes. Existing installed Vidhyut is unchanged.'
    except Exception as exc:
        return f'Self-update build could not start: {exc}. Existing installed Vidhyut is unchanged.'
    candidate = dist / 'VIDHYUT' / 'VIDHYUT.exe'
    if proc.returncode or not candidate.is_file():
        return 'Self-update build FAILED. Existing installed Vidhyut is unchanged.\n' + (proc.stdout + '\n' + proc.stderr)[-4000:]

    stamp = time.strftime('%Y%m%d_%H%M%S')
    stage = None
    try:
        stage = Path(tempfile.mkdtemp(prefix=f'.VIDHYUT_stage_{stamp}_', dir=str(install.parent)))
        shutil.rmtree(stage)
        shutil.copytree(candidate.parent, stage)
        if not (stage / 'VIDHYUT.exe').is_file():
            raise RuntimeError('Staged executable verification failed.')
        backup = install.with_name(install.name + f'.backup_{stamp}')
        helper = install.parent / f'VIDHYUT_update_{stamp}.cmd'
        _write_handoff(helper, os.getpid(), install, stage, backup)
        subprocess.Popen(['cmd.exe', '/c', 'start', '', str(helper)], cwd=str(install.parent),
                         close_fds=True, creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
    except Exception as exc:
        if stage and stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        return f'Build succeeded but update handoff could not be scheduled: {exc}. Current Vidhyut remains unchanged.'
    return (f'UPDATE STAGED: {candidate}\nA helper is waiting. Save your work and close Vidhyut normally. '
            f'It will back up the old install, replace it, restart the new version, and roll back if startup exits within 90 seconds. '
            f'Backup will be: {backup}')
