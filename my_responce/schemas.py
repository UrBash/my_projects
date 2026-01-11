
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class UserCreate(BaseModel):
    first_name: str
    last_name: str
    patronymic: Optional[str] = None
    email: str
    password: str
    confirm_password: str

class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    patronymic: Optional[str] = None

class UserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    patronymic: Optional[str]
    email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class PermissionResponse(BaseModel):
    id: int
    name: str
    description: str

    class Config:
        from_attributes = True

class PermissionRoleAssign(BaseModel):
    permission_name: str

class Role(BaseModel):
    id: int
    name: str
    description: str

    class Config:
        from_attributes = True