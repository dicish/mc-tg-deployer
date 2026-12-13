<#
.SYNOPSIS
    Forwards Minecraft TCP port (25565) from a Windows PC running Radmin VPN
    to the Linux laptop hosting the Minecraft server in the local LAN.

.DESCRIPTION
    Radmin VPN does not have a native Linux client. If your friends use Radmin VPN,
    run this script as Administrator on your Windows PC (which has Radmin VPN installed).
    Friends connect to your Windows PC's Radmin IP (26.x.x.x:25565), and traffic is
    forwarded to your Linux laptop.

.EXAMPLE
    .\windows-bridge.ps1 -Action enable -LaptopIp 192.168.68.68 -Port 25565
    .\windows-bridge.ps1 -Action status
    .\windows-bridge.ps1 -Action disable -Port 25565
#>

param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("enable", "disable", "status")]
    [string]$Action,

    [string]$LaptopIp = "192.168.68.68",
    [int]$Port = 25565
)

$RuleName = "Minecraft Radmin Bridge TCP $Port"

switch ($Action) {
    "enable" {
        Write-Host "Enabling portproxy 0.0.0.0:$Port -> ${LaptopIp}:$Port ..." -ForegroundColor Cyan
        netsh interface portproxy delete v4tov4 listenport=$Port listenaddress=0.0.0.0 2>$null | Out-Null
        netsh interface portproxy add v4tov4 listenport=$Port listenaddress=0.0.0.0 connectport=$Port connectaddress=$LaptopIp

        if (-not (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null
        }
        Write-Host "Done! Friends can connect via your Radmin VPN IP on port $Port." -ForegroundColor Green
        netsh interface portproxy show v4tov4
    }
    "disable" {
        Write-Host "Removing portproxy on port $Port ..." -ForegroundColor Yellow
        netsh interface portproxy delete v4tov4 listenport=$Port listenaddress=0.0.0.0
        Remove-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
        Write-Host "Removed." -ForegroundColor Green
    }
    "status" {
        netsh interface portproxy show v4tov4
    }
}
