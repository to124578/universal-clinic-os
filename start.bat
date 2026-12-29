@echo off
rem Universal Clinic OS - one-step start for Windows. Double-click this file.
cd /d "%~dp0"
where docker >nul 2>nul || (echo Docker is not installed. Install "Docker Desktop" from https://www.docker.com/products/docker-desktop , open it once, then double-click start.bat again. & pause & exit /b 1)
docker info >nul 2>nul || (echo Docker is not running. Open Docker Desktop, wait until it says running, then double-click start.bat again. & pause & exit /b 1)
if not exist .env (
  echo First run: creating your private settings with random secrets...
  powershell -NoProfile -Command "function r($n){-join((48..57+65..90+97..122)|Get-Random -Count $n|%%{[char]$_})}; $s='WEB_URL=http://localhost:3000','API_URL=http://localhost:8000',('DB_ADMIN_PASSWORD='+(r 32)),('APP_DB_PASSWORD='+(r 32)),('JWT_SECRET='+(r 48)),('WEBHOOK_SECRET='+(r 48)),('CRON_SECRET='+(r 48)),'GATEWAY_MODE=test','TRUST_PROXY=0','SEED_DEMO=1','ALLOW_DEMO_SEED=1','ALLOW_TEST_GATEWAY=1'; [IO.File]::WriteAllLines('.env',$s)"
)
echo Building and starting (first time takes 3-6 minutes)...
docker compose up --build -d || (echo Something went wrong. Run: docker compose logs & pause & exit /b 1)
echo Waiting for the app...
powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8000/api/health|Out-Null;exit 0}catch{Start-Sleep 3}};exit 1" || (echo Not ready. Run: docker compose logs api & pause & exit /b 1)
echo.
echo READY!  Opening http://localhost:3000
echo Demo password for every demo account: demo-pass-123
echo   Reception: desk@sunrise.dev   Doctor: doctor@sunrise.dev   Owner: owner@sunrise.dev
echo   Patient: patient@demo.dev     Reviewer: reviewer@demo.dev
start http://localhost:3000
pause
