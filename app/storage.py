import os
from typing import Protocol


class StorageBackend(Protocol):
    name: str

    def save(self, job_id: int, data: bytes, *, ext: str = "mp4") -> str: ...
    def read(self, rel: str) -> bytes: ...
    def exists(self, rel: str) -> bool: ...
    def delete(self, rel: str) -> None: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: str):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def _abs(self, rel: str) -> str:
        # 防目录穿越：rel 必须是单层文件名，且解析后仍落在 root 内
        if (not rel or rel in (".", "..") or os.path.isabs(rel)
                or "/" in rel or "\\" in rel or rel != os.path.basename(rel)):
            raise ValueError("unsafe storage path: %r" % rel)
        p = os.path.normpath(os.path.join(self.root, rel))
        root = os.path.normpath(self.root)
        if p != root and not p.startswith(root + os.sep):
            raise ValueError("path escapes storage root: %r" % rel)
        return p

    def save(self, job_id, data, *, ext="mp4") -> str:
        rel = f"job_{job_id}.{ext}"
        with open(self._abs(rel), "wb") as f:
            f.write(data)
        return rel

    def save_asset(self, asset_id, data, *, ext="png") -> str:
        rel = f"asset_{asset_id}.{ext}"
        with open(self._abs(rel), "wb") as f:
            f.write(data)
        return rel

    def read(self, rel):
        with open(self._abs(rel), "rb") as f:
            return f.read()

    def exists(self, rel):
        try:
            return os.path.exists(self._abs(rel))
        except ValueError:
            return False

    def delete(self, rel):
        try:
            p = self._abs(rel)
        except ValueError:
            return
        if os.path.exists(p):
            os.remove(p)


class R2Storage:
    """Cloudflare R2（S3 兼容）存储后端。凭证只在业务服务器配置，GPU 不接触。
    client 可注入（单测用 fake）；不注入时按 endpoint/key 用 boto3 懒创建。"""
    name = "r2"

    def __init__(self, *, bucket, endpoint=None, access_key=None, secret_key=None, public_base=None, client=None):
        self.bucket = bucket
        self.public_base = public_base.rstrip("/") if public_base else None
        if client is not None:
            self._client = client
        else:  # pragma: no cover - 需真实 boto3 + R2 凭证
            import boto3
            self._client = boto3.client(
                "s3", endpoint_url=endpoint, region_name="auto",
                aws_access_key_id=access_key, aws_secret_access_key=secret_key)

    def put(self, key, data, content_type="application/octet-stream"):
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return key

    def save(self, job_id, data, *, ext="mp4") -> str:
        return self.put(f"job_{job_id}.{ext}", data, "video/mp4")

    def read(self, rel):
        return self._client.get_object(Bucket=self.bucket, Key=rel)["Body"].read()

    def exists(self, rel):
        try:
            self._client.head_object(Bucket=self.bucket, Key=rel)
            return True
        except Exception:
            return False

    def delete(self, rel):
        self._client.delete_object(Bucket=self.bucket, Key=rel)

    def url(self, rel):
        return (self.public_base + "/" + rel) if self.public_base else None
