from fastapi import FastAPI, Depends, HTTPException, status, Security
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timezone, timedelta
import uvicorn
import models, schemas, utils
from typing import List

# Настройка базы данных
DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(DATABASE_URL)
models.Base.metadata.create_all(bind=engine)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

app = FastAPI(title="Custom Auth System with RBAC")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def has_permission(permission_name: str):
    def dependency(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
        # Получаем все роли пользователя
        user_roles = db.query(models.UserRole).filter(models.UserRole.user_id == current_user.id).all()
        role_ids = [ur.role_id for ur in user_roles]

        # Получаем все разрешения для этих ролей
        permissions = db.query(models.Permission).join(
            models.RolePermission
        ).filter(
            models.RolePermission.role_id.in_(role_ids)
        ).all()

        permission_names = [p.name for p in permissions]

        if permission_name not in permission_names:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: insufficient permissions"
            )
        return current_user
    return dependency

def get_current_user(token: str = Security(utils.decode_token), db: Session = Depends(get_db)):
    user_id = token.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )
    user = db.query(models.User).filter(models.User.id == user_id, models.User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

def init_test_data(db: Session):
    # Создаём разрешения, если их ещё нет
    permissions_data = [
        {"name": "read:users", "description": "Просмотр пользователей"},
        {"name": "update:users", "description": "Обновление пользователей"},
        {"name": "delete:users", "description": "Удаление пользователей"},
        {"name": "manage:roles", "description": "Управление ролями и разрешениями"},
    ]
    for perm_data in permissions_data:
        existing_perm = db.query(models.Permission).filter(
            models.Permission.name == perm_data["name"]
        ).first()
        if not existing_perm:
            perm = models.Permission(**perm_data)
            db.add(perm)
    db.commit()

    # Создаём роли, если их ещё нет
    roles_data = [
        {"name": "user", "description": "Базовый пользователь"},
        {"name": "moderator", "description": "Модератор с расширенными правами"},
        {"name": "admin", "description": "Администратор системы"},
    ]
    for role_data in roles_data:
        existing_role = db.query(models.Role).filter(
            models.Role.name == role_data["name"]
        ).first()
        if not existing_role:
            role = models.Role(**role_data)
            db.add(role)
    db.commit()

    # Назначаем разрешения ролям, если связей ещё нет
    admin_role = db.query(models.Role).filter(models.Role.name == "admin").first()
    if admin_role:
        all_perms = db.query(models.Permission).all()
        for perm in all_perms:
            existing_link = db.query(models.RolePermission).filter(
                models.RolePermission.role_id == admin_role.id,
                models.RolePermission.permission_id == perm.id
            ).first()
            if not existing_link:
                role_perm = models.RolePermission(role_id=admin_role.id, permission_id=perm.id)
                db.add(role_perm)

    moderator_role = db.query(models.Role).filter(models.Role.name == "moderator").first()
    read_perm = db.query(models.Permission).filter(models.Permission.name == "read:users").first()
    if moderator_role and read_perm:
        existing_link = db.query(models.RolePermission).filter(
            models.RolePermission.role_id == moderator_role.id,
            models.RolePermission.permission_id == read_perm.id
        ).first()
        if not existing_link:
            role_perm = models.RolePermission(role_id=moderator_role.id, permission_id=read_perm.id)
            db.add(role_perm)

    db.commit()

# Инициализация тестовых данных при запуске
with SessionLocal() as db:
    init_test_data(db)

# Регистрация
@app.post("/register", response_model=schemas.UserResponse, status_code=201)
def register(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    # Валидация: совпадение паролей
    if user_data.password != user_data.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    # Проверка уникальности email
    existing_user = db.query(models.User).filter(models.User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    # Хеширование пароля
    hashed_password = utils.get_password_hash(user_data.password)

    # Создание пользователя
    db_user = models.User(
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        patronymic=user_data.patronymic,
        email=user_data.email,
        password_hash=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    # Присвоение роли по умолчанию (user)
    default_role = db.query(models.Role).filter(models.Role.name == "user").first()
    if default_role:
        user_role = models.UserRole(user_id=db_user.id, role_id=default_role.id)
        db.add(user_role)
        db.commit()

    return db_user

# Вход в систему
@app.post("/login", response_model=schemas.Token)
def login(email: str, password: str, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == email).first()

    if not user or not utils.verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")

    access_token_expires = timedelta(minutes=utils.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = utils.create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# Выход из системы
@app.post("/logout")
def logout():
    return {"message": "Successfully logged out"}

# Обновление профиля
@app.put("/users/me", response_model=schemas.UserResponse)
def update_profile(
    user_update: schemas.UserUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    for key, value in user_update.model_dump(exclude_unset=True).items():
        setattr(current_user, key, value)
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(current_user)
    return current_user

# Удаление аккаунта (мягкое)
@app.delete("/users/me/delete")
def delete_account(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    current_user.is_active = False
    db.commit()
    return {"message": "Account deactivated successfully"}

# Получение информации о текущем пользователе
@app.get("/users/me", response_model=schemas.UserResponse)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user

# Эндпоинты для администратора


@app.get("/permissions", response_model=List[schemas.PermissionResponse],
           dependencies=[Depends(has_permission("manage:roles"))])
def get_permissions(db: Session = Depends(get_db)):
    permissions = db.query(models.Permission).all()
    return permissions


@app.post("/roles/{role_id}/permissions",
          dependencies=[Depends(has_permission("manage:roles"))])
def add_permission_to_role(role_id: int, permission_data: schemas.PermissionRoleAssign,
                           db: Session = Depends(get_db)):
    role = db.query(models.Role).filter(models.Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    permission = db.query(models.Permission).filter(
        models.Permission.name == permission_data.permission_name
    ).first()
    if not permission:
        raise HTTPException(status_code=404, detail="Permission not found")

    # Проверяем, не назначена ли уже эта связь
    existing = db.query(models.RolePermission).filter(
        models.RolePermission.role_id == role_id,
        models.RolePermission.permission_id == permission.id
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Permission already assigned to role")

    role_perm = models.RolePermission(role_id=role_id, permission_id=permission.id)
    db.add(role_perm)
    db.commit()
    return {"message": "Permission added to role"}

@app.delete("/roles/{role_id}/permissions/{permission_id}",
           dependencies=[Depends(has_permission("manage:roles"))])
def remove_permission_from_role(role_id: int, permission_id: int, db: Session = Depends(get_db)):
    role_perm = db.query(models.RolePermission).filter(
        models.RolePermission.role_id == role_id,
        models.RolePermission.permission_id == permission_id
    ).first()

    if not role_perm:
        raise HTTPException(status_code=404, detail="Permission assignment not found")

    db.delete(role_perm)
    db.commit()
    return {"message": "Permission removed from role"}

@app.get("/users/{user_id}/roles", response_model=List[schemas.Role],
           dependencies=[Depends(has_permission("manage:roles"))])
def get_user_roles(user_id: int, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    roles = db.query(models.Role).join(
        models.UserRole
    ).filter(
        models.UserRole.user_id == user_id
    ).all()

    return roles

@app.post("/users/{user_id}/roles/{role_id}",
          dependencies=[Depends(has_permission("manage:roles"))])
def assign_role_to_user(user_id: int, role_id: int, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    role = db.query(models.Role).filter(models.Role.id == role_id).first()

    if not user or not role:
        raise HTTPException(status_code=404, detail="User or role not found")

    # Проверяем, не назначена ли уже роль
    existing = db.query(models.UserRole).filter(
        models.UserRole.user_id == user_id,
        models.UserRole.role_id == role_id
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Role already assigned to user")

    user_role = models.UserRole(user_id=user_id, role_id=role_id)
    db.add(user_role)
    db.commit()
    return {"message": f"Role '{role.name}' assigned to user"}

@app.delete("/users/{user_id}/roles/{role_id}",
           dependencies=[Depends(has_permission("manage:roles"))])
def remove_role_from_user(user_id: int, role_id: int, db: Session = Depends(get_db)):
    user_role = db.query(models.UserRole).filter(
        models.UserRole.user_id == user_id,
        models.UserRole.role_id == role_id
    ).first()

    if not user_role:
        raise HTTPException(status_code=404, detail="Role assignment not found")

    db.delete(user_role)
    db.commit()
    return {"message": "Role removed from user"}

# Эндпоинт для просмотра всех пользователей (доступен модераторам и админам)
@app.get("/users", response_model=List[schemas.UserResponse],
           dependencies=[Depends(has_permission("read:users"))])
def get_all_users(db: Session = Depends(get_db)):
    users = db.query(models.User).all()
    return users

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)