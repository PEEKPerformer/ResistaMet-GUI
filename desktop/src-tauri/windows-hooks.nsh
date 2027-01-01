; What the usual Windows installer does beyond Tauri's own template.
;
; Its uninstaller keeps the folder the app lay in, in HKCU, unless "Delete the
; application data" is ticked. The .msi for all users reads that and installs
; into the folder of one person again, where every program of that person can
; change it, and not into Program Files. So the entry goes with the app. An
; update needs it and keeps it.
!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    DeleteRegValue SHCTX "${MANUPRODUCTKEY}" ""
    DeleteRegKey /ifempty SHCTX "${MANUPRODUCTKEY}"
    DeleteRegKey /ifempty SHCTX "${MANUKEY}"
  ${EndIf}
!macroend
