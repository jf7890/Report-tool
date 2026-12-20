$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python run.py --host 0.0.0.0 --port 3636
