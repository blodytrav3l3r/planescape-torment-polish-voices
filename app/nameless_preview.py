"""Generate in-game Nameless One reply playback and optional UI patches."""


def playback_lua(entries: list[tuple[int, str]]) -> str:
    sounds: dict[int, str] = {}
    for ref, _text in sorted(entries, key=lambda item: item[0]):
        if type(ref) is not int or not 0 <= ref <= 0xFFFFFF:
            raise ValueError("Nieprawidłowy StrRef odpowiedzi.")
        sounds.setdefault(ref, f"PN{ref:06X}")
    entries_per_function = 512
    items = list(sounds.items())
    loaders = []
    for block_number, offset in enumerate(range(0, len(items), entries_per_function), start=1):
        assignments = "\n".join(
            f"  pstNamelessSounds[{ref}] = \"{resref}\""
            for ref, resref in items[offset:offset + entries_per_function]
        )
        loaders.append(
            f"do\n  local function pstLoadNamelessBlock{block_number}()\n"
            f"{assignments}\n  end\n  pstLoadNamelessBlock{block_number}()\nend"
        )
    return "local pstNamelessSounds = {}\n" + "\n".join(loaders) + """
function pstNamelessSoundForStrref(strref)
  if type(strref) == "string" then strref = tonumber(strref) end
  if type(strref) ~= "number" then return nil end
  return pstNamelessSounds[strref]
end
function pstNamelessPlayStrref(strref, manualPreview)
  if not manualPreview and not pstNamelessRepliesEnabled() then return nil end
  local sound = pstNamelessSoundForStrref(strref)
  if sound and type(Infinity_PlaySound) == "function" then
    Infinity_PlaySound(sound)
  end
  return sound
end
function pstNamelessRepliesEnabled()
  return tonumber(Infinity_GetINIValue('PST Forever', 'Nameless Replies', 1)) ~= 0
end
function pstNamelessRepliesToggleText()
  if pstNamelessRepliesEnabled() then return 'Odpowiedzi: dźwięk wł.' end
  return 'Odpowiedzi: dźwięk wył.'
end
function pstNamelessRepliesToggle()
  local enabled = not pstNamelessRepliesEnabled()
  Infinity_SetINIValue('PST Forever', 'Nameless Replies', enabled and 1 or 0)
  return pstNamelessRepliesToggleText()
end
function pstNamelessReplyClick(marker)
  if pstfDlgReplyClick then
    pstfDlgReplyClick(marker)
    if pstfDlg and pstfDlg.rows and pstfDlg.rows[marker] then
      pstNamelessPlayStrref(marker)
      return
    end
  elseif worldScreen and worldScreen.OnDialogReplyClick then
    worldScreen:OnDialogReplyClick(marker)
  else
    return
  end
  pstNamelessPlayStrref(marker)
end
function pstNamelessPreviewSound(row)
  local index = tonumber(row)
  if not index or not dialogTable or not dialogTable[index] then return nil end
  return pstNamelessSoundForStrref(dialogTable[index].marker)
end
function pstNamelessPreviewPlay(row)
  local index = tonumber(row)
  if not index or not dialogTable or not dialogTable[index] then return end
  pstNamelessPlayStrref(dialogTable[index].marker, true)
end
"""


def click_playback_patch_lines(prefix: str) -> list[str]:
    return [f"COPY ~{prefix}/M_PNCLK.lua~ ~override/M_PNCLK.lua~", *menu_patch(audio_map=True)]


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


