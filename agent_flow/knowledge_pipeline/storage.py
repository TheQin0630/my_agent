from pathlib import Path
from io import BytesIO
from uuid import uuid4
from zipfile import BadZipFile, ZipFile


class DocumentValidationError(ValueError):
    pass


class LocalDocumentStorage:
    SUPPORTED_EXTENSIONS = {".md", ".txt", ".csv", ".docx", ".pdf"}

    def __init__(
        self,
        root: Path,
        max_bytes: int = 20 * 1024 * 1024,
        max_uncompressed_bytes: int = 100 * 1024 * 1024,
    ) -> None:
        self.root = root.resolve()
        self.max_bytes = max_bytes
        self.max_uncompressed_bytes = max_uncompressed_bytes

    def validate(self, filename: str, content: bytes) -> str:
        safe_name = Path(filename).name
        extension = Path(safe_name).suffix.lower()
        if extension not in self.SUPPORTED_EXTENSIONS:
            raise DocumentValidationError(f"不支持的文件类型：{extension or '无扩展名'}")
        if not content:
            raise DocumentValidationError("文件内容不能为空。")
        if len(content) > self.max_bytes:
            raise DocumentValidationError("文件超过允许的大小限制。")
        if extension == ".pdf" and not content.startswith(b"%PDF"):
            raise DocumentValidationError("PDF 文件签名无效。")
        if extension == ".docx" and not content.startswith(b"PK"):
            raise DocumentValidationError("DOCX 文件签名无效。")
        if extension == ".docx":
            try:
                with ZipFile(BytesIO(content)) as archive:
                    if sum(item.file_size for item in archive.infolist()) > self.max_uncompressed_bytes:
                        raise DocumentValidationError("DOCX 解压后超过允许的大小限制。")
                    if "[Content_Types].xml" not in archive.namelist():
                        raise DocumentValidationError("DOCX 文件结构无效。")
            except BadZipFile as exc:
                raise DocumentValidationError("DOCX 文件结构无效。") from exc
        return safe_name

    def save(self, document_id: str, filename: str, content: bytes) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        extension = Path(filename).suffix.lower()
        target = (self.root / f"{document_id}{extension}").resolve()
        if self.root not in target.parents:
            raise DocumentValidationError("文件路径无效。")
        target.write_bytes(content)
        return target

    def delete(self, path: Path) -> None:
        resolved = path.resolve()
        if self.root not in resolved.parents:
            raise DocumentValidationError("文件路径无效。")
        resolved.unlink(missing_ok=True)

    @staticmethod
    def new_document_id() -> str:
        return f"DOC-{uuid4().hex[:16].upper()}"
