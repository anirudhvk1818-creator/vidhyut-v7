@echo off
REM Double-click to build VIDHYUT  ->  dist\VIDHYUT\VIDHYUT.exe   (folder build = opens FAST, no unpacking each start)
REM To share with a friend: zip the whole dist\VIDHYUT folder (not only the .exe).
python -m venv venv
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pyinstaller --noconfirm --clean --onedir --windowed --name VIDHYUT ^
  --add-data "assets;assets" ^
  --collect-all playwright ^
  --collect-data googleapiclient ^
  --collect-submodules googleapiclient ^
  --collect-all google.genai ^
  --collect-all edge_tts ^
  --collect-all yt_dlp ^
  --collect-all imageio_ffmpeg ^
  --collect-data tzdata ^
  --collect-all reportlab ^
  --collect-all docx ^
  --collect-all openpyxl ^
  --collect-all pptx ^
  --collect-all pycaw ^
  --collect-all comtypes ^
  --hidden-import send2trash ^
  --hidden-import services.tasks_service ^
  --hidden-import ui.image_studio ^
  --hidden-import msal ^
  --hidden-import psutil ^
  --hidden-import cryptography.fernet ^
  --hidden-import PyQt6.QtMultimedia ^
  --hidden-import keyring.backends.Windows ^
  main.py
echo.
echo Done! Run: %CD%\dist\VIDHYUT\VIDHYUT.exe
echo If it does not open, run build_exe_debug.bat and read the error in the black window,
echo or open %%APPDATA%%\VIDHYUT\vidhyut.log
pause
