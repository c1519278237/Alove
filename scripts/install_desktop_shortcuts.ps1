$ErrorActionPreference = 'Stop'
$guiyinRoot = Split-Path -Parent $PSScriptRoot
$guiyinDesktop = [Environment]::GetFolderPath('Desktop')
$guiyinShell = New-Object -ComObject WScript.Shell
foreach ($guiyinEntry in @(@{ Name='归音桌面版'; Args='' }, @{ Name='归音网页版'; Args=' --web' })) {
    $guiyinPath = Join-Path $guiyinDesktop ($guiyinEntry.Name + '.lnk')
    if (Test-Path -LiteralPath $guiyinPath) {
        $guiyinExisting = $guiyinShell.CreateShortcut($guiyinPath)
        if ($guiyinExisting.Arguments -notlike '*launch_desktop.pyw*') {
            $guiyinPath = Join-Path $guiyinDesktop ($guiyinEntry.Name + '-新版.lnk')
        }
    }
    $guiyinShortcut = $guiyinShell.CreateShortcut($guiyinPath)
    $guiyinShortcut.TargetPath = Join-Path $guiyinRoot '.venv\Scripts\pythonw.exe'
    $guiyinShortcut.Arguments = '"' + (Join-Path $guiyinRoot 'scripts\launch_desktop.pyw') + '"' + $guiyinEntry.Args
    $guiyinShortcut.WorkingDirectory = $guiyinRoot
    $guiyinIcon = Join-Path $guiyinRoot 'apps\portal\assets\guiyin.ico'
    if (Test-Path -LiteralPath $guiyinIcon) { $guiyinShortcut.IconLocation = $guiyinIcon }
    $guiyinShortcut.Description = '归音家庭关怀应用，点击自动启动，资料持久化保存'
    $guiyinShortcut.Save()
    Write-Output $guiyinPath
}
