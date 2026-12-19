"""可预期的业务异常。

服务层只抛出这些异常，API 层统一转换为带 ``detail`` 和 ``code`` 的 JSON 响应，
避免在每个路由里重复写 try/except，也避免用中文字符串猜测 HTTP 状态码。
"""
from __future__ import annotations


class BusinessError(Exception):
    """业务异常基类，默认对应 HTTP 400。"""

    status_code = 400
    code = "business_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ValidationError(BusinessError):
    status_code = 400
    code = "validation_error"


class AuthenticationError(BusinessError):
    status_code = 401
    code = "authentication_error"


class PermissionDeniedError(BusinessError):
    status_code = 403
    code = "permission_denied"


class NotFoundError(BusinessError):
    status_code = 404
    code = "not_found"


class ConflictError(BusinessError):
    status_code = 409
    code = "conflict"
