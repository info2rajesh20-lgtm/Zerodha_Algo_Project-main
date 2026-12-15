<#
.SYNOPSIS
    Starts the Zerodha Trading Dashboard + Cloudflare tunnel.
    Written to logs\ directory.
    Run once; watchdog loop keeps both services alive.
#>

$ProjectDir = "D:\Project\Zerodha_Algo_Project"
$Python     = "$ProjectDir\.venv\Scripts\python.exe"
$Cloudflared= "$ProjectDir\cloudflared.exe"
$LogDir     = "$ProjectDir\logs"

Set-Location $ProjectDir
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force $LogDir | Out-Null }

function Is-PortOpen {
    param([int]$Port)
    try {
        $tcp = [System.Net.Sockets.TcpClient]::new("127.0.0.1", $Port)
        $tcp.Close()
        return $true
    } catch { return $false }
}

function Start-FlaskServer {
    $proc = Get-Process cloudflared -ErrorAction SilentlyContinue  # just a check
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Refreshing NSE stock list..."
    & $Python fetch_nse_stocks.py 2>&1 | Out-Null
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Starting Flask server..."
    $p = Start-Process -FilePath $Python `
        -ArgumentList "wsgi.py" `
        -WorkingDirectory $ProjectDir `
        -RedirectStandardOutput "$LogDir\server_out.log" `
        -RedirectStandardError  "$LogDir\server_err.log" `
        -NoNewWindow -PassThru
    return $p
}

function Start-Tunnel {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Starting Cloudflare tunnel..."
    $p = Start-Process -FilePath $Cloudflared `
        -ArgumentList "tunnel --url http://127.0.0.1:5000" `
        -WorkingDirectory $ProjectDir `
        -RedirectStandardOutput "$LogDir\tunnel_out.log" `
        -RedirectStandardError  "$LogDir\tunnel_err.log" `
        -NoNewWindow -PassThru
    return $p
}

function Get-TunnelUrl {
    $lines = Get-Content "$LogDir\tunnel_err.log" -ErrorAction SilentlyContinue
    $match = $lines | Select-String "https://.*\.trycloudflare\.com" | Select-Object -Last 1
    if ($match) { return ($match -replace '.*\|\s*(https://\S+)\s*\|.*', '$1').Trim() }
    return $null
}

# Kill any stale processes
Get-Process python     -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep 2

$flaskProc  = Start-FlaskServer

# Wait for Flask to be ready (up to 30 s)
$waited = 0
while (-not (Is-PortOpen 5000) -and $waited -lt 30) {
    Start-Sleep 1; $waited++
}

if (Is-PortOpen 5000) {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Flask is UP on port 5000"
    $tunnelProc = Start-Tunnel
} else {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] ERROR: Flask did not start in time. Check logs\server_err.log"
    exit 1
}

# Print URL after tunnel stabilises
Start-Sleep 10
$url = Get-TunnelUrl
if ($url) {
    Write-Host ""
    Write-Host "  ======================================================"
    Write-Host "   Dashboard URL: $url"
    Write-Host "   Local URL    : http://127.0.0.1:5000"
    Write-Host "  ======================================================"
    Write-Host ""
    # Write URL to a file so other scripts/users can read it
    $url | Set-Content "$LogDir\current_url.txt"
} else {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Tunnel URL not yet available - check logs\tunnel_err.log"
}

# ── Watchdog loop ──────────────────────────────────────────────────
Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Watchdog active. Press Ctrl+C to stop."
while ($true) {
    Start-Sleep 30

    # Check Flask
    if (-not (Is-PortOpen 5000) -or $flaskProc.HasExited) {
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Flask crashed - restarting..."
        $flaskProc = Start-FlaskServer
        $waited = 0
        while (-not (Is-PortOpen 5000) -and $waited -lt 30) { Start-Sleep 1; $waited++ }
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Flask restarted."
    }

    # Check Tunnel
    if ($tunnelProc.HasExited) {
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Tunnel exited - restarting..."
        $tunnelProc = Start-Tunnel
        Start-Sleep 12
        $url = Get-TunnelUrl
        if ($url) {
            Write-Host "  New URL: $url"
            $url | Set-Content "$LogDir\current_url.txt"
        }
    }
}