def menu_patch(*, audio_map: bool = False, click_playback: bool = False, preview: bool = False, strref_toggle: bool = False) -> list[str]:
    # click_playback is retained as a compatibility alias for callers outside this module.
    audio_map = audio_map or click_playback
    if not (audio_map or preview or strref_toggle):
        return []
    lines = ["COPY_EXISTING ~UI.MENU~ ~override~"]
    if audio_map:
        lines.extend([
            "  REPLACE_TEXTUALLY EXACT_MATCH ~worldScreen:OnDialogReplyClick(~ ~pstNamelessReplyClick(~",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessReplyClick(~ pst_click_count",
            "  PATCH_IF (pst_click_count != 20) BEGIN PATCH_FAIL ~Nieznany uklad wywolan odpowiedzi w UI.MENU.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~function buildResponsesList()%WNL%%TAB%%TAB%if not pstNamelessSoundForStrref then Infinity_DoFile('M_PNCLK') end%WNL%%TAB%%TAB%dialogResponses = {}~ pst_loader_count",
            "  PATCH_IF (pst_loader_count != 1) BEGIN",
            "    COUNT_REGEXP_INSTANCES EXACT_MATCH ~function buildResponsesList()%WNL%%TAB%%TAB%dialogResponses = {}~ pst_base_count",
            "    PATCH_IF (pst_base_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad funkcji dialogu.~ END",
            "    REPLACE_TEXTUALLY EXACT_MATCH ~function buildResponsesList()%WNL%%TAB%%TAB%dialogResponses = {}~ ~function buildResponsesList()%WNL%%TAB%%TAB%if not pstNamelessSoundForStrref then Infinity_DoFile('M_PNCLK') end%WNL%%TAB%%TAB%dialogResponses = {}~",
            "  END",
            '  REPLACE_TEXTUALLY EXACT_MATCH ~name "worldPlayerDialogChoicesList"%WNL%%TAB%%TAB%area 226 24 580 204~ ~button%WNL%%TAB%{%WNL%%TAB%%TAB%area 306 242 145 21%WNL%%TAB%%TAB%bam%TAB%widebutt%WNL%%TAB%%TAB%text lua "pstNamelessRepliesToggleText()"%WNL%%TAB%%TAB%text style "button"%WNL%%TAB%%TAB%text point 10%WNL%%TAB%%TAB%action "pstNamelessRepliesToggle()"%WNL%%TAB%}%WNL%%TAB%name "worldPlayerDialogChoicesList"%WNL%%TAB%%TAB%area 226 24 580 204~',
            '  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessRepliesToggleText()~ pst_toggle_count',
            '  PATCH_IF (pst_toggle_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad okna odpowiedzi Bezimiennego; pominieto przelacznik audio.~ END',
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
\t\t\t\tarea 0 0 24 24
\t\t\t\tbam "widebutt"
\t\t\t\ttext ">"
\t\t\t\ttext style "button"
\t\t\t\ttext point 9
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
            "  PATCH_IF (pst_click_count != 20) BEGIN PATCH_FAIL ~Brak obslugi klikniec odpowiedzi Bezimiennego; pominieto glosniczki.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~Infinity_DoFile('M_PNCLK')~ pst_loader_count",
            '  PATCH_IF (pst_loader_count != 1) BEGIN PATCH_FAIL ~Brak mapy audio Bezimiennego w UI.MENU; pominieto glosniczki.~ END',
        ])
    if strref_toggle:
        lines.extend([
            '  COUNT_REGEXP_INSTANCES EXACT_MATCH ~name "worldPlayerDialogChoicesList"~ pst_response_list_count',
            '  PATCH_IF (pst_response_list_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad listy odpowiedzi w UI.MENU.~ END',
        ])
        anchor = "\tlabel\n\t{\n\t\tarea 708 244 42 44"
        replacement = """\tbutton
\t{
\t\tarea 226 242 70 21
\t\tbam\t\twidebutt
\t\ttext "STRREF +"
\t\ttext style "button"
\t\ttext point 11
\t\taction "C:StrrefOn(); SetPrivateProfileString('Program Options','Strref On',1); Infinity_GetListHeight('worldPlayerDialogChoicesList')"
\t}
\tbutton
\t{
\t\tarea 226 265 70 21
\t\tbam\t\twidebutt
\t\ttext "STRREF -"
\t\ttext style "button"
\t\ttext point 11
\t\taction "C:StrrefOff(); SetPrivateProfileString('Program Options','Strref On',0); Infinity_GetListHeight('worldPlayerDialogChoicesList')"
\t}
\tlabel
\t{
\t\tarea 708 244 42 44"""
        for newline in ("%WNL%", "%LNL%"):
            before = anchor.replace("\n", newline).replace("\t", "%TAB%")
            after = replacement.replace("\n", newline).replace("\t", "%TAB%")
            lines.append(f"  REPLACE_TEXTUALLY EXACT_MATCH ~{before}~ ~{after}~")
        lines.extend([
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~area 226 242 70 21~ pst_strref_on_count",
            "  PATCH_IF (pst_strref_on_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad okna dialogu w UI.MENU.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~C:StrrefOn(); SetPrivateProfileString('Program Options','Strref On',1); Infinity_GetListHeight('worldPlayerDialogChoicesList')~ pst_strref_on_count",
            "  PATCH_IF (pst_strref_on_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad przycisku STRREF w UI.MENU.~ END",
            "  COUNT_REGEXP_INSTANCES EXACT_MATCH ~C:StrrefOff(); SetPrivateProfileString('Program Options','Strref On',0); Infinity_GetListHeight('worldPlayerDialogChoicesList')~ pst_strref_off_count",
            "  PATCH_IF (pst_strref_off_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad przycisku STRREF w UI.MENU.~ END",
        ])
    lines.append("  BUT_ONLY_IF_IT_CHANGES")
    return lines
