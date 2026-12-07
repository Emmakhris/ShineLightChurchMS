# Daily birthday and roster SMS on Windows. Task Scheduler runs this every morning.
Set-Location $PSScriptRoot\..\..
.\.venv\Scripts\python.exe manage.py run_daily_jobs
