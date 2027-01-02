import io
import sqlite3

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

import app as app_module
from app import create_app


@pytest.fixture()
def app(tmp_path, monkeypatch):

    # Prevent test images from being uploaded to real Cloudinary
    monkeypatch.setattr(
        app_module.cloudinary.uploader,
        "upload",
        lambda *args, **kwargs: {
            "secure_url": "https://res.cloudinary.com/test/image/upload/test.png"
        },
    )

    application = create_app(
        {
            "TESTING": True,
            "DATABASE_MODE": "sqlite",
            "DATABASE": str(tmp_path / "test.db"),
            "WTF_CSRF_ENABLED": False,
            "ADMIN_USERNAME": "test-admin",
            "ADMIN_PASSWORD_HASH": generate_password_hash("test-password"),
        }
    )

    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client):
    return client.post(
        "/admin/login",
        data={"username": "test-admin", "password": "test-password"},
        follow_redirects=False,
    )


def png_upload():
    stream = io.BytesIO()
    Image.new("RGB", (10, 10), "lime").save(stream, format="PNG")
    stream.seek(0)
    return (stream, "shoe.png")


def test_storefront_and_category_api(client):
    assert client.get("/").status_code == 200
    response = client.get("/api/products?category=badminton")
    assert response.status_code == 200
    assert response.json
    assert all(product["category"] == "badminton" for product in response.json)
    test_360 = next(
        product for product in response.json if product["name"] == "Court Strike Elite"
    )
    assert len(test_360["image_paths"]) == 12
    assert test_360["image_paths"][0].endswith("360-test-01.svg")


def test_admin_login_and_product_creation(client, app):
    assert login(client).status_code == 302
    response = client.post(
        "/admin/products/new",
        data={
            "name": "Test Court Shoe",
            "category": "badminton",
            "price": "12500",
            "description": "A test shoe description for the catalog.",
            "sizes": "40, 41",
            "colors": "Black, Lime",
            "stock_quantity": "7",
            "published": "on",
            "images": [png_upload(), png_upload()],
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert response.status_code == 302
    with sqlite3.connect(app.config["DATABASE"]) as db:
        row = db.execute(
            "SELECT name, category, published FROM products WHERE name=?",
            ("Test Court Shoe",),
        ).fetchone()
    assert row == ("Test Court Shoe", "badminton", 1)
    product = client.get("/api/products").json
    created = next(item for item in product if item["name"] == "Test Court Shoe")
    assert len(created["image_paths"]) == 2
    assert created["image_path"] == created["image_paths"][0]


def test_category_api_rejects_invalid_category(client):
    response = client.get("/api/products?category=other")
    assert response.status_code == 400


def test_admin_sold_toggle_keeps_product_published(client, app):
    assert login(client).status_code == 302
    product_id = client.get("/api/products").json[0]["id"]
    response = client.post(
        f"/admin/products/{product_id}/sold", follow_redirects=False
    )
    assert response.status_code == 302
    with sqlite3.connect(app.config["DATABASE"]) as db:
        row = db.execute(
            "SELECT published, sold FROM products WHERE id=?", (product_id,)
        ).fetchone()
    assert row == (1, 1)
    product = next(
        item for item in client.get("/api/products").json if item["id"] == product_id
    )
    assert product["sold"] is True
    response = client.post(
        f"/admin/products/{product_id}/unsold", follow_redirects=False
    )
    assert response.status_code == 302
    product = next(
        item for item in client.get("/api/products").json if item["id"] == product_id
    )
    assert product["sold"] is False
