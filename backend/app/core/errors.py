"""统一错误码与业务异常（对应开发文档 8.2）。"""

from fastapi import status

ERROR_MESSAGES: dict[int, str] = {
    0: "ok",
    10001: "未认证",
    10002: "令牌过期",
    10003: "无权限",
    20001: "资源不存在",
    20002: "参数校验失败",
    30001: "项目状态不允许该操作",
    30002: "会话正在推演中",
    30003: "重复请求（幂等命中）",
    30004: "轮次推进中，请稍后",
    40001: "模型调用超时",
    40002: "模型输出解析失败",
    40003: "剧情规则校验未通过",
    40004: "上下文预算耗尽",
    50000: "内部错误",
}

_HTTP_STATUS: dict[int, int] = {
    10001: status.HTTP_401_UNAUTHORIZED,
    10002: status.HTTP_401_UNAUTHORIZED,
    10003: status.HTTP_403_FORBIDDEN,
    20001: status.HTTP_404_NOT_FOUND,
    20002: 422,
    30001: status.HTTP_409_CONFLICT,
    30002: status.HTTP_409_CONFLICT,
    30003: status.HTTP_409_CONFLICT,
    30004: status.HTTP_429_TOO_MANY_REQUESTS,
    40001: status.HTTP_504_GATEWAY_TIMEOUT,
    40002: status.HTTP_502_BAD_GATEWAY,
    40003: 422,
    40004: 422,
    50000: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


class ApiError(Exception):
    def __init__(self, code: int, message: str | None = None, http_status: int | None = None):
        self.code = code
        self.message = message or ERROR_MESSAGES.get(code, "未知错误")
        self.http_status = http_status or _HTTP_STATUS.get(code, 400)
        super().__init__(self.message)


def not_found(what: str = "资源") -> ApiError:
    return ApiError(20001, f"{what}不存在")
