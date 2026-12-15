"""Generate the optional PST:EE dialogue preview component."""

def menu_patch_lines(prefix: str, refs: list[int]) -> list[str]:
    if any(type(ref) is not int or not 0 <= ref <= 0xFFFFFF for ref in refs):
        raise ValueError("Nieprawidłowy StrRef podglądu.")
    if not refs:
        return []
    return [
        "BEGIN ~Glosniczki odpowiedzi Bezimiennego (eksperymentalne)~",
        "REQUIRE_COMPONENT ~setup-PST_PL_Voices.tp2~ 4 ~Najpierw zainstaluj odpowiedzi Bezimiennego.~",
        f"COPY ~{prefix}/M_PNPRV.lua~ ~override/M_PNPRV.lua~",
        *menu_patch(),
    ]


def preview_lua(refs: list[int]) -> str:
    entries = "\n".join(f"  [{ref}] = 'PN{ref:06X}'," for ref in sorted(set(refs)))
    return """local sounds = {
""" + entries + """
}
local lookup = nil
local function normalize(value)
  if type(value) ~= 'string' then return '' end
  value = value:gsub('%^0[xX]%x%x%x%x%x%x%x%x', ''):gsub('%^%-', '')
  value = value:gsub('^%s*%d+[%.)]%s*', ''):gsub('%s+', ' ')
  return (value:gsub('^%s+', ''):gsub('%s+$', ''))
end
local function buildLookup()
  local result = {}
  for ref, sound in pairs(sounds) do
    local key = normalize(Infinity_FetchString(ref))
    if key ~= '' then
      if result[key] ~= nil then result[key] = false else result[key] = sound end
    end
  end
  return result
end
function pstNamelessPreviewSound(row)
  if not dialogTable or not dialogTable[row] or not dialogTable[row].marker then return nil end
  if not lookup then lookup = buildLookup() end
  return lookup[normalize(dialogTable[row].text)] or nil
end
function pstNamelessPreviewPlay(row)
  local sound = pstNamelessPreviewSound(row)
  if sound then Infinity_PlaySound(sound) end
end
"""


def menu_patch() -> list[str]:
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
\t\t\t\taction "pstNamelessPreviewPlay(mouseoverRow)"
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
    lines = ["COPY_EXISTING ~UI.MENU~ ~override~"]
    # Include the list name so the separate cheat dialog is left untouched.
    for newline in ("%WNL%", "%LNL%"):
        before = (old + anchor).replace("\n", newline).replace("\t", "%TAB%")
        after = (new + anchor).replace("\n", newline).replace("\t", "%TAB%")
        lines.append(f"  REPLACE_TEXTUALLY EXACT_MATCH ~{before}~ ~{after}~")
    lines.extend([
        '  COUNT_REGEXP_INSTANCES EXACT_MATCH ~pstNamelessPreviewPlay(mouseoverRow)~ pst_preview_count',
        '  PATCH_IF (pst_preview_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad UI.MENU; pominieto glosniczki.~ END',
        '  COUNT_REGEXP_INSTANCES EXACT_MATCH ~function buildResponsesList()~ pst_loader_count',
        '  PATCH_IF (pst_loader_count != 1) BEGIN PATCH_FAIL ~Nieznany uklad funkcji dialogu.~ END',
        '  REPLACE_TEXTUALLY EXACT_MATCH ~function buildResponsesList()~ ~if not pstNamelessPreviewSound then Infinity_DoFile(\'M_PNPRV\') end',
        '  function buildResponsesList()~',
        '  BUT_ONLY_IF_IT_CHANGES',
    ])
    return lines
