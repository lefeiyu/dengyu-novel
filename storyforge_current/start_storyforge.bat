@echo off
title StoryForge v12.2 - 后端服务
cd /d "%~dp0"
echo ============================================
echo   StoryForge v12.2  启动后端
echo ============================================
echo.
echo 提示: 图片生成需要 ComfyUI 同时在运行
echo       请先双击 start_comfyui.bat
echo.
netstat -ano | findstr ":8000" | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo [提示] 8000 端口已经在监听, StoryForge 可能已经启动过了.
  echo        直接浏览器打开 http://127.0.0.1:8000 即可.
  echo.
  pause
  exit /b 0
)
echo 正在启动, 出现 Uvicorn running on http://127.0.0.1:8000 即成功...
echo.
"C:\ProgramData\miniconda3\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
echo.
echo 服务已退出.
pause
