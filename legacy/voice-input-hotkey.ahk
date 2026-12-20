#Requires AutoHotkey v2.0
#SingleInstance Force
Persistent
SendMode "Input"
InstallKeybdHook
InstallMouseHook

A_IconTip := "Codex voice input"

global DictationActive := false
global StatusGui := ""
global StatusText := ""

#HotIf WinActive("ahk_exe ChatGPT.exe")

$MButton:: ToggleDictation()
^!Space:: ToggleDictation()

#HotIf

ToggleDictation() {
    global DictationActive

    Send("{Blind}{LCtrl up}{RCtrl up}{LAlt up}{RAlt up}{LShift up}{RShift up}{LWin up}{RWin up}")
    Sleep(20)
    Send("#h")

    if DictationActive {
        DictationActive := false
        SoundBeep(660, 80)
        ShowDictationStatus("OFF", "555555")
        SetTimer(HideDictationStatus, -900)
    } else {
        DictationActive := true
        SetTimer(HideDictationStatus, 0)
        SoundBeep(880, 80)
        ShowDictationStatus("REC", "C62828")
    }
}

ShowDictationStatus(label, color) {
    global StatusGui, StatusText

    if !IsObject(StatusGui) {
        StatusGui := Gui("+AlwaysOnTop -Caption +ToolWindow +E0x08000020", "Dictation Status")
        StatusGui.SetFont("s10 bold", "Segoe UI")
        StatusText := StatusGui.Add("Text", "w130 h34 Center +0x200", "")
        StatusText.SetFont("s10 bold cWhite", "Segoe UI")
    }

    StatusGui.BackColor := color
    StatusText.Text := label

    WinGetPos(&x, &y, &width, &height, "A")
    positionX := x + width - 150
    positionY := y + 44
    StatusGui.Show("NA x" positionX " y" positionY " w130 h34")
}

HideDictationStatus() {
    global StatusGui
    if IsObject(StatusGui)
        StatusGui.Hide()
}
