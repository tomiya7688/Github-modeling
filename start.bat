@echo off
rem Start the dress-up app. Usage: start.bat [model.blend]
rem Set BLENDER to your blender.exe if it is installed somewhere else.
setlocal
if "%BLENDER%"=="" set "BLENDER=C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
if not exist "%BLENDER%" (
  echo Blender not found: "%BLENDER%"
  pause
  exit /b 1
)
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=%~dp0models\base_v2.blend"
"%BLENDER%" "%MODEL%" --python "%~dp0kit\start.py"
