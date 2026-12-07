param(
    [ValidateSet('Auto','Portable','Docker','Existing')][string]$Backend = 'Auto',
    [int]$Port = 3307,
    [string]$ServerHost = '127.0.0.1',
    [string]$AdminUser = 'root'
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Python 3.10+ is required. Install Python with python.org, then rerun this script.'
}
python -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if ($LASTEXITCODE -ne 0) { throw 'Python version check failed.' }
if (-not (Test-Path '.vendor/pymysql') -or -not (Test-Path '.vendor/sqlglot')) {
    python -m pip install --target .vendor -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
if (Test-Path '.state/connection.json') {
    $connection = Get-Content '.state/connection.json' -Raw | ConvertFrom-Json
    if ($connection.ready) { python practice.py start }
    else { python practice.py setup }
    if ($LASTEXITCODE -ne 0) { throw 'Database start or setup failed. See README recovery instructions.' }
    exit 0
}
if ($Backend -eq 'Auto') {
    $dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
    if ($dockerCommand) {
        docker info *> $null
        if ($LASTEXITCODE -eq 0) { $Backend = 'Docker' }
        else { throw 'Docker is installed but not running. Start Docker Desktop or explicitly use -Backend Portable.' }
    } else {
        # Prefer an existing MySQL service if its standard port is listening.
        $client = New-Object System.Net.Sockets.TcpClient
        try { $client.Connect('127.0.0.1',3306); $existingServer = $true } catch { $existingServer = $false }
        finally { $client.Dispose() }
        if ($existingServer) {
            Write-Host 'A server is listening on port 3306. Reusing it with MYSQL_ADMIN_PASSWORD (empty by default).'
            $Backend = 'Existing'; $Port = 3306
        } else { $Backend = 'Portable' }
    }
}
if ($Backend -eq 'Docker') {
    python practice.py setup --docker --port $Port
} elseif ($Backend -eq 'Existing') {
    python practice.py setup --existing --host $ServerHost --port $Port --user $AdminUser
} else {
    $mysqlBinary = Get-ChildItem '.runtime/mysql-8.0.*/bin/mysqld.exe' -ErrorAction SilentlyContinue
    $installedBinary = Get-Command mysqld -ErrorAction SilentlyContinue
    if (-not $mysqlBinary -and -not $installedBinary) {
        New-Item -ItemType Directory -Force '.runtime' | Out-Null
        $mysqlArchive = Join-Path $PSScriptRoot '.runtime/mysql.zip'
        if (-not (Test-Path -LiteralPath $mysqlArchive)) {
            Write-Host 'Downloading the official portable MySQL 8.0.46 archive (about 248 MB).'
            Invoke-WebRequest -Uri 'https://cdn.mysql.com/Downloads/MySQL-8.0/mysql-8.0.46-winx64.zip' -OutFile $mysqlArchive
        }
        python -c "import zipfile; zipfile.ZipFile('.runtime/mysql.zip').extractall('.runtime')"
        if ($LASTEXITCODE -ne 0) { throw 'MySQL archive extraction failed.' }
    }
    python practice.py setup --port $Port
}
if ($LASTEXITCODE -ne 0) { throw 'Database setup failed. Check .runtime/mysql-error.log and README.' }
Write-Host 'Ready. Run: python practice.py show 1'
