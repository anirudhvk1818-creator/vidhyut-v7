import base64
from email.mime.text import MIMEText

from core.approvals import DENIED, request_approval
from core.tooling import safe, safe_once
from services import google_accounts as ga
from services.email_link_sanitizer import sanitize_email_body


def _body_text(payload) -> str:
    if payload.get("mimeType", "").startswith("text/plain") and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", "ignore")
    for part in payload.get("parts", []) or []:
        t = _body_text(part)
        if t:
            return t
    return ""


@safe
def gmail_list_emails(account: str = "", query: str = "in:inbox", max_results: int = 5) -> str:
    """List emails from a Gmail account. query uses Gmail search syntax (e.g. 'is:unread', 'from:boss@x.com').
    account = exact alias of the Google account (empty = active account)."""
    s, alias = ga.build("gmail", "v1", account)
    res = s.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
    rows = []
    for m in res.get("messages", []):
        d = s.users().messages().get(userId="me", id=m["id"], format="metadata",
                                     metadataHeaders=["From", "Subject", "Date"]).execute()
        h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
        rows.append(f"id={m['id']} | From: {h.get('From')} | Subject: {h.get('Subject')} | {h.get('Date')} | {d.get('snippet', '')[:160]}")
    return f"[{alias}]\n" + ("\n".join(rows) or "No emails found.")


@safe
def gmail_read_email(message_id: str, account: str = "") -> str:
    """Read the full text of one Gmail message by id (from gmail_list_emails)."""
    s, alias = ga.build("gmail", "v1", account)
    d = s.users().messages().get(userId="me", id=message_id, format="full").execute()
    h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
    body = _body_text(d["payload"]) or d.get("snippet", "")
    return f"From: {h.get('From')}\nSubject: {h.get('Subject')}\nDate: {h.get('Date')}\n\n{body[:6000]}"


@safe_once
def gmail_send_email(to: str, subject: str, body: str, account: str = "") -> str:
    """Send an email from a Gmail account. The user must approve in a pop-up first."""
    s, alias = ga.build("gmail", "v1", account)
    email = ga.list_accounts()[alias]["email"]
    # Normalize LLM-generated links before the user sees the approval dialog.
    clean_body = sanitize_email_body(body)
    r = request_approval("SEND EMAIL (Gmail)",
                         {"From": f"{alias} <{email}>", "To": to, "Subject": subject, "Body": clean_body},
                         editable=["To", "Subject", "Body"])
    if r is None:
        return DENIED
    # Re-validate after the approval dialog too, in case the body was edited there.
    final_body = sanitize_email_body(r["Body"])
    msg = MIMEText(final_body, "plain", "utf-8")
    msg["to"], msg["subject"] = r["To"], r["Subject"]
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    s.users().messages().send(userId="me", body={"raw": raw}).execute()
    return f"Email sent from {email} to {r['To']}."


def _search_ids(svc, query: str, limit: int):
    ids, token = [], None
    while len(ids) < limit:
        res = svc.users().messages().list(userId="me", q=query, maxResults=min(100, limit - len(ids)),
                                          pageToken=token).execute()
        ids += [m["id"] for m in res.get("messages", [])]
        token = res.get("nextPageToken")
        if not token:
            break
    return ids[:limit]


def _batch_modify(svc, ids, add=None, remove=None):
    for i in range(0, len(ids), 500):
        svc.users().messages().batchModify(userId="me", body={
            "ids": ids[i:i + 500], "addLabelIds": add or [], "removeLabelIds": remove or []}).execute()


@safe
def gmail_mark_as_read(query: str = "is:unread", max_messages: int = 100, account: str = "",
                       message_ids: str = "") -> str:
    """Mark Gmail emails as read. Use Gmail search syntax in query (e.g. 'is:unread', 'from:amazon', 'category:promotions'),
    or pass specific comma-separated message_ids. max_messages up to 500."""
    s, alias = ga.build("gmail", "v1", account)
    ids = [x.strip() for x in message_ids.split(",") if x.strip()] or _search_ids(s, query, min(max_messages, 500))
    if not ids:
        return f"[{alias}] No matching emails."
    _batch_modify(s, ids, remove=["UNREAD"])
    return f"Marked {len(ids)} emails as read on [{alias}]."


@safe_once
def gmail_delete_emails(query: str = "", max_messages: int = 50, account: str = "", message_ids: str = "") -> str:
    """Delete Gmail emails (moved to Trash, restorable for 30 days). Use Gmail search syntax in query
    (e.g. 'from:spam@x.com', 'category:promotions older_than:30d') or pass comma-separated message_ids.
    User approval required. Never call with an empty query and no ids."""
    s, alias = ga.build("gmail", "v1", account)
    ids = [x.strip() for x in message_ids.split(",") if x.strip()]
    if not ids:
        if not query.strip():
            return "Refused: tell me which emails to delete (a search query or message ids)."
        ids = _search_ids(s, query, min(max_messages, 200))
    if not ids:
        return f"[{alias}] No matching emails."
    sample = []
    for mid in ids[:8]:
        try:
            d = s.users().messages().get(userId="me", id=mid, format="metadata",
                                         metadataHeaders=["From", "Subject"]).execute()
            h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
            sample.append(f"• {h.get('Subject', '(no subject)')[:60]}  —  {h.get('From', '')[:40]}")
        except Exception:
            pass
    r = request_approval("DELETE EMAILS (move to Trash)",
                         {"Account": alias, "Search": query or "specific emails", "How many": str(len(ids)),
                          "Examples": "\n".join(sample)},
                         note="Emails go to Gmail's Trash and can be restored for 30 days.")
    if r is None:
        return DENIED
    _batch_modify(s, ids, add=["TRASH"], remove=["INBOX"])
    return f"Moved {len(ids)} emails to Trash on [{alias}]."
