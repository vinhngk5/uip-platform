"""Xác thực OIDC JWT/JWKS, Local JWKS Dev Issuer và API Key băm SHA-256."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWK
from uip_core import UIPCoreError

from uip_control_plane.domain.models import AuthPrincipal
from uip_control_plane.domain.rbac import resolve_permissions


class AuthenticationError(UIPCoreError):
    """Ngoại lệ phát sinh khi thông tin xác thực JWT hoặc API Key không hợp lệ."""

    default_error_code = "AUTHENTICATION_FAILED"


def _int_to_base64url(value: int) -> str:
    """Chuyển số nguyên lớn của khóa công khai RSA sang chuỗi base64url theo chuẩn JWK."""
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def hash_api_key(raw_key: str) -> str:
    """Băm API Key bằng SHA-256 để lưu trữ an toàn trong cơ sở dữ liệu."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Sinh cặp `(raw_key, key_prefix, key_hash)` mới hỗ trợ xoay vòng."""
    secret_part = secrets.token_urlsafe(32)
    raw_key = f"uip_k_{secret_part}"
    prefix = raw_key[:14]
    return raw_key, prefix, hash_api_key(raw_key)


class LocalJwksDevIssuer:
    """Bộ phát hành token RS256 + JWKS cục bộ cho môi trường phát triển & kiểm thử.

    Mục đích:
        Phát hành JWT chuẩn OIDC ký bằng khóa RSA-2048 riêng và công bố JWKS công khai
        để mọi request ở môi trường dev đều đi qua cùng pipeline xác thực JWT -> RBAC -> RLS.
    """

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        kid: str = "uip-local-dev-key-1",
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._kid = kid
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._private_pem = self._private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

    def jwks(self) -> dict[str, list[dict[str, str]]]:
        """Trả về tập khóa công khai JWKS chuẩn RFC 7517."""
        pub_numbers = self._private_key.public_key().public_numbers()
        return {
            "keys": [
                {
                    "kty": "RSA",
                    "kid": self._kid,
                    "use": "sig",
                    "alg": "RS256",
                    "n": _int_to_base64url(pub_numbers.n),
                    "e": _int_to_base64url(pub_numbers.e),
                }
            ]
        }

    def issue_token(
        self,
        *,
        subject: str,
        tenant_id: str | None,
        roles: Sequence[str],
        ttl_seconds: int = 3600,
        is_service_account: bool = False,
    ) -> str:
        """Ký và trả về JWT RS256 chứa `sub`, `tenant_id`, `roles`."""
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "iss": self._issuer,
            "aud": self._audience,
            "sub": subject,
            "tenant_id": tenant_id,
            "roles": list(roles),
            "is_service_account": is_service_account,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        }
        return jwt.encode(
            payload,
            self._private_pem,
            algorithm="RS256",
            headers={"kid": self._kid},
        )


class JwtAuthVerifier:
    """Bộ xác thực Bearer JWT dựa trên JWKS (OIDC hoặc Local JWKS Dev Issuer)."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_provider: LocalJwksDevIssuer | None = None,
        static_jwks_json: str | None = None,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._jwks_provider = jwks_provider
        self._static_jwks: dict[str, Any] | None = (
            json.loads(static_jwks_json) if static_jwks_json else None
        )

    def _get_signing_key(self, token: str) -> Any:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthenticationError(
                message=f"Header của JWT không hợp lệ: {exc}",
            ) from None

        kid = header.get("kid")
        jwks_data: dict[str, Any] = (
            self._static_jwks
            if self._static_jwks is not None
            else (self._jwks_provider.jwks() if self._jwks_provider is not None else {"keys": []})
        )
        for key_dict in jwks_data.get("keys", []):
            if kid is None or key_dict.get("kid") == kid:
                return PyJWK.from_dict(key_dict).key

        raise AuthenticationError(
            message="Không tìm thấy khóa công khai JWKS phù hợp để xác thực chữ ký JWT.",
            error_code="INVALID_TOKEN_KEY",
        )

    def verify(
        self,
        token: str,
        *,
        custom_role_permissions: dict[str, set[str]] | None = None,
    ) -> AuthPrincipal:
        """Xác thực chữ ký RS256, `iss`, `aud`, `exp` và xây dựng `AuthPrincipal`."""
        signing_key = self._get_signing_key(token)
        try:
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
            )
        except jwt.ExpiredSignatureError:
            raise AuthenticationError(
                message="Phiên đăng nhập (JWT) đã hết hạn. Vui lòng cấp lại token mới.",
                error_code="TOKEN_EXPIRED",
            ) from None
        except jwt.PyJWTError as exc:
            raise AuthenticationError(
                message=f"Token JWT không hợp lệ: {exc}",
                error_code="INVALID_TOKEN",
            ) from None

        subject = str(claims.get("sub") or "").strip()
        if not subject:
            raise AuthenticationError(
                message="JWT thiếu trường định danh 'sub'.",
                error_code="INVALID_TOKEN_CLAIMS",
            )

        raw_tenant = claims.get("tenant_id")
        tenant_id = str(raw_tenant) if raw_tenant else None
        roles = tuple(str(r) for r in claims.get("roles", []))
        perms = frozenset(resolve_permissions(roles, custom_role_permissions))
        return AuthPrincipal(
            subject=subject,
            tenant_id=tenant_id,
            roles=roles,
            permissions=perms,
            auth_method="jwt",
            is_service_account=bool(claims.get("is_service_account", False)),
        )
