# Rough check that each narration scene says its script: Windows' built-in offline recognizer (System.Speech),
# dictation grammar. Prints one line per scene: what it heard. Its accuracy is modest; use it to catch garbled or
# skipped sentences, not exact wording.
#   powershell -File tools/video/transcribe.ps1
Add-Type -AssemblyName System.Speech
$dir = Join-Path $PSScriptRoot 'out\audio'
Get-ChildItem $dir -Filter 'scene??.wav' | Sort-Object Name | ForEach-Object {
  $tmp = Join-Path $env:TEMP ($_.BaseName + '_16k.wav')
  & ffmpeg -v error -y -i $_.FullName -ar 16000 -ac 1 -sample_fmt s16 $tmp
  $r = New-Object System.Speech.Recognition.SpeechRecognitionEngine([System.Globalization.CultureInfo]::new('en-US'))
  $r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  $r.SetInputToWaveFile($tmp)
  $words = @()
  for ($i = 0; $i -lt 60; $i++) {
    try { $res = $r.Recognize() } catch { break }
    if ($null -eq $res) { break }
    $words += $res.Text
  }
  $r.Dispose()
  "$($_.BaseName): $($words -join ' ')"
}
