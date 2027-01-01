$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m venv .venv
if ($LASTEXITCODE) { throw 'Could not create the Python environment' }
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if ($LASTEXITCODE) { throw 'Python dependencies failed to install' }
npm.cmd ci --prefix frontend
if ($LASTEXITCODE) { throw 'Frontend dependencies failed to install' }
