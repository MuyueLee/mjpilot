"""规则参数，默认即《川麻规则 v7》口径。"""
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Rules:
    cap_fan: int = 3
    pig_points: int = 8
    multi_ron: bool = True
    check_call: bool = True
    rob_kong: bool = True
    kong_add: int = 1
    kong_an: int = 2
    kong_direct: int = 2
    selfdraw_bonus: int = 1
    exchange_three: bool = False
    allow_pinghu: bool = False
    seat_count: int = 4

    def as_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

DEFAULT_RULES = Rules()
