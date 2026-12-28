from app.config import Settings
from app.services.auth_service import role_projection

SETTINGS = Settings(
    DATABASE_URL="postgresql://user:pass@localhost/test",
    ADMIN_ROLES="ketua_warden,pentadbir,super_admin",
    WARDEN_ROLE="warden",
)


def test_plain_warden_projection() -> None:
    assert role_projection(["guru_biasa", "warden"], SETTINGS) == (
        "warden",
        False,
        True,
    )


def test_dual_ketua_warden_projection() -> None:
    assert role_projection(["guru_biasa", "ketua_warden", "warden"], SETTINGS) == (
        "warden",
        True,
        True,
    )


def test_ketua_only_projection() -> None:
    assert role_projection(["ketua_warden"], SETTINGS) == ("admin", True, False)


def test_pentadbir_projection() -> None:
    assert role_projection(["pentadbir"], SETTINGS) == ("admin", True, False)


def test_removed_admin_sekolah_has_no_app_role() -> None:
    assert role_projection(["admin_sekolah"], SETTINGS) == ("warden", False, False)


def test_super_admin_projection() -> None:
    assert role_projection(["super_admin"], SETTINGS) == ("admin", True, False)


def test_teacher_only_has_no_app_role() -> None:
    assert role_projection(["guru_biasa"], SETTINGS) == ("warden", False, False)
