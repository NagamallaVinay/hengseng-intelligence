# Launch and supervise the local, read-only dashboard.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repository = $PSScriptRoot
$frontend = Join-Path $repository 'frontend'
$python = Join-Path $repository '.venv\Scripts\python.exe'
$backendPort = 8000
$frontendPort = 5173
$apiUrl = "http://127.0.0.1:$backendPort/api/health"
$dashboardUrl = "http://127.0.0.1:$frontendPort"
$backend = $null
$web = $null
$client = $null
$logDirectory = $null
$exitCode = 0

function Assert-PortAvailable([int]$Port) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    try {
        $listener.ExclusiveAddressUse = $true
        $listener.Start()
    } catch {
        throw "Cannot bind to 127.0.0.1:${Port}. Stop the server using that port from its own terminal, then rerun."
    } finally {
        $listener.Stop()
    }
}

function Start-LocalServer($Name, $Executable, $Arguments, $WorkingDirectory) {
    Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $WorkingDirectory `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDirectory "$Name.out.log") `
        -RedirectStandardError (Join-Path $logDirectory "$Name.err.log")
}

function Assert-Running($Process, [string]$Name) {
    if ($Process.HasExited) {
        throw "$Name exited with code $($Process.ExitCode). See $Name.err.log and $Name.out.log."
    }
}

function Wait-ForLocalServer($Process, [string]$Name, [string]$Url) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt 45) {
        Assert-Running $Process $Name
        $response = $null
        try {
            $response = $client.GetAsync($Url).GetAwaiter().GetResult()
            if ($response.IsSuccessStatusCode) {
                Assert-Running $Process $Name
                return
            }
        } catch [Net.Http.HttpRequestException], [Threading.Tasks.TaskCanceledException] {
            # The socket can refuse the connection while the process is still starting.
        } finally {
            if ($null -ne $response) { $response.Dispose() }
        }
        Start-Sleep -Milliseconds 300
    }
    throw "$Name did not become ready at $Url within 45 seconds."
}

function Stop-LocalServer($Process) {
    if ($null -ne $Process) {
        try {
            if (!$Process.HasExited) {
                # Use the PID of the process this script started, including only its children.
                Start-Process -FilePath "$env:SystemRoot\System32\taskkill.exe" `
                    -ArgumentList '/F', '/T', '/PID', $Process.Id -WindowStyle Hidden -Wait
                if (!$Process.WaitForExit(3000)) {
                    Write-Warning "Could not stop dashboard process $($Process.Id)."
                }
            }
        } finally {
            $Process.Dispose()
        }
    }
}

try {
    Assert-PortAvailable $backendPort
    Assert-PortAvailable $frontendPort

    if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'The Python virtual environment is missing. Follow the README installation steps.'
    }
    $node = Get-Command node.exe -CommandType Application -TotalCount 1 -ErrorAction SilentlyContinue
    $npm = Get-Command npm.cmd -CommandType Application -TotalCount 1 -ErrorAction SilentlyContinue
    if (!$node -or !$npm) {
        throw 'Node.js and npm are required. Install a supported Node.js version from the README.'
    }
    $nodeVersion = [version]((& $node.Source --version).TrimStart('v'))
    if (!(($nodeVersion.Major -eq 20 -and $nodeVersion.Minor -ge 19) -or $nodeVersion -ge [version]'22.12')) {
        throw "Node.js $nodeVersion is unsupported. Use Node.js 20.19+ on 20.x or 22.12 and newer."
    }
    Push-Location $frontend
    try {
        $npmStatus = & {
            $ErrorActionPreference = 'Continue'
            & $npm.Source ls --depth=0 --offline --no-audit --no-fund *> $null
            $LASTEXITCODE
        }
        if ($npmStatus -ne 0 -or !(Test-Path -LiteralPath 'node_modules/vite/bin/vite.js' -PathType Leaf)) {
            throw 'Installed frontend dependencies are missing or incompatible. Run npm ci in frontend as documented.'
        }
    } finally {
        Pop-Location
    }

    $logDirectory = Join-Path ([IO.Path]::GetTempPath()) ("hengseng-dashboard-" + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $logDirectory
    $dependencyCheck = Start-Process -FilePath $python -ArgumentList '-c', '"import backend.main, uvicorn"' `
        -WorkingDirectory $repository -WindowStyle Hidden -PassThru -Wait `
        -RedirectStandardOutput (Join-Path $logDirectory 'python-check.out.log') `
        -RedirectStandardError (Join-Path $logDirectory 'python-check.err.log')
    if ($dependencyCheck.ExitCode -ne 0) {
        throw 'Python could not import the backend. Check python-check.err.log and install the README requirements.'
    }

    Add-Type -AssemblyName System.Net.Http
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $client = [Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(2)

    Write-Host 'Starting the local API and dashboard...'
    $backend = Start-LocalServer 'backend' $python @('-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', $backendPort) $repository
    $web = Start-LocalServer 'frontend' $node.Source @('node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', $frontendPort, '--strictPort') $frontend
    Wait-ForLocalServer $backend 'backend' $apiUrl
    Wait-ForLocalServer $web 'frontend' $dashboardUrl
    Assert-Running $backend 'backend'

    Write-Host "Dashboard ready at $dashboardUrl"
    Write-Host "Server logs: $logDirectory"
    $stopFile = Join-Path $logDirectory 'stop'
    Write-Host 'Press Ctrl+C in this terminal to stop both servers.'
    Write-Host "For non-interactive shutdown, create this empty file: $stopFile"
    while (!(Test-Path -LiteralPath $stopFile -PathType Leaf)) {
        Assert-Running $backend 'backend'
        Assert-Running $web 'frontend'
        Start-Sleep -Milliseconds 300
    }
} catch {
    [Console]::Error.WriteLine("Dashboard startup/runtime error: $($_.Exception.Message)")
    if ($logDirectory) { [Console]::Error.WriteLine("Server logs: $logDirectory") }
    $exitCode = 1
} finally {
    try {
        Stop-LocalServer $web
    } finally {
        Stop-LocalServer $backend
        if ($null -ne $client) { $client.Dispose() }
    }
}

exit $exitCode
