#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from core.office_arguments import route_arguments
from core.office_result import WRONG_OUTPUT_FORMAT, OfficeFailure, Result, read_json_file, run_command
from paperwork.jurisdictions import find_jurisdiction
from schemas.blank_paths import blanked, replaced_values, replacement_map, withdrawn_marked
from schemas.claims import written_claims
from schemas.given_values import blank_fields, empty_optional_fields, normalized_values, validated_values
from schemas.known_values import load_runtime_context
from schemas.resolution import Instance, compute_derived, known_snapshot, resolved_known
from schemas.schema_document import DocumentSchema, load_schema
from core.source_snapshot import read_source, write_source


OUTPUTS_BY_KIND = {"form": (".pdf",), "document": (".docx", ".pdf", ".html"), "docx-form": (".docx",), "xlsx-form": (".xlsx",)}


def main() -> Result:
    arguments = route_arguments("merge", "schema")
    schema = load_schema(arguments.template)
    document = read_json_file(arguments.values)
    written = given_values_of(schema, document)
    values = validated_values(schema, blanked(written, arguments.blank, replaced_values(written, replacement_map(arguments.replace or []))))
    output_path = Path(arguments.output).expanduser()
    require_output_kind(schema, output_path)
    instance = schema_instance(schema, values, output_path)
    instance.withdrawn = frozenset(path for path in arguments.blank or () if path in written)
    issues, drawn_blanks, look = render(instance, output_path, Path(arguments.look) if arguments.look else None)
    blanks = given_blanks(schema, values) + drawn_blanks + unknown_known_values(instance)
    blanks = withdrawn_marked(blanks, written_claims(schema, written), arguments.blank, held_blanks(schema, document))
    source_path = write_source(output_path, schema_source(instance, blanks))
    details = {"blanks": blanks, "emptyOptional": empty_optional_fields(schema.fields, values), "source": str(source_path)} | look
    return Result(summary=summary(schema, output_path, blanks), output_path=str(output_path), issues=tuple(issues), details=details)


def is_snapshot_of(schema: DocumentSchema, document: object) -> bool:
    return isinstance(document, dict) and document.get("schema") == schema.name and isinstance(document.get("given"), dict)


def given_values_of(schema: DocumentSchema, document: object) -> object:
    return document["given"] if is_snapshot_of(schema, document) else document


def held_blanks(schema: DocumentSchema, document: object) -> list[dict]:
    if not is_snapshot_of(schema, document) or not isinstance(document.get("blanks"), list):
        return []
    return [blank for blank in document["blanks"] if isinstance(blank, dict)]


def require_output_kind(schema: DocumentSchema, output_path: Path) -> None:
    accepted = OUTPUTS_BY_KIND.get(schema.kind, (".pdf",))
    if output_path.suffix.lower() not in accepted:
        raise OfficeFailure(WRONG_OUTPUT_FORMAT.issue(f"{schema.name} writes {', '.join(accepted)}, not {output_path.suffix or 'a file without an extension'}", str(output_path), f"name the output {output_path.stem}{accepted[0]}"))


def schema_instance(schema: DocumentSchema, values: dict, output_path: Path) -> Instance:
    language = values.get("language") if schema.field("language") and values.get("language") else schema.language
    jurisdiction = find_jurisdiction(schema.jurisdiction) if schema.jurisdiction else None
    known = resolved_known(schema, load_runtime_context(), language, previous_snapshot(output_path, schema))
    instance = Instance(schema, normalized_values(schema.fields, values), known, language, rounded_by(jurisdiction), words_by(jurisdiction))
    instance.original = values
    compute_derived(instance)
    return instance


def rounded_by(jurisdiction):
    return jurisdiction.money.rounded if jurisdiction else (lambda value: value)


def words_by(jurisdiction):
    if jurisdiction is None or jurisdiction.amount_in_words is None:
        return lambda value: f"{value:,}"
    return lambda value: jurisdiction.amount_in_words.line(int(value))


def previous_snapshot(output_path: Path, schema: DocumentSchema) -> dict:
    source = read_source(output_path)
    return source.get("known") or {} if source.get("schema") == schema.name else {}


def schema_source(instance: Instance, blanks: list[dict]) -> dict:
    return {"schema": instance.schema.name, "given": instance.original, "known": known_snapshot(instance), "blanks": blanks,
            "claims": written_claims(instance.schema, instance.original)}


def render(instance: Instance, output_path: Path, look: Path | None) -> tuple[list, list, dict]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if instance.schema.kind == "form":
        return render_form(instance, output_path), [], {}
    if instance.schema.kind == "docx-form":
        from schemas.fill_company_form import fill_docx_form
        return fill_docx_form(instance, output_path), [], {}
    if instance.schema.kind == "xlsx-form":
        from schemas.fill_company_form import fill_xlsx_form
        return fill_xlsx_form(instance, output_path), [], {}
    return render_document(instance, output_path, look)


def render_form(instance: Instance, output_path: Path) -> list:
    from paperwork.paperwork_pdf import render_paperwork_pdf
    from paperwork.render_paperwork import load_document
    from schemas.form_layout import paperwork_document

    document = paperwork_document(instance)
    profile = document.pop("profile")
    document = load_document(document) | {"profile": profile}
    return list(render_paperwork_pdf(document, find_jurisdiction(instance.schema.jurisdiction), output_path))


def render_document(instance: Instance, output_path: Path, look: Path | None) -> tuple[list, list, dict]:
    from doc.blocks.composition import composed
    from doc.blocks.fences import require_valid_fences
    from doc.blocks.markdown import parse_markdown
    from doc.document_look import LookChoice
    from doc.export_document import export_document
    from schemas.document_layout import MarkdownDocument

    markdown = MarkdownDocument(instance).render()
    blocks = parse_markdown(markdown.text())
    require_valid_fences(blocks, output_path.name)
    issues, details = export_document(composed(blocks), output_path, output_path.parent, LookChoice(look))
    return issues, markdown.blanks, details


def given_blanks(schema: DocumentSchema, values: dict) -> list[dict]:
    if schema.kind != "document":
        return blank_fields(schema.fields, values)
    return blank_fields(tuple(field for field in schema.fields if field.type != "list"), values)


def unknown_known_values(instance: Instance) -> list[dict]:
    return [{"field": name, "label": f"{name} ({provider})"} for name, provider in instance.schema.known.items() if instance.known.get(name) in (None, "", {})]


def summary(schema: DocumentSchema, output_path: Path, blanks: list[dict]) -> str:
    if not blanks:
        return f"filled {schema.name} into {output_path}; no blank fields"
    labels = ", ".join(blank["label"] for blank in blanks)
    return f"filled {schema.name} into {output_path}; {len(blanks)} blank fields for the person to fill by hand or send: {labels}"


if __name__ == "__main__":
    raise SystemExit(run_command(main))
