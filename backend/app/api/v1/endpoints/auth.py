
from fastapi import (
    APIRouter,
    Response,
    status,
)

from app.api.dependencies import (
    AuthServiceDependency,
    CurrentUser,
)

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
    AuthResponse,
    TokenResponse,
    UserResponse,
    MessageResponse,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


# ----------------------------------------
# Prevent caching sensitive responses
# ----------------------------------------

def prevent_token_caching(
    response: Response,
) -> None:

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


# ========================================
# POST /auth/register
# ========================================

@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new marketplace user",
)
def register(
    request: RegisterRequest,
    response: Response,
    service: AuthServiceDependency,
) -> AuthResponse:

    prevent_token_caching(response)

    return service.register(request)


# ========================================
# POST /auth/login
# ========================================

@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Authenticate user",
)
def login(
    request: LoginRequest,
    response: Response,
    service: AuthServiceDependency,
) -> AuthResponse:

    prevent_token_caching(response)

    return service.login(request)


# ========================================
# POST /auth/refresh
# ========================================

@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token",
)
def refresh(
    request: RefreshTokenRequest,
    response: Response,
    service: AuthServiceDependency,
) -> TokenResponse:

    prevent_token_caching(response)

    return service.refresh(request)


# ========================================
# POST /auth/logout
# ========================================

@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Logout from current session",
)
def logout(
    request: LogoutRequest,
    service: AuthServiceDependency,
) -> MessageResponse:

    return service.logout(request)


# ========================================
# POST /auth/logout-all
# ========================================

@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Logout from all sessions",
)
def logout_all(
    current_user: CurrentUser,
    service: AuthServiceDependency,
) -> MessageResponse:

    return service.logout_all(
        current_user.id
    )


# ========================================
# GET /auth/me
# ========================================

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get authenticated user",
)
def get_me(
    current_user: CurrentUser,
    response: Response,
) -> UserResponse:

    prevent_token_caching(response)

    return current_user
