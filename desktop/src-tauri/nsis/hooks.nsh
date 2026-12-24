!macro NSIS_HOOK_PREINSTALL
  nsExec::Exec 'taskkill /F /T /IM "bharatlaw-ai-desktop.exe"'
  nsExec::Exec 'taskkill /F /T /IM "bharatlaw-backend.exe"'
  Sleep 800
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  nsExec::Exec 'taskkill /F /T /IM "bharatlaw-ai-desktop.exe"'
  nsExec::Exec 'taskkill /F /T /IM "bharatlaw-backend.exe"'
  Sleep 800
!macroend
