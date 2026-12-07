from typing import Literal

from pydantic import BaseModel


class PrivilegedUserOut(BaseModel):
    user_id: str
    name: str
    email: str
    role: str


class RoleAssignRequest(BaseModel):
    user_id: str
    name: str
    email: str
    role: Literal["ROLE_ADMIN", "ROLE_SUPER_ADMIN"]
