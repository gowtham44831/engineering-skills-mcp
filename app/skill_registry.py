"""YAML-driven skill registry.

The registry file and every SKILL.md are read from disk on each call, so edits are
visible on the next request without restarting the server. Skill Markdown is treated
as untrusted text: it is returned verbatim and never interpreted or executed.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.models import (
    AdminSkillList,
    RegistryDocument,
    SearchMatch,
    SearchResults,
    SelectedSkill,
    SelectionResults,
    SkillContent,
    SkillDefinition,
    SkillInput,
    SkillList,
    SkillMetadata,
    SkillSummary,
    TaskTypeList,
)

_REGISTRY_HEADER = (
    "# Skill registry. Edits take effect on the next request; no restart needed.\n"
    "# Each key is the skill ID (lowercase letters, digits, hyphens). `path` is relative to this directory.\n"
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Field weights for deterministic keyword scoring.
_WEIGHT_ID = 4
_WEIGHT_TAG = 5
_WEIGHT_NAME = 3
_WEIGHT_TASK_TYPE = 2
_WEIGHT_DESCRIPTION = 1
_WEIGHT_TASK_TYPE_SELECTION = 10


class SkillRegistryError(Exception):
    """Base class for registry errors."""


class RegistryConfigError(SkillRegistryError):
    """The registry file is missing, unreadable, malformed, or fails validation."""


class SkillNotFoundError(SkillRegistryError):
    """No skill with the requested ID exists."""


class SkillDisabledError(SkillRegistryError):
    """The skill exists but is disabled."""


class SkillFileError(SkillRegistryError):
    """The skill's Markdown file is missing, unsafe, or unreadable."""


class SkillExistsError(SkillRegistryError):
    """A skill with the requested ID already exists."""


class SkillValidationError(SkillRegistryError):
    """The skill input failed validation before being written to disk."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of silently overwriting them."""


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> Any:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "<root>"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


