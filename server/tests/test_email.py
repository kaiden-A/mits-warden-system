from app.services import email_service


def test_parse_from_with_name() -> None:
    assert email_service.parse_from("Mits Warden <info@elysiaa.com>") == (
        "Mits Warden",
        "info@elysiaa.com",
    )
    assert email_service.parse_from("info@elysiaa.com") == (
        "Mits Warden",
        "info@elysiaa.com",
    )


def test_welcome_template_has_no_temporary_password() -> None:
    parts = email_service.render_email(
        "warden_welcome",
        {
            "name": "Aisyah <script>alert(1)</script>",
            "hostel": "Asrama Puteri",
            "email": "aisyah@mitsai.edu.my",
            "login_url": "http://localhost:3000/login",
        },
    )
    assert "Password:" not in parts["html"]
    assert "MITS Account" in parts["html"]
    assert "Asrama Puteri" in parts["html"]
    assert "aisyah@mitsai.edu.my" in parts["html"]
    assert "<script>" not in parts["html"]
    assert "akaun MITS" in parts["text"]
    assert "Asrama Puteri" in parts["text"]
