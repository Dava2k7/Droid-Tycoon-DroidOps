Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "DroidOps-Languages.nsh"
!include "LogicLib.nsh"
Name "Danksy DroidOps 1.0.70 - Language Test"
OutFile "${OUTPUT}"
InstallDir "$PROGRAMFILES64\Danksy\DroidOps"
RequestExecutionLevel admin
SetCompressor lzma
VIProductVersion "1.0.70.0"
VIAddVersionKey "ProductName" "Danksy DroidOps"
VIAddVersionKey "CompanyName" "Danksy"
VIAddVersionKey "FileDescription" "Danksy DroidOps 1.0.70 Language Test"
VIAddVersionKey "FileVersion" "1.0.70"
VIAddVersionKey "LegalCopyright" "Copyright 2026 Danksy"
!define MUI_ICON "${SOURCE_ROOT}/droidops/assets/app.ico"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro DROIDOPS_INSTALL_LANGUAGES
Function .onInit
  !insertmacro MUI_LANGDLL_DISPLAY
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "$(DroidOpsWindows)"
    Abort
  ${EndIf}
  SetRegView 64
  ReadRegStr $0 HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DanksyDroidOps" "DisplayVersion"
  ${If} $0 != "1.0.70"
    MessageBox MB_ICONSTOP "$(DroidOpsNeedFull)"
    Abort
  ${EndIf}
  ReadRegStr $INSTDIR HKLM "Software\Danksy\DroidOps" "InstallDir"
  ${If} $INSTDIR == ""
  ${OrIfNot} ${FileExists} "$INSTDIR\DroidOps.exe"
  ${OrIfNot} ${FileExists} "$INSTDIR\runtime\pythonw.exe"
  ${OrIfNot} ${FileExists} "$INSTDIR\droidops\app.py"
    MessageBox MB_ICONSTOP "$(DroidOpsNotFound)"
    Abort
  ${EndIf}
  MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "$(DroidOpsClose)" IDOK +2
  Abort
FunctionEnd
Section "Multilingual test update"
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "${SOURCE_ROOT}/private-update-payload/*"
  !insertmacro DROIDOPS_WRITE_LANGUAGE
SectionEnd
