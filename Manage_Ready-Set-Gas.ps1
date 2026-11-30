#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Executable')]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Install', 'Remove')]
    [string]$Action,

    [Parameter(ParameterSetName = 'Executable')]
    [string]$GameExe,

    [Parameter(ParameterSetName = 'Folder')]
    [string]$GameFolder
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$packageId = 'SetAName.ReadySetGas'

function Get-ByteHash([byte[]]$Bytes) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($Bytes)).Replace('-', '').ToLowerInvariant()
    }
    finally { $algorithm.Dispose() }
}

function Get-PathHash([string]$Path) {
    Assert-PlainPath $Path
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Assert-PlainPath([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Expected a regular file or folder, but found a link at $Path"
    }
}

function Select-GameExecutable {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    try {
        $picker.Title = 'Select game.exe in your Groundwork Simulator Steam folder'
        $picker.Filter = 'Groundwork Simulator (game.exe)|game.exe'
        if ($picker.ShowDialog() -eq 'OK') { return $picker.FileName }
    }
    finally { $picker.Dispose() }
}

function Assert-GameClosed([string]$Path) {
    foreach ($process in @(Get-Process -Name 'game' -ErrorAction SilentlyContinue)) {
        $running = $null
        try { $running = $process.Path } catch {}
        if ($running -and [string]::Equals($running, $Path, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Close Groundwork Simulator and run this command again.'
        }
    }
}

function Convert-Hex([string]$Hex) {
    if (($Hex.Length % 2) -ne 0 -or $Hex -notmatch '\A[0-9a-f]*\z') {
        throw 'The package contains invalid hexadecimal patch data.'
    }
    $bytes = New-Object byte[] ($Hex.Length / 2)
    for ($index = 0; $index -lt $bytes.Length; $index++) {
        $bytes[$index] = [Convert]::ToByte($Hex.Substring(2 * $index, 2), 16)
    }
    return ,$bytes
}

function Get-AssetBytes([object[]]$Assets) {
    $paths = @{}
    foreach ($asset in $Assets) {
        $name = [string]$asset.assetFile
        $path = [string]$asset.assetPath
        if ($name -cnotmatch '\A[A-Za-z0-9][A-Za-z0-9_.-]*\z' -or
            $path -cnotmatch '\A(?:models|ui)/(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)*[A-Za-z0-9][A-Za-z0-9_.-]*\z' -or
            $asset.assetSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or $paths.ContainsKey($path)) {
            throw 'The package contains an invalid or duplicate asset entry.'
        }
        $paths[$path] = $true
        $source = Join-Path $PSScriptRoot $name
        Assert-PlainPath $source
        $bytes = [IO.File]::ReadAllBytes($source)
        if ($bytes.Length -eq 0 -or (Get-ByteHash $bytes) -cne $asset.assetSha256) {
            throw "The bundled asset failed verification at $name"
        }
        [pscustomobject]@{ Bytes = $bytes }
    }
}

function Write-Payload([IO.Stream]$Target, [object]$Variant, [object[]]$Assets) {
    $tail = Convert-Hex $Variant.append
    $parts = @($Variant.modelParts | Sort-Object { [long]$_.offsetInPayload })
    if ($parts.Count -ne $Assets.Count) { throw 'The patch does not locate every asset.' }
    [long]$written = 0
    [int]$consumed = 0
    $indices = @{}
    foreach ($part in $parts) {
        [int]$index = $part.assetIndex
        [long]$offset = $part.offsetInPayload
        [long]$gap = $offset - $written
        if ($index -lt 0 -or $index -ge $Assets.Count -or $indices.ContainsKey($index) -or
            $gap -lt 0 -or $gap -gt $tail.Length - $consumed) {
            throw 'The package contains an invalid asset location.'
        }
        $indices[$index] = $true
        $model = $Assets[$index].Bytes
        $Target.Write($tail, $consumed, [int]$gap)
        $Target.Write($model, 0, $model.Length)
        $consumed += [int]$gap
        $written = $offset + $model.LongLength
    }
    $Target.Write($tail, $consumed, $tail.Length - $consumed)
}

function Write-PatchedExecutable([string]$From, [string]$To, [object]$Spec, [object]$Variant) {
    $assets = @(Get-AssetBytes @($Spec.assets))
    $original = [IO.File]::Open($From, 'Open', 'Read', 'Read')
    try {
        [long]$insert = $Variant.insertOffset
        if ($original.Length -ne [long]$Variant.inputSize -or $insert -lt 0 -or $insert -gt $original.Length) {
            throw 'The source executable or patch location does not match the package.'
        }
        $patched = [IO.File]::Open($To, 'CreateNew', 'ReadWrite', 'None')
        try {
            $buffer = New-Object byte[] 131072
            while ($original.Position -lt $insert) {
                $count = [int][Math]::Min([long]$buffer.Length, ($insert - $original.Position))
                $read = $original.Read($buffer, 0, $count)
                if ($read -eq 0) { throw 'Unexpected end of the source executable.' }
                $patched.Write($buffer, 0, $read)
            }
            Write-Payload $patched $Variant $assets
            $original.CopyTo($patched)
            if ($patched.Length -ne [long]$Variant.outputSize) { throw 'The patched executable has an unexpected size.' }

            [long]$previousEnd = 0
            foreach ($edit in @($Variant.changes | Sort-Object { [long]$_.offset })) {
                [long]$offset = $edit.offset
                $before = Convert-Hex $edit.before
                $after = Convert-Hex $edit.after
                if ($before.Length -eq 0 -or $before.Length -ne $after.Length -or
                    $offset -lt $previousEnd -or $offset -gt $insert - $before.LongLength) {
                    throw 'The package contains an invalid edit range.'
                }
                $patched.Position = $offset
                foreach ($byte in $before) {
                    if ($patched.ReadByte() -ne $byte) {
                        throw ('The source executable differs at offset ' + ($patched.Position - 1))
                    }
                }
                $patched.Position = $offset
                $patched.Write($after, 0, $after.Length)
                $previousEnd = $offset + $after.LongLength
            }
            $patched.Flush($true)
        }
        finally { $patched.Dispose() }
    }
    finally { $original.Dispose() }

    if ((Get-PathHash $To) -cne $Variant.outputSha256) { throw 'The patched executable failed verification.' }
}

function Copy-Verified([string]$From, [string]$To, [string]$Hash) {
    Assert-PlainPath $From
    [IO.File]::Copy($From, $To, $false)
    if ((Get-PathHash $To) -cne $Hash) { throw "The executable copy failed verification at $To" }
}

function New-LocalTemp([string]$Directory) {
    return Join-Path $Directory ('.ready-set-gas-' + [guid]::NewGuid().ToString('N') + '.tmp')
}

function Set-VerifiedExecutable([string]$Game, [string]$Candidate, [string]$Scratch, [string]$BeforeHash, [string]$AfterHash) {
    Assert-GameClosed $Game
    if ((Get-PathHash $Candidate) -cne $AfterHash -or (Get-PathHash $Game) -cne $BeforeHash) {
        throw 'The executable changed during preparation. Close the game and retry.'
    }

    $displaced = New-LocalTemp $Scratch
    [IO.File]::Replace($Candidate, $Game, $displaced)
    if ((Get-PathHash $displaced) -cne $BeforeHash) {
        if ((Get-PathHash $Game) -ceq $AfterHash) {
            $superseded = New-LocalTemp $Scratch
            [IO.File]::Replace($displaced, $Game, $superseded)
            if ((Get-PathHash $superseded) -ceq $AfterHash) { [IO.File]::Delete($superseded) }
            else { throw "Another write occurred during recovery. Its executable is preserved at $superseded" }
            throw 'The game changed during replacement. The concurrent update was restored.'
        }
        throw "The game changed during replacement. The previous executable is preserved at $displaced"
    }
    if ((Get-PathHash $Game) -cne $AfterHash) {
        throw "The game changed immediately after replacement. The previous executable is preserved at $displaced"
    }
    [IO.File]::Delete($displaced)
}

function Read-PatchSpec {
    $manifest = Join-Path $PSScriptRoot 'Ready_Set_Gas_Patch.json'
    Assert-PlainPath $manifest
    $data = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($manifest))
    if ($data.gameVersion -cnotmatch '\A[0-9]+(?:\.[0-9]+)+\z' -or @($data.variants).Count -eq 0) {
        throw 'The Ready-Set-Gas patch manifest is invalid.'
    }
    $inputs = @{}
    $outputs = @{}
    foreach ($variant in @($data.variants)) {
        if ($variant.inputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
            $variant.outputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
            $variant.inputSha256 -ceq $variant.outputSha256 -or $inputs.ContainsKey($variant.inputSha256) -or
            $outputs.ContainsKey($variant.outputSha256)) {
            throw 'The Ready-Set-Gas patch manifest contains an invalid executable variant.'
        }
        $inputs[$variant.inputSha256] = $variant
        $outputs[$variant.outputSha256] = $variant.inputSha256
    }
    $legacy = $data.PSObject.Properties['legacyVariants']
    if ($legacy -and $null -ne $legacy.Value) {
        foreach ($variant in @($legacy.Value)) {
            if ($variant.inputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
                $variant.outputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
                !$inputs.ContainsKey($variant.inputSha256) -or $outputs.ContainsKey($variant.outputSha256)) {
                throw 'The Ready-Set-Gas patch manifest contains an invalid previous executable variant.'
            }
            $outputs[$variant.outputSha256] = $variant.inputSha256
        }
    }
    foreach ($hash in $outputs.Keys) {
        if ($inputs.ContainsKey($hash)) { throw 'The Ready-Set-Gas patch manifest has conflicting executable hashes.' }
    }
    return [pscustomobject]@{ Data = $data; Inputs = $inputs; Outputs = $outputs }
}

function Read-InstallState([string]$Receipt, [object]$Spec) {
    Assert-PlainPath $Receipt
    $state = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($Receipt))
    if ($state.product -cne $packageId -or $state.format -ne 1 -or
        $state.inputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or $state.outputSha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
        $Spec.Outputs[$state.outputSha256] -cne $state.inputSha256) {
        throw 'The Ready-Set-Gas install record does not match this release. Use its matching removal command.'
    }
    return $state
}

