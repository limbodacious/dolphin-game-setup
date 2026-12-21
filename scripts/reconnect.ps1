# reconnect.ps1 - what Reconnect.bat runs. Windows PowerShell 5.1. Forgets every paired Switch Pro Controller,
# then pairs up to 4 again one by one (hold HOME). Run with -Check for read-only diagnostics.
param([switch]$Check)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Devices.Bluetooth.BluetoothDevice,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
$null=[Windows.Devices.Enumeration.DeviceInformation,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
$null=[Windows.Devices.Enumeration.DeviceInformationCollection,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
$null=[Windows.Devices.Enumeration.DeviceUnpairingResult,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
$null=[Windows.Devices.Enumeration.DevicePairingResult,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1' } | Select-Object -First 1
function Wait-BluetoothOperation($Operation, [type]$ResultType) {
    $task=$asTask.MakeGenericMethod($ResultType).Invoke($null,@($Operation))
    if (!$task.Wait(60000)) { $Operation.Cancel(); throw 'Windows operation timed out' }
    $task.GetAwaiter().GetResult()
}

$props=[string[]]@('System.Devices.Aep.IsPaired','System.Devices.Aep.CanPair','System.Devices.Aep.IsConnected','System.Devices.Aep.DeviceAddress')
function Find-Controller([bool]$Paired) {
    $query=[Windows.Devices.Bluetooth.BluetoothDevice]::GetDeviceSelectorFromPairingState($Paired)
    $op=[Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($query, $props)
    Wait-BluetoothOperation $op ([Windows.Devices.Enumeration.DeviceInformationCollection]) | Where-Object { $_.Name -eq 'Pro Controller' -and $_.Pairing.IsPaired -eq $Paired }
}
# WinRT sends events from background threads. Queue them without calling PowerShell there.
function Add-DiscoveryListener($Watcher, $Queue, $EventName) {
    $expr=[System.Linq.Expressions.Expression]
    $method=$Watcher.GetType().GetMethod("add_$EventName")
    $delegateType=$method.GetParameters()[0].ParameterType
    $types=$delegateType.GetGenericArguments()
    $sender=$expr::Parameter($types[0], 'sender')
    $info=$expr::Parameter($types[1], 'info')
    $enqueue=$expr::Call($expr::Constant($Queue),$Queue.GetType().GetMethod('Enqueue'),[System.Linq.Expressions.Expression[]]@($info))
    $callback=$expr::Lambda($delegateType,$enqueue,[System.Linq.Expressions.ParameterExpression[]]@($sender,$info)).Compile()
    $method.Invoke($Watcher,@($callback))
}

# Waits for a Pro Controller in pairing mode. $Allowed: the ids this run may pair (the pairings it removed);
# with $AnyNew, also a Pro Controller this PC has never paired. $Exclude: ids already paired in this run.
function Find-NearbyController($Allowed, [bool]$Paired, [int]$Seconds, [string]$Method, [switch]$AnyNew, $Exclude=@()) {
    $query=[Windows.Devices.Bluetooth.BluetoothDevice]::GetDeviceSelectorFromPairingState($Paired)
    $watcher=[Windows.Devices.Enumeration.DeviceInformation]::CreateWatcher($query,$props)
    $queue=New-Object 'System.Collections.Concurrent.ConcurrentQueue[object]'
    $added=Add-DiscoveryListener $watcher $queue 'Added'
    $updated=Add-DiscoveryListener $watcher $queue 'Updated'
    $seen=@{}
    try {
        $watcher.Start()
        $timer=[Diagnostics.Stopwatch]::StartNew()
        while ($timer.Elapsed.TotalSeconds -lt $Seconds) {
            if ($watcher.Status -eq 'Aborted') { throw 'Discovery stopped' }
            $item=$null
            while ($queue.TryDequeue([ref]$item)) {
                if ($item.Id -in $Exclude) { continue }
                if ($item -is [Windows.Devices.Enumeration.DeviceInformation]) {
                    if (!($item.Id -in $Allowed) -and !$AnyNew) { continue }
                    # A controller this PC has never seen shows up without a name; the name follows in an update.
                    if ($item.Name -and $item.Name -ne 'Pro Controller') { continue }
                    $seen[$item.Id]=$item
                } elseif ($seen.ContainsKey($item.Id)) {
                    $seen[$item.Id].Update($item)
                } else { continue }
                $device=$seen[$item.Id]
                if ($device.Name -ne 'Pro Controller') { continue }
                if ($device.Pairing.IsPaired -eq $Paired -and ($Paired -or $device.Pairing.CanPair)) {
                    if ($Method) {
                        if ($Paired) { throw 'Mismatched controller' }
                        Write-Host 'Pairing now. Accept any Windows pairing prompt for the controller.'
                        # Keep the live discovery session open while Windows pairs this endpoint.
                        return @($device.Id, (Request-ControllerPairing $device $Method))
                    }
                    return $device
                }
            }
            Start-Sleep -Milliseconds 120
        }
    } finally {
        if ($watcher.Status -in 'Started','EnumerationCompleted') { $watcher.Stop() }
        $watcher.remove_Added($added)
        $watcher.remove_Updated($updated)
    }
}

function Test-ControllerRadio {
    $null=[Windows.Devices.Bluetooth.BluetoothAdapter,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
    $null=[Windows.Devices.Radios.Radio,Windows.Devices.Radios,ContentType=WindowsRuntime]
    $adapter=Wait-BluetoothOperation ([Windows.Devices.Bluetooth.BluetoothAdapter]::GetDefaultAsync()) ([Windows.Devices.Bluetooth.BluetoothAdapter])
    if (!$adapter -or !$adapter.IsClassicSupported) { return $false }
    $radio=Wait-BluetoothOperation ($adapter.GetRadioAsync()) ([Windows.Devices.Radios.Radio])
    return ($radio.State -eq 'On')
}

function Test-ControllerConnection($TargetId) {
    $query=[Windows.Devices.Bluetooth.BluetoothDevice]::GetDeviceSelectorFromConnectionStatus('Connected')
    $op=[Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($query, $props)
    $connected=Wait-BluetoothOperation $op ([Windows.Devices.Enumeration.DeviceInformationCollection])
    return $TargetId -in $connected.Id
}

function Remove-ControllerPairing($Device) {
    $result=Wait-BluetoothOperation ($Device.Pairing.UnpairAsync()) ([Windows.Devices.Enumeration.DeviceUnpairingResult])
    return $result.Status.ToString()
}

# ConfirmOnly is scoped to this device. Windows still handles any consent UI.
# The callback runs on a Windows thread with no PowerShell runspace.
function Register-ControllerConfirmation($Custom) {
    $expr=[System.Linq.Expressions.Expression]
    $method=$Custom.GetType().GetMethod('add_PairingRequested')
    $delegateType=$method.GetParameters()[0].ParameterType
    $types=$delegateType.GetGenericArguments()
    $sender=$expr::Parameter($types[0], 'sender')
    $info=$expr::Parameter($types[1], 'info')
    $accept=$expr::Call($info,$types[1].GetMethod('Accept',[type[]]@()))
    $kind=$expr::Property($info,'PairingKind')
    $only=$expr::Constant([Windows.Devices.Enumeration.DevicePairingKinds]::ConfirmOnly)
    $body=$expr::IfThen($expr::Equal($kind,$only),$accept)
    $callback=$expr::Lambda($delegateType,$body,[System.Linq.Expressions.ParameterExpression[]]@($sender,$info)).Compile()
    $method.Invoke($Custom,@($callback))
}

function Request-ControllerPairing($Device, $Method) {
    if ($Method -eq 'ConfirmOnly') {
        $custom=$Device.Pairing.Custom
        $token=Register-ControllerConfirmation $custom
        try {
            $op=$custom.PairAsync([Windows.Devices.Enumeration.DevicePairingKinds]::ConfirmOnly)
            $result=Wait-BluetoothOperation $op ([Windows.Devices.Enumeration.DevicePairingResult])
        } finally {
            $custom.remove_PairingRequested($token)
        }
    } else {
        $result=Wait-BluetoothOperation ($Device.Pairing.PairAsync()) ([Windows.Devices.Enumeration.DevicePairingResult])
    }
    return $result.Status.ToString()
}

function Test-PairedId($TargetId) {
    $query=[Windows.Devices.Bluetooth.BluetoothDevice]::GetDeviceSelectorFromPairingState($true)
    $op=[Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($query, $props)
    $devices=Wait-BluetoothOperation $op ([Windows.Devices.Enumeration.DeviceInformationCollection])
    return $TargetId -in $devices.Id
}

function Wait-ControllerState($TargetId, [bool]$Paired, [int]$Seconds) {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $matches=0
    do {
        if ((Test-PairedId $TargetId) -eq $Paired) {
            $matches++
            if ($matches -ge 2) { return $true }
        } else {
            $matches=0
        }
        Start-Sleep -Milliseconds 400
    } while ($timer.Elapsed.TotalSeconds -lt $Seconds)
    return $false
}

# Pairs one controller: any of $Allowed (removed earlier in this run) or, with $AnyNew, a new one.
# -> the paired id, or $null.
function Connect-Controller($Allowed, $Exclude, [int]$Number, [int]$Count, [switch]$AnyNew) {
    do {
        Write-Host ''
        Write-Host "Controller $Number of ${Count}: hold its HOME button until the lights flash." -ForegroundColor Cyan
        foreach ($method in 'Standard','ConfirmOnly') {
            Write-Host 'Looking for it...'
            # Windows can list a controller before it is really in pairing mode (or while it is still waking up),
            # and pairing it then fails at once. So keep trying quietly for a while before reporting a failure.
            $timer=[Diagnostics.Stopwatch]::StartNew()
            do {
                $found=Find-NearbyController $Allowed $false 45 $method -AnyNew:$AnyNew -Exclude $Exclude
                if (!$found) { break }
                $id, $status=$found
                if ($status -in 'PairingCanceled','RejectedByHandler','AccessDenied','AuthenticationNotAllowed') { break }
                # Even Failed can arrive before the paired-device list settles.
                $ok=(Wait-ControllerState $id $true 4) -or $status -in 'Paired','AlreadyPaired','OperationAlreadyInProgress'
                if ($ok) { break }
                Start-Sleep -Seconds 2
            } while ($timer.Elapsed.TotalSeconds -lt 30)
            if (!$found) {
                Write-Host 'No controller found in pairing mode.'
                break
            }
            Write-Host "Windows pairing ($method): $status"
            if ($status -in 'PairingCanceled','RejectedByHandler','AccessDenied','AuthenticationNotAllowed') {
                return $null
            }
            if ($ok) {
                if ((Wait-ControllerConnection $id) -ne 1) { return $id }
                return $null
            }
            if ($method -eq 'Standard') {
                Write-Host 'Retrying with Windows confirmation pairing. If the lights stopped, hold HOME again.'
            }
        }
        if ((Read-Host 'Press Enter to try this controller again or Q to quit') -eq 'Q') { return $null }
    } while ($true)
}

function Wait-ControllerConnection($TargetId) {
    Write-Host 'Checking the connection...'
    for ($i=0; $i -lt 15; $i++) {
        if ((Test-ControllerConnection $TargetId) -and (Test-PairedId $TargetId)) {
            Write-Host 'Paired and connected.' -ForegroundColor Green
            return 0
        }
        if ($i -eq 4) { Write-Host 'If the lights stopped, press HOME once.' }
        Start-Sleep -Seconds 1
    }
    if (Test-PairedId $TargetId) {
        Write-Host 'Windows reports paired but disconnected. Press HOME once to wake it.'
        return 2
    }
    Write-Host 'Windows did not confirm the pairing.'
    return 1
}

function Read-ControllerCount {
    do {
        $answer=(Read-Host 'How many controllers do you want to reconnect? Type 1, 2, 3 or 4, then press Enter').Trim()
    } while ($answer -notin '1','2','3','4')
    return [int]$answer
}

function Invoke-ControllerReconnect {
    if (!(Test-ControllerRadio)) {
        Write-Host 'Turn Bluetooth on and try again.'
        return 1
    }
    $controllers=@(Find-Controller $true)
    if ($Check) {
        Write-Host "Found $($controllers.Count) paired Pro Controller(s)."
        foreach ($d in $controllers) {
            $custom=$d.Pairing.Custom
            $custom.remove_PairingRequested((Register-ControllerConfirmation $custom))
            Write-Host "  connected: $(Test-ControllerConnection $d.Id)"
        }
        $null=Find-NearbyController @() $false 2 -AnyNew
        Write-Host 'Discovery check completed. Pairing unchanged.'
        return 0
    }
    $count=Read-ControllerCount
    # Fail before removing anything if this PC cannot register the fallback.
    foreach ($d in $controllers) {
        $custom=$d.Pairing.Custom
        $custom.remove_PairingRequested((Register-ControllerConfirmation $custom))
    }
    if ($controllers.Count -gt $count) {
        Write-Host "This PC has $($controllers.Count) Pro Controllers paired. All of them get unpaired; the ones you don't reconnect now need this again later."
    }
    $removed=@()
    foreach ($d in $controllers) {
        Write-Host "Removing old pairing $($removed.Count + 1) of $($controllers.Count)..."
        $status=Remove-ControllerPairing $d
        if ($status -notin 'Unpaired','AlreadyUnpaired') {
            Write-Host "Windows could not remove the pairing ($status)."
            return 1
        }
        $removed+=$d.Id
    }
    foreach ($id in $removed) {
        if (!(Wait-ControllerState $id $false 12)) {
            Write-Host 'Windows still lists an old pairing. No second removal attempted.'
            return 1
        }
    }
    $done=@()
    for ($k=1; $k -le $count; $k++) {
        # Any Pro Controller in pairing mode counts: the old pairings were removed above, and a new one is welcome.
        $id=Connect-Controller $removed $done $k $count -AnyNew
        if (!$id) {
            Write-Host "Stopped at controller $k. $($done.Count) of $count reconnected."
            return 1
        }
        $done+=$id
    }
    Write-Host ''
    Write-Host "All $count controller(s) reconnected. Now open Dolphin." -ForegroundColor Green
    return 0
}

if ($MyInvocation.InvocationName -ne '.') {
    $mutex=New-Object Threading.Mutex($false,'Local\ProControllerReconnect')
    $active=$false
    try {
        try { $active=$mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $active=$true }
        if (!$active) { Write-Host 'Reconnect is already running.'; exit 2 }
        $code=Invoke-ControllerReconnect
    } catch {
        Write-Host "Bluetooth operation failed at line $($_.InvocationInfo.ScriptLineNumber) ($($_.Exception.GetBaseException().HResult))."
        $code=1
    } finally {
        if ($active) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
    if ($code -eq 1 -and !$Check) {
        Write-Host 'If Windows has forgotten the controller, use Bluetooth settings > Add device > Bluetooth.'
    }
    exit $code
}