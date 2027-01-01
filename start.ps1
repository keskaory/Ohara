$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:Path = "$PSScriptRoot\.venv\Scripts;$env:Path"
& .\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE) { throw 'Database migration failed' }
& .\frontend\node_modules\.bin\concurrently.cmd --kill-others --names api,web 'python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000' 'npm.cmd --prefix frontend run dev'
exit $LASTEXITCODE
