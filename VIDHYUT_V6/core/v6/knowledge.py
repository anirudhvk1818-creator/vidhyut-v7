"""User-owned local notes and searchable project knowledge."""
from core.v6 import database
def save(topic, content):
    if not str(content).strip(): return "Nothing to save."
    i=database.add_note(topic or "General",content)
    database.audit("knowledge_save",f"id={i}; topic={topic}","saved")
    return f"Saved knowledge item #{i} under {topic or 'General'}."
def search(query):
    rows=database.search_notes(query)
    return "\n\n".join(f"#{r['id']} [{r['topic']}]\n{r['content'][:1200]}" for r in rows) or "No matching saved knowledge."
def delete(note_id):
    ok=database.delete_note(note_id)
    database.audit("knowledge_delete",f"id={note_id}", "deleted" if ok else "not_found")
    return "Knowledge item deleted." if ok else "Knowledge item not found."
