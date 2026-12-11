"""The pronunciation dictionary API (stage 5a)."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.services.dictionary_service import (
    DictionaryService,
    EntryInput,
    parse_import,
    table_entries,
)
from app.sources import google_source
from app.sources.csv_source import SourceReadError

router = APIRouter(prefix="/api/v1")
App = Annotated[Container, Depends(get_container)]


def _service(c: App) -> DictionaryService:
    return DictionaryService(c.db)


Service = Annotated[DictionaryService, Depends(_service)]


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)


class OrderedIds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str]


class ProjectChoices(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_ids: list[str]
    use_for_new_projects: bool


class ApplyText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=500)


class ImportSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["csv", "json", "google"]
    content: str = Field(default="", max_length=10_000_000)
    locator: str = Field(default="", max_length=2048)
    tab_name: str = Field(default="", max_length=256)


class ConfirmImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entries: list[EntryInput]
    token: str = Field(min_length=64, max_length=64)


@router.get("/dictionaries")
def catalog(service: Service) -> dict[str, Any]:
    return service.catalog()


@router.post("/dictionaries")
def create(body: Name, service: Service) -> dict[str, str]:
    return service.create(body.name)


@router.put("/dictionaries/order")
def reorder(body: OrderedIds, service: Service) -> None:
    service.reorder(body.ids)


@router.patch("/dictionaries/{dictionary_id}")
def rename(dictionary_id: str, body: Name, service: Service) -> None:
    service.rename(dictionary_id, body.name)


@router.delete("/dictionaries/{dictionary_id}")
def delete(dictionary_id: str, service: Service) -> None:
    service.delete(dictionary_id)


@router.get("/dictionaries/{dictionary_id}/entries")
def entries(dictionary_id: str, service: Service) -> list[dict[str, Any]]:
    return service.entries(dictionary_id)


@router.post("/dictionaries/{dictionary_id}/entries")
def add_entry(dictionary_id: str, body: EntryInput, service: Service) -> dict[str, Any]:
    return service.edit(dictionary_id, None, body)


@router.put("/dictionaries/{dictionary_id}/entries/order")
def reorder_entries(dictionary_id: str, body: OrderedIds, service: Service) -> None:
    service.reorder(body.ids, dictionary_id)


@router.put("/dictionaries/{dictionary_id}/entries/{entry_id}")
def edit_entry(dictionary_id: str, entry_id: str, body: EntryInput, service: Service) -> dict[str, Any]:
    return service.edit(dictionary_id, entry_id, body)


@router.delete("/dictionaries/{dictionary_id}/entries/{entry_id}")
def delete_entry(dictionary_id: str, entry_id: str, service: Service) -> dict[str, Any]:
    return service.edit(dictionary_id, entry_id, None)


class Transfer(BaseModel):
    """S-8: move or copy an entry to another dictionary. ``apply: false`` only looks (conflict and lines affected)."""

    model_config = ConfigDict(extra="forbid")
    target_id: str
    mode: Literal["move", "copy"]
    overwrite: bool = False
    apply: bool = False


@router.post("/dictionaries/{dictionary_id}/entries/{entry_id}/transfer")
def transfer_entry(dictionary_id: str, entry_id: str, body: Transfer, service: Service) -> dict[str, Any]:
    return service.transfer(
        dictionary_id, entry_id, body.target_id, copy=body.mode == "copy", overwrite=body.overwrite, apply=body.apply,
    )


@router.post("/dictionaries/{dictionary_id}/impact")
def impact(dictionary_id: str, service: Service, entry_id: str) -> dict[str, Any]:
    return service.impact(dictionary_id, entry_id)


@router.post("/dictionaries/{dictionary_id}/apply-text")
def apply_text(dictionary_id: str, body: ApplyText, service: Service) -> dict[str, Any]:
    return service.apply_text(dictionary_id, body.text)


@router.put("/dictionaries/{dictionary_id}/projects")
def set_projects(dictionary_id: str, body: ProjectChoices, service: Service) -> None:
    service.dictionary_choices(dictionary_id, body.project_ids, body.use_for_new_projects)


@router.get("/projects/{project_id}/dictionaries")
def project_choices(project_id: str, service: Service) -> list[str]:
    return service.project_choices(project_id)


@router.put("/projects/{project_id}/dictionaries")
def set_project_choices(project_id: str, body: OrderedIds, service: Service) -> list[str]:
    return service.project_choices(project_id, body.ids)


@router.get("/dictionaries/{dictionary_id}/export")
def export(dictionary_id: str, format: Literal["csv", "json"], service: Service) -> dict[str, str]:
    return {"content": service.export(dictionary_id, format)}


@router.post("/dictionaries/{dictionary_id}/import/preview")
def import_preview(dictionary_id: str, body: ImportSource, service: Service, c: App) -> dict[str, Any]:
    if body.format == "google":
        try:
            spreadsheet_id, _ = google_source.parse_spreadsheet(body.locator)
            if not body.tab_name.strip():
                raise AppError("dictionary_invalid", status=422)
            table = google_source.read(c.sync.google(), spreadsheet_id, body.tab_name)
        except SourceReadError as exc:
            raise AppError(exc.code, status=422, params=exc.params) from exc
        values = table_entries(table.header, ([cell.value for cell in row.cells] for row in table.rows))
    else:
        values = parse_import(body.format, body.content)
    return service.import_entries(dictionary_id, values)


@router.post("/dictionaries/{dictionary_id}/import/apply")
def import_apply(dictionary_id: str, body: ConfirmImport, service: Service) -> dict[str, Any]:
    return service.import_entries(dictionary_id, body.entries, body.token)
