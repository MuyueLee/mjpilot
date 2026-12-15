"""内核错误类型。所有非法动作抛 Err，code 供前端翻译。"""
class Err(Exception):
    def __init__(self, code: str, msg: str = ""):
        super().__init__(msg or code)
        self.code = code
        self.msg = msg or code
