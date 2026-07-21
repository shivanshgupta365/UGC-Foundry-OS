import hashlib
import os
import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO

import boto3

from .config import Settings, get_settings


class StorageProvider(ABC):
    @abstractmethod
    def save(self, stream: BinaryIO, suffix: str = "") -> tuple[str, str]: ...

    @abstractmethod
    def open(self, key: str) -> BinaryIO: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalFileStorage(StorageProvider):
    def __init__(self, root: Path | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.root = (root or self.settings.asset_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        candidate = (self.root / key).resolve()
        if self.root not in candidate.parents:
            raise ValueError("Invalid storage key")
        return candidate

    def save(self, stream: BinaryIO, suffix: str = "") -> tuple[str, str]:
        clean_suffix = suffix.lower() if suffix.startswith(".") else ""
        key = f"{uuid.uuid4()}{clean_suffix}"
        destination = self._path(key)
        temporary = self.settings.temp_root / f"{key}.part"
        digest = hashlib.sha256()
        with temporary.open("wb") as output:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        os.replace(temporary, destination)
        return key, digest.hexdigest()

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()


class S3CompatibleStorage(StorageProvider):
    def __init__(self, bucket: str, endpoint_url: str | None = None):
        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=endpoint_url)

    def save(self, stream: BinaryIO, suffix: str = "") -> tuple[str, str]:
        key = f"{uuid.uuid4()}{suffix if suffix.startswith('.') else ''}"
        data = stream.read()
        digest = hashlib.sha256(data).hexdigest()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return key, digest

    def open(self, key: str) -> BinaryIO:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except self.client.exceptions.ClientError:
            return False


class MockStorage(LocalFileStorage):
    def clear(self) -> None:
        for child in self.root.iterdir():
            if child.is_file():
                child.unlink()


def copy_atomic(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    shutil.copy2(source, temporary)
    os.replace(temporary, destination)
