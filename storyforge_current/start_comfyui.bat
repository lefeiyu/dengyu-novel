@echo off
title ComfyUI - 本地图片引擎
set ROOT=D:\AI\ComfyUI_windows_portable
if not exist "%ROOT%\run_nvidia_gpu.bat" (
  echo [错误] 找不到 ComfyUI: %ROOT%
  echo 请确认便携版解压在该路径, 或修改本脚本里的 ROOT 变量.
  pause
  exit /b 1
)
netstat -ano | findstr ":8188" | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo [提示] 8188 端口已在监听, ComfyUI 应该已经启动了.
  echo        直接浏览器访问 http://127.0.0.1:8188
  echo.
  pause
  exit /b 0
)
echo 正在启动 ComfyUI ... 窗口不要关闭
echo 出现 To see the GUI go to: http://127.0.0.1:8188 即成功
echo.
cd /d "%ROOT%"
call run_nvidia_gpu.bat
pause