function Write-InstallRecord([string]$Path, [object]$Variant) {
    $record = [ordered]@{
        product = $packageId
        format = 1
        inputSha256 = $Variant.inputSha256
        outputSha256 = $Variant.outputSha256
    }
    if (![IO.File]::Exists($Path)) {
        [IO.File]::WriteAllText($Path, ($record | ConvertTo-Json))
        return
    }
    Assert-PlainPath $Path
    $parent = [IO.Path]::GetDirectoryName($Path)
    $temp = New-LocalTemp $parent
    $displaced = New-LocalTemp $parent
    try {
        [IO.File]::WriteAllText($temp, ($record | ConvertTo-Json))
        [IO.File]::Replace($temp, $Path, $displaced)
        [IO.File]::Delete($displaced)
    }
    finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
}

$mutex = $null
$held = $false
$stage = $null
$candidate = $null
try {
    if ($GameFolder) { $GameExe = Join-Path $GameFolder 'game.exe' }
    if (!$GameExe) { $GameExe = Select-GameExecutable }
    if (!$GameExe) { return }
    $item = Get-Item -LiteralPath $GameExe -Force
    if ($item -isnot [IO.FileInfo] -or $item.Name -ne 'game.exe') {
        throw 'Select game.exe in your Groundwork Simulator installation.'
    }
    $game = $item.FullName
    $folder = $item.DirectoryName
    Assert-PlainPath $game
    $support = Join-Path $folder 'Ready_Set_Gas'
    $receipt = Join-Path $support 'install.json'
    $backup = Join-Path $support 'game.before-ready-set-gas.bak'

    $mutexKey = Get-ByteHash ([Text.Encoding]::UTF8.GetBytes($folder.ToUpperInvariant()))
    $mutex = New-Object Threading.Mutex($false, "SetAName_ReadySetGas_$mutexKey")
    try { $held = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (!$held) { throw 'Ready-Set-Gas setup is already running for this game.' }

    $spec = Read-PatchSpec
    $current = Get-PathHash $game
    $state = $null
    $ownsCurrent = $false
    if (Test-Path -LiteralPath $support) {
        Assert-PlainPath $support
        if (!(Test-Path -LiteralPath $receipt -PathType Leaf)) {
            throw "The folder $support exists without a Ready-Set-Gas install record. Its contents were preserved."
        }
        $state = Read-InstallState $receipt $spec
        $ownsCurrent = $spec.Outputs[$current] -ceq $state.inputSha256
    }
    elseif ($spec.Outputs.ContainsKey($current)) {
        throw 'A Ready-Set-Gas executable exists without its install record and backup. The game executable was preserved.'
    }

    if ($Action -eq 'Remove') {
        if (!$state) { Write-Host 'Ready-Set-Gas is already removed.'; return }
        if ($ownsCurrent) {
            Assert-GameClosed $game
            if (![IO.File]::Exists($backup) -or (Get-PathHash $backup) -cne $state.inputSha256) {
                throw 'The original executable backup is missing or modified. The installed game was preserved.'
            }
            $candidate = New-LocalTemp $support
            Copy-Verified $backup $candidate $state.inputSha256
            Set-VerifiedExecutable $game $candidate $support $current $state.inputSha256
        }
        elseif ($current -cne $state.inputSha256) {
            Write-Host 'The game executable changed after installation. Keeping the current game executable.'
        }

        if ([IO.File]::Exists($backup)) {
            if ((Get-PathHash $backup) -ceq $state.inputSha256) { [IO.File]::Delete($backup) }
            else { Write-Host "Keeping changed backup at $backup" }
        }
        [IO.File]::Delete($receipt)
        if (@([IO.Directory]::EnumerateFileSystemEntries($support)).Count -eq 0) {
            [IO.Directory]::Delete($support, $false)
        }
        Write-Host 'Ready-Set-Gas removed.'
        return
    }

    if (![IO.File]::Exists((Join-Path $folder 'assets.pak'))) {
        throw 'Select the Groundwork Simulator Steam folder that contains game.exe and assets.pak.'
    }
    if ($state -and !$ownsCurrent -and $current -cne $state.inputSha256) {
        throw 'The game executable changed after installation. Remove the previous Ready-Set-Gas release, then retry with a supported build.'
    }
    $inputHash = $current
    if ($state) { $inputHash = $state.inputSha256 }
    $variant = $spec.Inputs[$inputHash]
    if (!$variant) {
        throw "Unsupported game.exe. This package requires a supported Groundwork Simulator $($spec.Data.gameVersion) executable. The installed game was preserved."
    }
    if ($current -ceq $variant.outputSha256) {
        if (![IO.File]::Exists($backup) -or (Get-PathHash $backup) -cne $inputHash) {
            throw 'Ready-Set-Gas is installed, but its original executable backup is missing or modified.'
        }
        if ($state.outputSha256 -cne $current) { Write-InstallRecord $receipt $variant }
        Write-Host 'Ready-Set-Gas is already installed. Launch Groundwork Simulator from Steam.'
        return
    }
    Assert-GameClosed $game

    if (!$state) {
        $stage = New-LocalTemp $folder
        [void][IO.Directory]::CreateDirectory($stage)
        $stageBackup = Join-Path $stage 'game.before-ready-set-gas.bak'
        Copy-Verified $game $stageBackup $inputHash
        $candidate = New-LocalTemp $stage
        Write-PatchedExecutable $stageBackup $candidate $spec.Data $variant
        Write-InstallRecord (Join-Path $stage 'install.json') $variant
        [IO.Directory]::Move($stage, $support)
        $stage = $null
        $candidate = Join-Path $support ([IO.Path]::GetFileName($candidate))
    }
    else {
        if (![IO.File]::Exists($backup)) {
            if ($ownsCurrent) { throw 'The original executable backup is missing. The installed game was preserved.' }
            $candidate = New-LocalTemp $support
            Copy-Verified $game $candidate $inputHash
            [IO.File]::Move($candidate, $backup)
        }
        if ((Get-PathHash $backup) -cne $inputHash) { throw 'The original executable backup was modified.' }
        $candidate = New-LocalTemp $support
        Write-PatchedExecutable $backup $candidate $spec.Data $variant
        # Flag ownership before swapping executables. This release accepts both
        # verified outputs if it must resume an interrupted upgrade.
        if ($state.outputSha256 -cne $variant.outputSha256) { Write-InstallRecord $receipt $variant }
    }

    Set-VerifiedExecutable $game $candidate $support $current $variant.outputSha256
    if ($ownsCurrent) { Write-Host 'Ready-Set-Gas upgraded. Launch Groundwork Simulator from Steam.' }
    else { Write-Host 'Ready-Set-Gas installed. Launch Groundwork Simulator from Steam.' }
}
catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
finally {
    if ($candidate -and [IO.File]::Exists($candidate)) { [IO.File]::Delete($candidate) }
    if ($stage -and [IO.Directory]::Exists($stage)) { [IO.Directory]::Delete($stage, $true) }
    if ($held) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
