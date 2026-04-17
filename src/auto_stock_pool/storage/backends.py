from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any, Iterable

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.domain.models import serialize_value
from auto_stock_pool.interfaces.storage import FileArtifactStore
from auto_stock_pool.storage.catalog import ArtifactRecord, StoreContext, relative_to
from auto_stock_pool.storage.locking import atomic_write_bytes, file_lock


class ManagedArtifactStore(FileArtifactStore):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self.base_dir = config.base_dir
        self._context = StoreContext(
            job_name="",
            logical_run_key="",
            profile_name=config.profile_name,
            config_hash=config.config_hash,
        )
        self._records: list[ArtifactRecord] = []
        self._catalog_flushed = False

    def bind_context(self, *, job_name: str, logical_run_key: str, run_id: str = "", **metadata: Any) -> None:
        self._context = StoreContext(
            job_name=job_name,
            logical_run_key=logical_run_key,
            run_id=run_id,
            profile_name=self.config.profile_name,
            config_hash=self.config.config_hash,
            metadata=metadata,
        )
        for record in self._records:
            record.job_name = job_name
            record.logical_run_key = logical_run_key
            record.run_id = run_id or record.run_id
            record.profile_name = self.config.profile_name
            record.config_hash = self.config.config_hash
            record.metadata = {**record.metadata, **metadata}

    def bind_run_id(self, run_id: str) -> None:
        self._context.run_id = run_id
        for record in self._records:
            record.run_id = run_id

    def artifact_records(self) -> list[dict[str, Any]]:
        return [record.to_dict() for record in self._records]

    def write_json(self, path: Path, payload: Any) -> None:
        data = self._json_bytes(payload)
        write_mode = self._write_bytes(path, data)
        row_count = self._infer_row_count(payload)
        self._register(path, "json", data, row_count, write_mode, self._tabular_rows(payload))

    def write_jsonl(self, path: Path, rows: Iterable[dict[str, Any]]) -> None:
        normalized_rows = [self._serialize(row) for row in rows]
        data = self._jsonl_bytes(normalized_rows)
        write_mode = self._write_bytes(path, data)
        self._register(path, "jsonl", data, len(normalized_rows), write_mode, normalized_rows)

    def write_csv(self, path: Path, rows: Iterable[dict[str, Any]]) -> None:
        normalized_rows = [self._serialize(row) for row in rows]
        data = self._csv_bytes(normalized_rows)
        write_mode = self._write_bytes(path, data)
        self._register(path, "csv", data, len(normalized_rows), write_mode, normalized_rows)

    def write_markdown(self, path: Path, content: str) -> None:
        data = content.encode("utf-8")
        write_mode = self._write_bytes(path, data)
        self._register(path, "markdown", data, None, write_mode, None)

    def flush_catalog(self) -> None:
        manifest_path = self.base_dir / self.config.runtime.storage.artifact_manifest_path
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(manifest_path):
            existing = self._read_json_file(manifest_path)
            existing_records = existing if isinstance(existing, list) else []
            existing_records.extend(record.to_dict() for record in self._records)
            self._write_bytes(
                manifest_path,
                json.dumps(existing_records, ensure_ascii=False, indent=2).encode("utf-8"),
                record_write=False,
                use_lock=False,
            )
        if self.config.runtime.storage.enable_duckdb_catalog:
            self._flush_duckdb_catalog()
        self._catalog_flushed = True

    def _register(
        self,
        path: Path,
        fmt: str,
        data: bytes,
        row_count: int | None,
        write_mode: str,
        tabular_rows: list[dict[str, Any]] | None,
    ) -> None:
        targets = ["filesystem"]
        parquet_path: str | None = None
        if tabular_rows and self.config.runtime.storage.enable_parquet_mirror:
            parquet_target = self._write_parquet_mirror(path, tabular_rows)
            if parquet_target:
                parquet_path = parquet_target
                targets.append("parquet")
        if self.config.runtime.storage.enable_duckdb_catalog:
            targets.append("duckdb_catalog")
        record = ArtifactRecord(
            relative_path=relative_to(self.base_dir, path),
            format=fmt,
            bytes_written=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            row_count=row_count,
            backend_targets=targets,
            parquet_path=parquet_path,
            write_mode=write_mode,
            job_name=self._context.job_name,
            logical_run_key=self._context.logical_run_key,
            run_id=self._context.run_id,
            profile_name=self._context.profile_name,
            config_hash=self._context.config_hash,
            metadata=dict(self._context.metadata),
        )
        self._records.append(record)

    def _json_bytes(self, payload: Any) -> bytes:
        return json.dumps(self._serialize(payload), ensure_ascii=False, indent=2).encode("utf-8")

    def _jsonl_bytes(self, rows: list[dict[str, Any]]) -> bytes:
        lines = [json.dumps(row, ensure_ascii=False) for row in rows]
        return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")

    def _csv_bytes(self, rows: list[dict[str, Any]]) -> bytes:
        if not rows:
            return b""
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue().encode("utf-8")

    def _write_bytes(
        self,
        path: Path,
        data: bytes,
        *,
        record_write: bool = True,
        use_lock: bool = True,
    ) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        existed = path.exists()
        if path.exists():
            existing = path.read_bytes()
            if existing == data:
                return "reused"
        if not self.config.runtime.storage.atomic_writes:
            path.write_bytes(data)
            return "updated" if existed else "created"
        atomic_write_bytes(path, data, use_lock=use_lock)
        if not record_write:
            return "updated" if existed else "created"
        return "updated" if existed else "created"

    def _write_parquet_mirror(self, source_path: Path, rows: list[dict[str, Any]]) -> str | None:
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            return None
        parquet_root = self.base_dir / self.config.runtime.storage.parquet_dir
        relative_source = Path(relative_to(self.base_dir, source_path))
        parquet_path = parquet_root / relative_source.with_suffix(".parquet")
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pylist(rows)
        pq.write_table(table, parquet_path)
        return relative_to(self.base_dir, parquet_path)

    def _flush_duckdb_catalog(self) -> None:
        try:
            import duckdb
        except ImportError:
            return
        db_path = self.base_dir / self.config.runtime.storage.duckdb_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = duckdb.connect(str(db_path))
        connection.execute(
            """
            create table if not exists artifact_catalog (
                relative_path varchar,
                format varchar,
                bytes_written bigint,
                sha256 varchar,
                row_count bigint,
                parquet_path varchar,
                write_mode varchar,
                created_at varchar,
                job_name varchar,
                logical_run_key varchar,
                run_id varchar,
                profile_name varchar,
                config_hash varchar,
                metadata_json varchar
            )
            """
        )
        payload = [
            (
                record.relative_path,
                record.format,
                record.bytes_written,
                record.sha256,
                record.row_count,
                record.parquet_path,
                record.write_mode,
                record.created_at,
                record.job_name,
                record.logical_run_key,
                record.run_id,
                record.profile_name,
                record.config_hash,
                json.dumps(record.metadata, ensure_ascii=False),
            )
            for record in self._records
        ]
        if payload:
            connection.executemany(
                """
                insert into artifact_catalog values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                payload,
            )
        connection.close()

    def _tabular_rows(self, payload: Any) -> list[dict[str, Any]] | None:
        serialized = self._serialize(payload)
        if isinstance(serialized, list) and all(isinstance(item, dict) for item in serialized):
            return serialized
        if isinstance(serialized, dict):
            return [serialized]
        return None

    def _infer_row_count(self, payload: Any) -> int | None:
        serialized = self._serialize(payload)
        if isinstance(serialized, list):
            return len(serialized)
        if isinstance(serialized, dict):
            return 1
        return None

    def _serialize(self, payload: Any) -> Any:
        if is_dataclass(payload):
            return serialize_value(payload)
        if isinstance(payload, list):
            return [self._serialize(item) for item in payload]
        if isinstance(payload, dict):
            return {key: self._serialize(value) for key, value in payload.items()}
        return payload

    def _read_json_file(self, path: Path) -> Any:
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
