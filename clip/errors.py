class ClipFormError(ValueError):
    """检窗格或报读格式错误，对应 HTTP 422。"""


class ClipConflict(ValueError):
    """绑定参数冲突、无解、改报或读数无相容实况，对应 HTTP 409。"""


class HandoffNotFound(LookupError):
    """交接号在系统中不存在，对应 HTTP 404。"""
