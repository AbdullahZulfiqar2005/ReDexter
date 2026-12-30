"""Validate the edit envelope before either Colab or the compiler consumes it."""

EDIT_FIELDS = {
    "replace_lines": ("path", "new_code"),
    "edit_file": ("path", "old_snippet", "new_snippet"),
    "replace_method": ("path", "method_name", "new_method_code"),
}


def edit_error(call):
    if not isinstance(call, dict) or not isinstance(call.get("tool"), str):
        return "Expected one JSON object with a tool name."
    tool = call["tool"]
    if tool == "batch_edit":
        edits = call.get("edits")
        if not isinstance(edits, list) or not 2 <= len(edits) <= 12:
            return "batch_edit needs 2 to 12 edits."
        for index, sub in enumerate(edits):
            if not isinstance(sub, dict) or sub.get("tool") != "edit_file":
                return "batch_edit accepts only edit_file calls."
            error = edit_error(sub)
            if error:
                return f"Edit {index + 1}: {error}"
        return ""
    if tool not in EDIT_FIELDS:
        return ""
    if "new_text" in call:
        return f"Unsupported new_text. Use {EDIT_FIELDS[tool][-1]}."
    for field in EDIT_FIELDS[tool]:
        if not isinstance(call.get(field), str) or not call[field].strip():
            return f"{tool} requires nonempty {field}."
    if tool == "replace_lines":
        if any(type(call.get(k)) is not int for k in ("start_line", "end_line")):
            return "replace_lines requires integer start_line and end_line."
        if not 1 <= call["start_line"] <= call["end_line"]:
            return "Invalid line range."
    return ""
