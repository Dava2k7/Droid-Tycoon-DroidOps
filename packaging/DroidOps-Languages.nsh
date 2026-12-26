; Shared setup language choice. Codes are consumed by DroidOps at startup;
; no in-app selector and no changes to the user's saved settings.
!include "LogicLib.nsh"
!define MUI_LANGDLL_ALLLANGUAGES
!macro DROIDOPS_INSTALL_LANGUAGES
  !insertmacro MUI_LANGUAGE "English"
  !insertmacro MUI_LANGUAGE "Spanish"
  !insertmacro MUI_LANGUAGE "French"
  !insertmacro MUI_LANGUAGE "German"
  !insertmacro MUI_LANGUAGE "PortugueseBR"
  !insertmacro MUI_LANGUAGE "Italian"
  LangString DroidOpsWindows ${LANG_ENGLISH} "DroidOps requires 64-bit Windows 10 or 11."
  LangString DroidOpsWindows ${LANG_SPANISH} "DroidOps requiere Windows 10 u 11 de 64 bits."
  LangString DroidOpsWindows ${LANG_FRENCH} "DroidOps nécessite Windows 10 ou 11 64 bits."
  LangString DroidOpsWindows ${LANG_GERMAN} "DroidOps benötigt Windows 10 oder 11 (64 Bit)."
  LangString DroidOpsWindows ${LANG_PORTUGUESEBR} "O DroidOps requer Windows 10 ou 11 de 64 bits."
  LangString DroidOpsWindows ${LANG_ITALIAN} "DroidOps richiede Windows 10 o 11 a 64 bit."
  LangString DroidOpsNeedFull ${LANG_ENGLISH} "Install the full DroidOps 1.0.70 installer first."
  LangString DroidOpsNeedFull ${LANG_SPANISH} "Instala primero la versión completa de DroidOps 1.0.70."
  LangString DroidOpsNeedFull ${LANG_FRENCH} "Installez d'abord la version complète de DroidOps 1.0.70."
  LangString DroidOpsNeedFull ${LANG_GERMAN} "Installiere zuerst die Vollversion von DroidOps 1.0.70."
  LangString DroidOpsNeedFull ${LANG_PORTUGUESEBR} "Instale primeiro a versão completa do DroidOps 1.0.70."
  LangString DroidOpsNeedFull ${LANG_ITALIAN} "Installa prima la versione completa di DroidOps 1.0.70."
  LangString DroidOpsNotFound ${LANG_ENGLISH} "DroidOps 1.0.70 installation not found."
  LangString DroidOpsNotFound ${LANG_SPANISH} "No se encuentra la instalación de DroidOps 1.0.70."
  LangString DroidOpsNotFound ${LANG_FRENCH} "Installation de DroidOps 1.0.70 introuvable."
  LangString DroidOpsNotFound ${LANG_GERMAN} "Die Installation von DroidOps 1.0.70 wurde nicht gefunden."
  LangString DroidOpsNotFound ${LANG_PORTUGUESEBR} "Instalação do DroidOps 1.0.70 não encontrada."
  LangString DroidOpsNotFound ${LANG_ITALIAN} "Installazione di DroidOps 1.0.70 non trovata."
  LangString DroidOpsClose ${LANG_ENGLISH} "Close DroidOps completely before continuing. This test adds language support and preserves your existing settings, runtime and version."
  LangString DroidOpsClose ${LANG_SPANISH} "Cierra DroidOps por completo antes de continuar. Esta prueba añade idiomas y conserva tus ajustes y la versión instalada."
  LangString DroidOpsClose ${LANG_FRENCH} "Fermez complètement DroidOps avant de continuer. Ce test ajoute des langues et conserve vos paramètres et la version installée."
  LangString DroidOpsClose ${LANG_GERMAN} "Schließe DroidOps vollständig, bevor du fortfährst. Dieser Test fügt Sprachen hinzu und behält Einstellungen und installierte Version bei."
  LangString DroidOpsClose ${LANG_PORTUGUESEBR} "Feche o DroidOps completamente antes de continuar. Este teste adiciona idiomas e mantém suas configurações e a versão instalada."
  LangString DroidOpsClose ${LANG_ITALIAN} "Chiudi completamente DroidOps prima di proseguire. Questo test aggiunge lingue e conserva le impostazioni e la versione installata."
!macroend
!macro DROIDOPS_WRITE_LANGUAGE
  StrCpy $R8 "en"
  ${Switch} $LANGUAGE
    ${Case} ${LANG_SPANISH}
      StrCpy $R8 "es"
      ${Break}
    ${Case} ${LANG_FRENCH}
      StrCpy $R8 "fr"
      ${Break}
    ${Case} ${LANG_GERMAN}
      StrCpy $R8 "de"
      ${Break}
    ${Case} ${LANG_PORTUGUESEBR}
      StrCpy $R8 "pt-BR"
      ${Break}
    ${Case} ${LANG_ITALIAN}
      StrCpy $R8 "it"
      ${Break}
  ${EndSwitch}
  ClearErrors
  FileOpen $R9 "$INSTDIR\installed-language.txt" w
  ${IfNot} ${Errors}
    FileWrite $R9 "$R8$\r$\n"
    FileClose $R9
  ${Else}
    SetErrors
  ${EndIf}
!macroend
