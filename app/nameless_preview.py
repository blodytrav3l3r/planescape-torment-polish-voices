"""Generate in-game Nameless One reply playback and optional UI patches."""


def playback_lua(entries: list[tuple[int, str]]) -> str:
    sounds: dict[int, str] = {}
    for ref, _text in sorted(entries, key=lambda item: item[0]):
        if type(ref) is not int or not 0 <= ref <= 0xFFFFFF:
            raise ValueError("Nieprawidłowy StrRef odpowiedzi.")
        sounds.setdefault(ref, f"PN{ref:06X}")
    table = "\n".join(f"  [{ref}] = \"{resref}\"," for ref, resref in sounds.items())
    return """local pstNamelessSounds = {
""" + table + """
}
function pstNamelessSoundForStrref(strref)
  if type(strref) == "string" then strref = tonumber(strref) end
  if type(strref) ~= "number" then return nil end
  return pstNamelessSounds[strref]
end
function pstNamelessPlayStrref(strref)
  local sound = pstNamelessSoundForStrref(strref)
  if sound then Infinity_PlaySound(sound) end
  return sound
end
function pstNamelessReplyClick(marker)
  pstNamelessPlayStrref(marker)
  worldScreen:OnDialogReplyClick(marker)
end
function pstNamelessPreviewSound(row)
  if type(row) ~= "number" or not dialogTable or not dialogTable[row] then return nil end
  return pstNamelessSoundForStrref(dialogTable[row].marker)
end
function pstNamelessPreviewPlay(row)
  if type(row) ~= "number" or not dialogTable or not dialogTable[row] then return end
  pstNamelessPlayStrref(dialogTable[row].marker)
end
"""


def click_playback_patch_lines(prefix: str) -> list[str]:
    return [f"COPY ~{prefix}/M_PNCLK.lua~ ~override/M_PNCLK.lua~", *menu_patch(click_playback=True)]


def preview_component_lines(tp2_name: str, response_component: int) -> list[str]:
    return [
        "BEGIN ~Głośniczki odpowiedzi Bezimiennego (eksperymentalne)~",
        f"REQUIRE_COMPONENT ~{tp2_name}~ {response_component} ~Najpierw zainstaluj odpowiedzi Bezimiennego.~",
        *menu_patch(preview=True),
    ]


def strref_toggle_component_lines() -> list[str]:
    return [
        "BEGIN ~Przełącznik STRREF w dialogach (eksperymentalne)~",
        *menu_patch(strref_toggle=True),
    ]


def menu_patch(*, click_playback: bool = False, preview: bool = False, strref_toggle: bool = False) -> list[str]:
    if not (click_playback or preview or strref_toggle):
        return []
    lines = ["COPY_EXISTING ~UI.MENU~ ~override~"]
    if click_playback:
        lines.extend([
            "  REPLACE_TEXTUALLY EXACT_MATCH ~worldScreen:OnDialogReplyClick(~ ~pstNamelessReplyClick(~",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessReplyClick(~ pst_click_count",
            "  PATCH_IF (pst_click_count != 20) BEGIN PATCH_FAIL ~Nieznany uklad wywolan odpowiedzi w UI.MENU; pominieto odtwarzanie odpowiedzi.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~function buildResponsesList()~ pst_loader_count",
            "  PATCH_IF (pst_loader_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad funkcji dialogu.~ END",
            "  REPLACE_TEXTUALLY EXACT_MATCH ~function buildResponsesList()~ ~if not pstNamelessSoundForStrref then Infinity_DoFile('M_PNCLK') end%WNL%%TAB%function buildResponsesList()~",
        ])
    if preview:
        old = """\t\t\ttext
\t\t\t{
\t\t\t\tarea 0 0 -1 -1
\t\t\t\ttext lua "getDialogEntryText(rowNumber)"
\t\t\t\ttext style "normal"
\t\t\t\ttext highlight 1
\t\t\t\tindent 1
\t\t\t}"""
        new = """\t\t\tbutton
\t\t\t{
\t\t\t\tarea 0 0 26 24
\t\t\t\ttext lua "'>'"
\t\t\t\ttext style "button"
\t\t\t\tenabled "not (pstNamelessPreviewSound(rowNumber) == nil)"
\t\t\t\taction "pstNamelessPreviewPlay(rowNumber)"
\t\t\t}
\t\t\ttext
\t\t\t{
\t\t\t\tarea 30 0 -1 -1
\t\t\t\ttext lua "getDialogEntryText(rowNumber)"
\t\t\t\ttext style "normal"
\t\t\t\ttext highlight 1
\t\t\t\tindent 1
\t\t\t}"""
        anchor = '\n\t\t}\n\t\tname "worldPlayerDialogChoicesList"\n\t\tarea 226 24 580 204'
        for newline in ("%WNL%", "%LNL%"):
            before = (old + anchor).replace("\n", newline).replace("\t", "%TAB%")
            after = (new + anchor).replace("\n", newline).replace("\t", "%TAB%")
            lines.append(f"  REPLACE_TEXTUALLY EXACT_MATCH ~{before}~ ~{after}~")
        lines.extend([
            '  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessPreviewPlay(rowNumber)~ pst_preview_count',
            '  PATCH_IF (pst_preview_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad UI.MENU; pominieto glosniczki.~ END',
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessReplyClick(~ pst_click_count",
            "  PATCH_IF (pst_click_count != 20) BEGIN PATCH_FAIL ~Brak odtwarzania odpowiedzi Bezimiennego w UI.MENU; pominieto glosniczki.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~Infinity_DoFile('M_PNCLK')~ pst_loader_count",
            '  PATCH_IF (pst_loader_count != 1) BEGIN PATCH_FAIL ~Brak mapy audio Bezimiennego w UI.MENU; pominieto glosniczki.~ END',
        ])
    if strref_toggle:
        anchor = "\tsize 80 768\n\tignoreEsc\n\tignoreFocus 1\n\tlabel"
        replacement = """\tsize 80 768
\tignoreEsc
\tignoreFocus 1
\tbutton
\t{
\t\tarea 8 500 64 30
\t\ttext "STRREF +"
\t\ttext style "button"
\t\taction "C:StrrefOn(); SetPrivateProfileString('Program Options','Strref On',1)"
\t}
\tbutton
\t{
\t\tarea 8 536 64 30
\t\ttext "STRREF -"
\t\ttext style "button"
\t\taction "C:StrrefOff(); SetPrivateProfileString('Program Options','Strref On',0)"
\t}
\tlabel"""
        for newline in ("%WNL%", "%LNL%"):
            before = anchor.replace("\n", newline).replace("\t", "%TAB%")
            after = replacement.replace("\n", newline).replace("\t", "%TAB%")
            lines.append(f"  REPLACE_TEXTUALLY EXACT_MATCH ~{before}~ ~{after}~")
        lines.extend([
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~C:StrrefOn(); SetPrivateProfileString('Program Options','Strref On',1)~ pst_strref_on_count",
            "  PATCH_IF (pst_strref_on_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad WORLD_DIALOG_LEFT w UI.MENU.~ END",
        ])
    lines.append("  BUT_ONLY_IF_IT_CHANGES")
    return lines
