from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from delivery.attachment_text import attachment_tables, attachment_text
from delivery.claim_kinds import AttachmentText, Sources
from host import script_host
from host.task_context import TaskContext
from schemas.known_values import COMPANY_INFO_TOOL, COMPANY_PROFILE_FILE, DEFAULT_PROFILE_LANGUAGE, company_profile, company_profiles


RECORD_ANSWER_LIMIT = 4000
COMPANY_FILE_FIELDS = ("logoImage", "sealImage", "logoPath", "stampPath", "updatedAt", "language")


@dataclass(frozen=True)
class EditedFile:
    name: str
    text: str = ""
    attachment_path: str = ""


def claim_sources(context: TaskContext, known: dict, edited: EditedFile | None) -> Sources | None:
    edited_path = edited.attachment_path if edited else ""
    attached = [AttachmentText(attachment.name, attachment_text(attachment), attachment_tables(attachment), bool(edited_path) and attachment.path == edited_path) for attachment in context.attachments]
    if not all(attachment.text.strip() for attachment in attached):
        return None
    earlier = [AttachmentText(edited.name, edited.text, is_edited=True)] if edited and edited.text else []
    sources = Sources(request=context.request, attachments=(*attached, *earlier), runtime_facts=runtime_facts(context, known))
    return sources if sources.are_shown_whole else None


def runtime_facts(context: TaskContext, known: dict) -> dict:
    answered = [{"tool": record.tool, "result": bounded_result(record.result)} for record in context.records if record.result is not None]
    facts = {"today": context.today.isoformat() if context.today else "", "requester": {"name": context.requester_name, "email": context.requester_email}}
    found = {"company": company_facts(context), "known": known, "recordAnswers": answered}
    return facts | {name: value for name, value in found.items() if value}


def company_facts(context: TaskContext) -> dict:
    paths = company_profile_paths(context) or company_profile_paths_read_now()
    profiles = {language: stated_values(company_profile(path)) for language, path in paths.items()}
    return {language: profile for language, profile in profiles.items() if profile}


def company_profile_paths(context: TaskContext) -> dict:
    return {language: path for language, path in company_profiles(context).items() if path}


def company_profile_paths_read_now() -> dict:
    try:
        answer = script_host.call_tool(COMPANY_INFO_TOOL, {})
    except (script_host.HostFailure, script_host.HostUnavailable):
        return {}
    files = answer.get("files") if isinstance(answer, dict) else None
    paths = [str(file.get("path")) for file in files or () if isinstance(file, dict) and Path(str(file.get("path") or "")).name == COMPANY_PROFILE_FILE]
    return {DEFAULT_PROFILE_LANGUAGE: paths[0]} if paths else {}


def stated_values(profile: dict) -> dict:
    return {name: value.strip() for name, value in profile.items() if isinstance(value, str) and value.strip() and name not in COMPANY_FILE_FIELDS}


def bounded_result(result: object) -> object:
    encoded = json.dumps(result, ensure_ascii=False)
    return result if len(encoded) <= RECORD_ANSWER_LIMIT else encoded[:RECORD_ANSWER_LIMIT]
