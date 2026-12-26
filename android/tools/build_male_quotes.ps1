# Rebuild the existing Android quote library using the Windows Mandarin male voice.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$synthType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$voice = $synthType::AllVoices | Where-Object { $_.DisplayName -eq 'Microsoft Kangkang' -and $_.Gender -eq 'Male' }
if (!$voice) { throw 'Install the Microsoft Kangkang zh-CN voice first.' }
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1
} | Select-Object -First 1
$waitAudio = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime])
$src = Join-Path $PSScriptRoot '../app/src/main'
$java = Get-Content (Join-Path $src 'java/com/mjpilot/android/TableQuotes.java') -Encoding UTF8 -Raw
$out = Join-Path $src 'assets/male_quotes'
New-Item -ItemType Directory -Force $out | Out-Null
$synth = [Activator]::CreateInstance($synthType)
$synth.Voice = $voice
$hash = [Security.Cryptography.SHA256]::Create()
$wav = [IO.Path]::GetTempFileName()
try {
    $lines = foreach ($match in [regex]::Matches($java, '(?m)^\s+[A-Z]+\("[^"]+", \d+, "([^"]+)"\)')) {
        $match.Groups[1].Value -split '\\n'
    }
    if (!$lines) { throw 'No quote definitions found.' }
    foreach ($line in ($lines | Sort-Object -Unique)) {
        $id = [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($line))).Replace('-','').ToLowerInvariant()
        $task = $waitAudio.Invoke($null, @($synth.SynthesizeTextToStreamAsync($line)))
        $audio = $task.GetAwaiter().GetResult()
        $stream = [IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($audio)
        $file = [IO.File]::Create($wav)
        try { $stream.CopyTo($file) } finally { $file.Dispose(); $stream.Dispose() }
        ffmpeg.exe -nostdin -loglevel error -y -i $wav -ac 1 -c:a libvorbis -q:a 4 (Join-Path $out "$id.ogg")
        if ($LASTEXITCODE) { throw "Encoding failed for $id" }
    }
    Write-Output "Built $($lines.Count) lines with $($voice.DisplayName)"
} finally {
    $synth.Dispose()
    $hash.Dispose()
    Remove-Item -LiteralPath $wav
}
