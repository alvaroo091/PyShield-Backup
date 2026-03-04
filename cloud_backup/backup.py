from __future__ import annotations
import os
import sys
import shutil
import tarfile
import zipfile
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import boto3
from botocore.exceptions import BotoCoreError, NoCredentialsError, ClientError


class CloudBackupManager:
    def __init__(self, bucket_name: Optional[str] = None, region: Optional[str] = None, s3_prefix: str = ""):
        env_path = Path.cwd() / ".env"
        load_dotenv(dotenv_path=env_path)
        self.bucket_name = bucket_name or os.getenv("S3_BUCKET")
        self.region = region or os.getenv("AWS_REGION")
        self.s3_prefix = s3_prefix or os.getenv("S3_PREFIX", "")
        self.aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = os.getenv("AWS_SESSION_TOKEN")
        log_file = Path(__file__).parent / "backup.log"
        logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)], format="%(asctime)s %(levelname)s %(message)s")
        self.logger = logging.getLogger("CloudBackupManager")

    def _get_folder_size(self, path: str) -> int:
        total = 0
        for dirpath, _, filenames in os.walk(path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    continue
        return total

    def compress_folder(self, source_path: str, archive_format: str = "tar.gz") -> str:
        source = Path(source_path)
        if not source.exists() or not source.is_dir():
            raise FileNotFoundError(f"Pasta não encontrada: {source_path}")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{source.name}_{timestamp}"
        archive_dir = Path.cwd()
        if archive_format == "zip":
            archive_path = archive_dir / f"{base_name}.zip"
            try:
                free = shutil.disk_usage(archive_dir).free
                needed = self._get_folder_size(str(source))
                if free < needed:
                    raise OSError("Espaço em disco insuficiente para criar o archive")
                with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for root, _, files in os.walk(source):
                        for f in files:
                            full = Path(root) / f
                            arcname = full.relative_to(source.parent)
                            zf.write(full, arcname)
                self.logger.info(f"Compactado em {archive_path}")
                return str(archive_path)
            except PermissionError as e:
                self.logger.exception("Permissão negada ao compactar")
                raise
        else:
            archive_path = archive_dir / f"{base_name}.tar.gz"
            try:
                free = shutil.disk_usage(archive_dir).free
                needed = self._get_folder_size(str(source))
                if free < needed:
                    raise OSError("Espaço em disco insuficiente para criar o archive")
                with tarfile.open(archive_path, "w:gz") as tar:
                    tar.add(str(source), arcname=source.name)
                self.logger.info(f"Compactado em {archive_path}")
                return str(archive_path)
            except PermissionError:
                self.logger.exception("Permissão negada ao compactar")
                raise

    def upload_to_cloud(self, archive_path: str) -> str:
        if not self.bucket_name:
            raise ValueError("Nome do bucket S3 não configurado. Defina S3_BUCKET no .env ou passe ao criar o manager.")

        session_kwargs = {}
        if self.aws_access_key and self.aws_secret_key:
            session_kwargs["aws_access_key_id"] = self.aws_access_key
            session_kwargs["aws_secret_access_key"] = self.aws_secret_key
        if self.aws_session_token:
            session_kwargs["aws_session_token"] = self.aws_session_token
        if self.region:
            session_kwargs["region_name"] = self.region

        try:
            s3 = boto3.client("s3", **session_kwargs) if session_kwargs else boto3.client("s3")
            key = (self.s3_prefix + "/" if self.s3_prefix and not self.s3_prefix.endswith("/") else self.s3_prefix) + os.path.basename(archive_path)
            key = key.lstrip("/")
            s3.upload_file(archive_path, self.bucket_name, key)
            s3_uri = f"s3://{self.bucket_name}/{key}"
            self.logger.info(f"Upload concluído: {s3_uri}")
            return s3_uri
        except (BotoCoreError, NoCredentialsError, ClientError) as e:
            self.logger.exception("Falha no upload para S3")
            raise

    def cleanup(self, archive_path: str) -> None:
        try:
            if os.path.exists(archive_path):
                os.remove(archive_path)
                self.logger.info(f"Arquivo local removido: {archive_path}")
        except Exception:
            self.logger.exception("Erro ao deletar arquivo local")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Backup de pasta para S3")
    parser.add_argument("source", help="Caminho da pasta a ser compactada")
    parser.add_argument("--format", choices=["tar.gz", "zip"], default="tar.gz", help="Formato do arquivo compactado")
    parser.add_argument("--bucket", help="Bucket S3 (sobrepõe S3_BUCKET do .env)")
    parser.add_argument("--prefix", help="Prefixo/chave S3 (sobrescreve S3_PREFIX do .env)")
    args = parser.parse_args()

    manager = CloudBackupManager(bucket_name=args.bucket, s3_prefix=args.prefix or "")

    try:
        archive = manager.compress_folder(args.source, archive_format=args.format)
        s3_uri = manager.upload_to_cloud(archive)
        manager.logger.info(f"Backup concluído com sucesso: {s3_uri}")
        manager.cleanup(archive)
    except Exception as e:
        manager.logger.exception("Operação de backup falhou")
        sys.exit(1)


if __name__ == "__main__":
    main()