class SkillRegistry:
    """Reads skill definitions and content from a skills directory."""

    def __init__(
        self, skills_dir: Path, registry_file: str = "registry.yaml", max_file_bytes: int = 1_048_576
    ):
        self._root = Path(skills_dir).expanduser().resolve()
        self._registry_file = registry_file
        self._max_file_bytes = max_file_bytes
        self._write_lock = threading.Lock()

    @property
    def root(self) -> Path:
        return self._root

    # ------------------------------------------------------------------ loading

    def _safe_path(self, relative: str) -> Path:
        """Resolve a path inside the skills root, following symlinks, and reject escapes."""
        candidate = (self._root / relative).resolve()
        if not candidate.is_relative_to(self._root):
            raise SkillFileError(f"path {relative!r} resolves outside the skills directory")
        return candidate

    def _atomic_write(self, path: Path, text: str) -> None:
        """Write `text` to `path` atomically (temp file + rename) so readers never see partial content."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp_name, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp_name)
            raise

    def _read_text(self, relative: str, kind: str) -> str:
        path = self._safe_path(relative)
        if not path.is_file():
            raise FileNotFoundError(f"{kind} file not found: {relative}")
        if path.stat().st_size > self._max_file_bytes:
            raise SkillFileError(f"{kind} file {relative!r} exceeds {self._max_file_bytes} bytes")
        return path.read_text(encoding="utf-8")

    def load(self) -> dict[str, SkillDefinition]:
        """Load and validate the registry (including disabled skills)."""
        try:
            raw_text = self._read_text(self._registry_file, "registry")
        except FileNotFoundError as exc:
            raise RegistryConfigError(str(exc)) from exc
        except SkillFileError as exc:
            raise RegistryConfigError(str(exc)) from exc
        except (OSError, UnicodeDecodeError) as exc:
            raise RegistryConfigError(f"cannot read registry file: {exc}") from exc

        try:
            data = yaml.load(raw_text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
        except yaml.YAMLError as exc:
            raise RegistryConfigError(f"invalid YAML in {self._registry_file}: {exc}") from exc

        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise RegistryConfigError(f"{self._registry_file} must contain a mapping with a 'skills' key")

        try:
            document = RegistryDocument.model_validate(data)
        except ValidationError as exc:
            raise RegistryConfigError(
                f"invalid registry {self._registry_file}: {_format_validation_error(exc)}"
            ) from exc
        return dict(document.skills)

    def _enabled(self) -> dict[str, SkillDefinition]:
        return {sid: skill for sid, skill in self.load().items() if skill.enabled}

    def _require_enabled(self, skill_id: str) -> SkillDefinition:
        skills = self.load()
        skill = skills.get(skill_id)
        if skill is None:
            raise SkillNotFoundError(f"skill {skill_id!r} not found")
        if not skill.enabled:
            raise SkillDisabledError(f"skill {skill_id!r} is disabled")
        return skill

    # --------------------------------------------------------------- converters

    @staticmethod
    def _summary(skill_id: str, skill: SkillDefinition) -> SkillSummary:
        return SkillSummary(
            id=skill_id,
            name=skill.name,
            description=skill.description,
            version=skill.version,
            tags=list(skill.tags),
        )

    @staticmethod
    def _metadata(skill_id: str, skill: SkillDefinition) -> SkillMetadata:
        return SkillMetadata(
            id=skill_id,
            name=skill.name,
            description=skill.description,
            version=skill.version,
            tags=list(skill.tags),
            task_types=list(skill.task_types),
            path=skill.path,
            enabled=skill.enabled,
        )

    # -------------------------------------------------------------- public API

    def list_skills(self, tags: list[str] | None = None, task_type: str | None = None) -> SkillList:
        """List enabled skills, optionally filtered to those having all `tags` and the `task_type`."""
        wanted_tags = {t.strip().lower() for t in tags or [] if t.strip()}
        wanted_task = task_type.strip().lower() if task_type and task_type.strip() else None
        items = []
        for sid, skill in sorted(self._enabled().items()):
            if wanted_tags and not wanted_tags.issubset(skill.tags):
                continue
            if wanted_task and wanted_task not in skill.task_types:
                continue
            items.append(self._summary(sid, skill))
        return SkillList(skills=items, count=len(items))

    def get_metadata(self, skill_id: str) -> SkillMetadata:
        return self._metadata(skill_id, self._require_enabled(skill_id))

    def get_skill(self, skill_id: str) -> SkillContent:
        skill = self._require_enabled(skill_id)
        try:
            content = self._read_text(skill.path, "skill")
        except FileNotFoundError as exc:
            raise SkillFileError(f"skill {skill_id!r}: {exc}") from exc
        except SkillFileError as exc:
            raise SkillFileError(f"skill {skill_id!r}: {exc}") from exc
        except (OSError, UnicodeDecodeError) as exc:
            raise SkillFileError(f"skill {skill_id!r}: cannot read {skill.path}: {exc}") from exc
        return SkillContent(**self._metadata(skill_id, skill).model_dump(), content=content)

    # ----------------------------------------------------------------- admin

    def list_all(self) -> AdminSkillList:
        """List every skill, including disabled ones."""
        skills = self.load()
        items = [self._metadata(sid, skill) for sid, skill in sorted(skills.items())]
        return AdminSkillList(skills=items, count=len(items))

    def get_any(self, skill_id: str) -> SkillContent:
        """Return metadata and content for a skill regardless of its enabled state."""
        skill = self.load().get(skill_id)
        if skill is None:
            raise SkillNotFoundError(f"skill {skill_id!r} not found")
        try:
            content = self._read_text(skill.path, "skill")
        except FileNotFoundError as exc:
            raise SkillFileError(f"skill {skill_id!r}: {exc}") from exc
        except SkillFileError as exc:
            raise SkillFileError(f"skill {skill_id!r}: {exc}") from exc
        except (OSError, UnicodeDecodeError) as exc:
            raise SkillFileError(f"skill {skill_id!r}: cannot read {skill.path}: {exc}") from exc
        return SkillContent(**self._metadata(skill_id, skill).model_dump(), content=content)

    def _validate_content_size(self, content: str) -> None:
        if len(content.encode("utf-8")) > self._max_file_bytes:
            raise SkillValidationError(f"skill content exceeds {self._max_file_bytes} bytes")

    @staticmethod
    def _build_definition(data: SkillInput, path: str) -> SkillDefinition:
        try:
            return SkillDefinition(
                name=data.name,
                description=data.description,
                version=data.version,
                enabled=data.enabled,
                tags=list(data.tags),
                task_types=list(data.task_types),
                path=path,
            )
        except ValidationError as exc:
            raise SkillValidationError(_format_validation_error(exc)) from exc

    def _write_registry(self, skills: dict[str, SkillDefinition]) -> None:
        document = {sid: skill.model_dump() for sid, skill in sorted(skills.items())}
        body = yaml.safe_dump({"skills": document}, sort_keys=False, default_flow_style=False)
        self._atomic_write(self._safe_path(self._registry_file), _REGISTRY_HEADER + "\n" + body)

    def create_skill(self, skill_id: str, data: SkillInput) -> SkillMetadata:
        """Create a new skill. Raises SkillExistsError if the ID is already taken."""
        self._validate_content_size(data.content)
        with self._write_lock:
            skills = self.load()
            if skill_id in skills:
                raise SkillExistsError(f"skill {skill_id!r} already exists")
            relative_path = f"{skill_id}/SKILL.md"
            definition = self._build_definition(data, relative_path)
            self._atomic_write(self._safe_path(relative_path), data.content)
            skills[skill_id] = definition
            self._write_registry(skills)
        return self._metadata(skill_id, definition)

    def update_skill(self, skill_id: str, data: SkillInput) -> SkillMetadata:
        """Replace an existing skill's metadata and content."""
        self._validate_content_size(data.content)
        with self._write_lock:
            skills = self.load()
            if skill_id not in skills:
                raise SkillNotFoundError(f"skill {skill_id!r} not found")
            relative_path = skills[skill_id].path
            definition = self._build_definition(data, relative_path)
            self._atomic_write(self._safe_path(relative_path), data.content)
            skills[skill_id] = definition
            self._write_registry(skills)
        return self._metadata(skill_id, definition)

    def delete_skill(self, skill_id: str) -> None:
        """Remove a skill's registry entry and its SKILL.md file."""
        with self._write_lock:
            skills = self.load()
            if skill_id not in skills:
                raise SkillNotFoundError(f"skill {skill_id!r} not found")
            relative_path = skills.pop(skill_id).path
            self._write_registry(skills)
            with contextlib.suppress(FileNotFoundError):
                self._safe_path(relative_path).unlink()

    def list_task_types(self) -> TaskTypeList:
        types = sorted({tt for skill in self._enabled().values() for tt in skill.task_types})
        return TaskTypeList(task_types=types, count=len(types))

    @staticmethod
    def _keyword_score(skill_id: str, skill: SkillDefinition, terms: list[str]) -> tuple[int, list[str]]:
        id_tokens = set(_tokens(skill_id))
        tag_tokens = {tok for tag in skill.tags for tok in _tokens(tag)} | set(skill.tags)
        name_tokens = set(_tokens(skill.name))
        task_tokens = {tok for tt in skill.task_types for tok in _tokens(tt)}
        desc_tokens = set(_tokens(skill.description))

        score = 0
        matched: list[str] = []
        for term in terms:
            term_score = 0
            if term in tag_tokens:
                term_score += _WEIGHT_TAG
            if term in id_tokens:
                term_score += _WEIGHT_ID
            if term in name_tokens:
                term_score += _WEIGHT_NAME
            if term in task_tokens:
                term_score += _WEIGHT_TASK_TYPE
            if term in desc_tokens:
                term_score += _WEIGHT_DESCRIPTION
            if term_score:
                matched.append(term)
                score += term_score
        return score, matched

    def search(self, query: str, limit: int = 10) -> SearchResults:
        """Deterministic keyword search across IDs, names, descriptions, tags, and task types."""
        terms = list(dict.fromkeys(_tokens(query)))
        results: list[SearchMatch] = []
        if terms:
            for sid, skill in self._enabled().items():
                score, matched = self._keyword_score(sid, skill, terms)
                if score > 0:
                    results.append(
                        SearchMatch(
                            **self._summary(sid, skill).model_dump(), score=score, matched_terms=matched
                        )
                    )
        results.sort(key=lambda r: (-r.score, r.id))
        results = results[:limit]
        return SearchResults(query=query, results=results, count=len(results))

    def select(self, task_type: str, keywords: list[str] | None = None, limit: int = 10) -> SelectionResults:
        """Select skills for a task: task-type matches first, then keyword relevance."""
        wanted_task = task_type.strip().lower()
        keyword_terms = list(dict.fromkeys(tok for kw in keywords or [] for tok in _tokens(kw)))
        selected: list[SelectedSkill] = []
        for sid, skill in self._enabled().items():
            task_match = wanted_task in skill.task_types
            kw_score, matched = self._keyword_score(sid, skill, keyword_terms) if keyword_terms else (0, [])
            if not task_match and kw_score == 0:
                continue
            reasons = []
            if task_match:
                reasons.append(f"supports task type '{wanted_task}'")
            if matched:
                reasons.append("matches keywords: " + ", ".join(matched))
            score = (_WEIGHT_TASK_TYPE_SELECTION if task_match else 0) + kw_score
            selected.append(
                SelectedSkill(
                    **self._summary(sid, skill).model_dump(),
                    task_types=list(skill.task_types),
                    score=score,
                    explanation="Selected because it " + " and ".join(reasons) + ".",
                )
            )
        selected.sort(key=lambda s: (-s.score, s.id))
        selected = selected[:limit]
        return SelectionResults(
            task_type=wanted_task, keywords=list(keywords or []), skills=selected, count=len(selected)
        )

    def check(self) -> bool:
        """Return True if the registry loads and validates."""
        try:
            self.load()
        except SkillRegistryError:
            return False
        return True
