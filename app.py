from __future__ import annotations

import io
import json
import os
import re
import secrets
import sqlite3
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import (
    Flask,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFProtect
from PIL import Image
import cloudinary
import cloudinary.uploader
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import turso_db
from dotenv import load_dotenv
load_dotenv()

from urllib.parse import unquote, urlparse

cloudinary_url = os.getenv("CLOUDINARY_URL")

if cloudinary_url:
    parsed_url = urlparse(cloudinary_url)

    cloudinary.config(
        cloud_name=parsed_url.hostname,
        api_key=unquote(parsed_url.username or ""),
        api_secret=unquote(parsed_url.password or ""),
        secure=True,
    )


ALLOWED_IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_GALLERY_IMAGES = 12
TEST_360_FRAMES = [
    f"/static/uploads/360-test-{frame:02d}.svg" for frame in range(1, 13)
]
csrf = CSRFProtect()


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY", secrets.token_hex(32)),
        DATABASE=os.getenv("DATABASE_PATH", str(Path(app.instance_path) / "ab_shoes.db")),
        DATABASE_MODE=os.getenv("DATABASE_MODE", "sqlite").lower(),
        TURSO_DATABASE_URL=os.getenv("TURSO_DATABASE_URL"),
        TURSO_AUTH_TOKEN=os.getenv("TURSO_AUTH_TOKEN"),
        ADMIN_USERNAME=os.getenv("ADMIN_USERNAME", "admin"),
        ADMIN_PASSWORD_HASH=os.getenv(
            "ADMIN_PASSWORD_HASH",
            generate_password_hash(os.getenv("ADMIN_PASSWORD", "change-me")),
        ),
        WTF_CSRF_TIME_LIMIT=3600,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=8 * 60 * 60,
    )
    if test_config:
        app.config.update(test_config)

    csrf.init_app(app)

    @app.before_request
    def load_database() -> None:
        if app.config["DATABASE_MODE"] == "turso":
            database_url = app.config["TURSO_DATABASE_URL"]
            auth_token = app.config["TURSO_AUTH_TOKEN"]

            if not database_url or not auth_token:
                raise RuntimeError("Turso database URL or authentication token is missing.")

            g.db = turso_db.connect(database_url, auth_token)

        else:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row

    @app.teardown_request
    def close_database(_error: Optional[BaseException]) -> None:
        db = getattr(g, "db", None)
        if db is not None:
            db.close()

    if app.config["DATABASE_MODE"] == "turso":
        init_turso_db(app)
    elif app.config["DATABASE_MODE"] == "sqlite":
        init_db(app)
    else:
        raise ValueError(
            f"Unsupported DATABASE_MODE: {app.config['DATABASE_MODE']}"
        )

    register_routes(app)
    return app


def init_db(app: Flask) -> None:
    database = app.config["DATABASE"]
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database)
    try:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                description TEXT NOT NULL,
                sizes TEXT NOT NULL DEFAULT '[]',
                colors TEXT NOT NULL DEFAULT '[]',
                stock_quantity INTEGER NOT NULL DEFAULT 0,
                image_path TEXT NOT NULL DEFAULT '',
                image_paths TEXT NOT NULL DEFAULT '[]',
                published INTEGER NOT NULL DEFAULT 1,
                sold INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE,
                position INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );
            """
        )
        if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO categories (name, slug, position) VALUES (?, ?, ?)",
                (("Badminton Shoes", "badminton", 1), ("Running Shoes", "running", 2)),
            )
        defaults = {
            "whatsapp_number": "03248712885",
            "jazzcash_number": "03248712885",
            "jazzcash_title": "Muhammad mushtaq raza",
            "instagram_url": "https://www.instagram.com/mar318798?lqvp=M296eWIwbXJzdXZz",
            "facebook_url": "",
            "tiktok_url": "https://www.tiktok.com/@abbrandshoes?_r=1&_t=ZN-9Cb8cXwrf4Y",
        }
        db.executemany(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            defaults.items(),
        )
        columns = {row[1] for row in db.execute("PRAGMA table_info(products)").fetchall()}
        required = {
            "sizes": "TEXT NOT NULL DEFAULT '[]'",
            "colors": "TEXT NOT NULL DEFAULT '[]'",
            "stock_quantity": "INTEGER NOT NULL DEFAULT 0",
            "image_path": "TEXT NOT NULL DEFAULT ''",
            "image_paths": "TEXT NOT NULL DEFAULT '[]'",
            "published": "INTEGER NOT NULL DEFAULT 1",
            "sold": "INTEGER NOT NULL DEFAULT 0",
            "created_at": "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
            "updated_at": "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
        }
        for column, definition in required.items():
            if column not in columns:
                db.execute(f"ALTER TABLE products ADD COLUMN {column} {definition}")

        for row in db.execute(
            "SELECT id, image_path, image_paths FROM products"
        ).fetchall():
            paths = parse_json_list(row[2])
            if not paths and row[1]:
                db.execute(
                    "UPDATE products SET image_paths = ? WHERE id = ?",
                    (json.dumps([row[1]]), row[0]),
                )

        if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            seed_products(db)
        db.commit()
    finally:
        db.close()


def init_turso_db(app: Flask) -> None:
    database_url = app.config["TURSO_DATABASE_URL"]
    auth_token = app.config["TURSO_AUTH_TOKEN"]

    if not database_url or not auth_token:
        raise RuntimeError("Turso database credentials are missing.")

    db = turso_db.connect(database_url, auth_token)

    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                description TEXT NOT NULL,
                sizes TEXT NOT NULL DEFAULT '[]',
                colors TEXT NOT NULL DEFAULT '[]',
                stock_quantity INTEGER NOT NULL DEFAULT 0,
                image_path TEXT NOT NULL DEFAULT '',
                image_paths TEXT NOT NULL DEFAULT '[]',
                published INTEGER NOT NULL DEFAULT 1,
                sold INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE,
                position INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            )
        """)

        db.commit()
        print("Turso database tables initialized successfully.")

    finally:
        db.close()



def seed_products(db: sqlite3.Connection) -> None:
    products = [
        (
            "Velocity Pro Badminton",
            "badminton",
            12900,
            "A featherlight indoor court shoe with responsive cushioning and a stable heel.",
            ["39", "40", "41", "42", "43", "44"],
            ["Lime", "Black"],
            18,
            "/static/uploads/badminton.svg",
            ["/static/uploads/badminton.svg"],
            1,
        ),
        (
            "Court Strike Elite",
            "badminton",
            14800,
            "Precision grip and agile lateral support engineered for fast court movement.",
            ["40", "41", "42", "43", "44"],
            ["White", "Lime"],
            12,
            "/static/uploads/badminton.svg",
            TEST_360_FRAMES,
            1,
        ),
        (
            "Aero Pace Runner",
            "running",
            13900,
            "A breathable daily runner with soft rebound for comfortable road miles.",
            ["39", "40", "41", "42", "43", "44", "45"],
            ["Black", "Lime"],
            22,
            "/static/uploads/running.svg",
            ["/static/uploads/running.svg"],
            1,
        ),
        (
            "Tempo X Carbon",
            "running",
            17900,
            "A responsive performance shoe tuned for speed, rhythm, and quick transitions.",
            ["40", "41", "42", "43", "44", "45"],
            ["White", "Black"],
            9,
            "/static/uploads/running.svg",
            ["/static/uploads/running.svg"],
            1,
        ),
    ]
    db.executemany(
        """
        INSERT INTO products
        (name, category, price, description, sizes, colors, stock_quantity,
         image_path, image_paths, published)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                name,
                category,
                price,
                description,
                json.dumps(sizes),
                json.dumps(colors),
                stock,
                image,
                json.dumps(image_paths),
                published,
            )
            for (
                name,
                category,
                price,
                description,
                sizes,
                colors,
                stock,
                image,
                image_paths,
                published,
            ) in products
        ],
    )


def category_exists(db: sqlite3.Connection, slug: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM categories WHERE slug = ? AND active = 1", (slug,)
        ).fetchone()
        is not None
    )


def get_settings(db: sqlite3.Connection) -> Dict[str, str]:
    rows = db.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


def get_categories(
    db: sqlite3.Connection, include_inactive: bool = False
) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM categories"
    if not include_inactive:
        sql += " WHERE active = 1"
    sql += " ORDER BY position, id"
    return [serialize_category(row) for row in db.execute(sql).fetchall()]


def serialize_category(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "slug": row["slug"],
        "position": row["position"],
        "active": bool(row["active"]),
    }


def category_slug(value: str, fallback: str) -> str:
    raw = value or fallback
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return slug[:80]


def next_category_position(db: sqlite3.Connection) -> int:
    row = db.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM categories").fetchone()
    return int(row[0])


def register_routes(app: Flask) -> None:
    @app.route("/")
    @app.route("/category/<category>")
    @app.route("/product/<int:product_id>")
    def storefront(category: Optional[str] = None, product_id: Optional[int] = None):
        if category and not category_exists(g.db, category):
            return render_template("404.html"), 404
        return render_template("storefront.html")

    @app.route("/api/products")
    def api_products():
        category = request.args.get("category", "").strip().lower()
        if category and not category_exists(g.db, category):
            return jsonify({"error": "Invalid category"}), 400
        sql = "SELECT * FROM products WHERE published = 1"
        params: List[Any] = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY created_at DESC, id DESC"
        return jsonify([serialize_product(row) for row in g.db.execute(sql, params).fetchall()])

    @app.route("/api/categories")
    def api_categories():
        rows = g.db.execute(
            "SELECT * FROM categories WHERE active = 1 ORDER BY position, id"
        ).fetchall()
        return jsonify([serialize_category(row) for row in rows])

    @app.route("/api/settings")
    def api_settings():
        return jsonify(get_settings(g.db))

    @app.route("/api/products/<int:product_id>")
    def api_product(product_id: int):
        row = g.db.execute(
            "SELECT * FROM products WHERE id = ? AND published = 1", (product_id,)
        ).fetchone()
        if row is None:
            return jsonify({"error": "Product not found"}), 404
        return jsonify(serialize_product(row))

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if session.get("admin"):
            return redirect(url_for("admin_dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "")
            password = request.form.get("password", "")
            if username == app.config["ADMIN_USERNAME"] and check_password_hash(
                app.config["ADMIN_PASSWORD_HASH"], password
            ):
                session.clear()
                session["admin"] = True
                session.permanent = True
                flash("Welcome back.", "success")
                return redirect(url_for("admin_dashboard"))
            flash("Invalid username or password.", "error")
        return render_template("admin/login.html")

    @app.route("/admin/logout", methods=["POST"])
    @admin_required
    def admin_logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("admin_login"))

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        query = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip().lower()
        if category and not category_exists(g.db, category):
            category = ""
        sql = "SELECT * FROM products WHERE 1=1"
        params: List[Any] = []
        if query:
            sql += " AND (name LIKE ? OR description LIKE ?)"
            params.extend([f"%{query}%"] * 2)
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY updated_at DESC, id DESC"
        products = [serialize_product(row) for row in g.db.execute(sql, params).fetchall()]
        return render_template(
            "admin/dashboard.html",
            products=products,
            query=query,
            category=category,
            categories=get_categories(g.db),
        )

    @app.route("/admin/categories")
    @admin_required
    def admin_categories():
        return render_template(
            "admin/categories.html", categories=get_categories(g.db, include_inactive=True)
        )

    @app.route("/admin/settings", methods=["GET", "POST"])
    @admin_required
    def admin_settings():
        if request.method == "POST":
            fields = (
                "whatsapp_number",
                "jazzcash_number",
                "jazzcash_title",
                "instagram_url",
                "facebook_url",
                "tiktok_url",
            )
            for key in fields:
                g.db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, request.form.get(key, "").strip()),
                )
            g.db.commit()
            flash("Social links updated.", "success")
            return redirect(url_for("admin_settings"))
        return render_template("admin/settings.html", settings=get_settings(g.db))

    @app.route("/admin/categories/new", methods=["POST"])
    @admin_required
    def admin_category_new():
        name = request.form.get("name", "").strip()
        slug = category_slug(request.form.get("slug", "").strip(), name)
        if not name or not slug:
            flash("Category name and slug are required.", "error")
            return redirect(url_for("admin_categories"))
        try:
            g.db.execute(
                "INSERT INTO categories (name, slug, position) VALUES (?, ?, ?)",
                (name, slug, next_category_position(g.db)),
            )
            g.db.commit()
            flash("Category added.", "success")
        except sqlite3.IntegrityError:
            flash("A category with that slug already exists.", "error")
        return redirect(url_for("admin_categories"))

    @app.route("/admin/categories/<int:category_id>/edit", methods=["POST"])
    @admin_required
    def admin_category_edit(category_id: int):
        row = g.db.execute(
            "SELECT * FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if row is None:
            flash("Category not found.", "error")
            return redirect(url_for("admin_categories"))
        name = request.form.get("name", "").strip()
        slug = category_slug(request.form.get("slug", "").strip(), name)
        if not name or not slug:
            flash("Category name and slug are required.", "error")
            return redirect(url_for("admin_categories"))
        try:
            g.db.execute(
                "UPDATE categories SET name = ?, slug = ? WHERE id = ?",
                (name, slug, category_id),
            )
            if slug != row["slug"]:
                g.db.execute(
                    "UPDATE products SET category = ? WHERE category = ?",
                    (slug, row["slug"]),
                )
            g.db.commit()
            flash("Category updated.", "success")
        except sqlite3.IntegrityError:
            flash("A category with that slug already exists.", "error")
        return redirect(url_for("admin_categories"))

    @app.route("/admin/categories/<int:category_id>/delete", methods=["POST"])
    @admin_required
    def admin_category_delete(category_id: int):
        row = g.db.execute(
            "SELECT slug FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if row is None:
            flash("Category not found.", "error")
            return redirect(url_for("admin_categories"))
        product_count = g.db.execute(
            "SELECT COUNT(*) FROM products WHERE category = ?", (row["slug"],)
        ).fetchone()[0]
        if product_count:
            flash("Move or delete products in this category before deleting it.", "error")
            return redirect(url_for("admin_categories"))
        g.db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        g.db.commit()
        flash("Category deleted.", "success")
        return redirect(url_for("admin_categories"))

    @app.route("/admin/products/new", methods=["GET", "POST"])
    @admin_required
    def admin_product_new():
        if request.method == "POST":
            result = product_from_form(None)
            if isinstance(result, tuple):
                values, error = result
                flash(error, "error")
                return render_template(
                    "admin/product_form.html",
                    product=values,
                    edit=False,
                    categories=get_categories(g.db),
                )
            product_id = insert_product(result)
            flash("Product added.", "success")
            return redirect(url_for("admin_product_edit", product_id=product_id))
        return render_template(
            "admin/product_form.html",
            product={},
            edit=False,
            categories=get_categories(g.db),
        )

    @app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_product_edit(product_id: int):
        row = g.db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            return render_template("404.html"), 404
        if request.method == "POST":
            result = product_from_form(serialize_product(row))
            if isinstance(result, tuple):
                values, error = result
                flash(error, "error")
                return render_template(
                    "admin/product_form.html",
                    product=values,
                    edit=True,
                    categories=get_categories(g.db),
                )
            update_product(product_id, result)
            flash("Product updated.", "success")
            return redirect(url_for("admin_product_edit", product_id=product_id))
        return render_template(
            "admin/product_form.html",
            product=serialize_product(row),
            edit=True,
            categories=get_categories(g.db),
        )

    @app.route("/admin/products/<int:product_id>/delete", methods=["POST"])
    @admin_required
    def admin_product_delete(product_id: int):
        row = g.db.execute(
            "SELECT image_path, image_paths FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if row is None:
            flash("Product not found.", "error")
            return redirect(url_for("admin_dashboard"))
        g.db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        g.db.commit()
        paths = parse_json_list(row["image_paths"])
        if not paths and row["image_path"]:
            paths = [row["image_path"]]
        for path in paths:
            delete_uploaded_image(path)
        flash("Product deleted.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/products/<int:product_id>/publish", methods=["POST"])
    @admin_required
    def admin_product_publish(product_id: int):
        g.db.execute(
            "UPDATE products SET published = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (product_id,),
        )
        g.db.commit()
        flash("Product published.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/products/<int:product_id>/hide", methods=["POST"])
    @admin_required
    def admin_product_hide(product_id: int):
        g.db.execute(
            "UPDATE products SET published = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (product_id,),
        )
        g.db.commit()
        flash("Product hidden.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/products/<int:product_id>/sold", methods=["POST"])
    @admin_required
    def admin_product_sold(product_id: int):
        g.db.execute(
            "UPDATE products SET sold = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (product_id,),
        )
        g.db.commit()
        flash("Product marked sold.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/products/<int:product_id>/unsold", methods=["POST"])
    @admin_required
    def admin_product_unsold(product_id: int):
        g.db.execute(
            "UPDATE products SET sold = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (product_id,),
        )
        g.db.commit()
        flash("Product marked available.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped


def serialize_product(row: sqlite3.Row) -> Dict[str, Any]:
    image_paths = parse_json_list(row["image_paths"])
    if not image_paths and row["image_path"]:
        image_paths = [row["image_path"]]
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "price": float(row["price"]),
        "description": row["description"],
        "sizes": parse_json_list(row["sizes"]),
        "colors": parse_json_list(row["colors"]),
        "stock_quantity": int(row["stock_quantity"]),
        "image_path": row["image_path"],
        "image_paths": image_paths,
        "published": bool(row["published"]),
        "sold": bool(row["sold"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def parse_json_list(value: str) -> List[str]:
    try:
        parsed = json.loads(value)
        return [str(item) for item in parsed] if isinstance(parsed, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


def product_from_form(existing: Optional[Dict[str, Any]]):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip().lower()
    description = request.form.get("description", "").strip()
    sizes = parse_csv(request.form.get("sizes", ""))
    colors = parse_csv(request.form.get("colors", ""))
    try:
        price = float(request.form.get("price", ""))
        stock = int(request.form.get("stock_quantity", ""))
    except ValueError:
        return form_values(existing), "Price and stock quantity must be valid numbers."

    existing_paths = existing["image_paths"] if existing else []
    selected_removals = set(request.form.getlist("remove_images"))
    retained_paths = [
        path for path in existing_paths if path not in selected_removals
    ]
    values = {
        "name": name,
        "category": category,
        "price": price,
        "description": description,
        "sizes": sizes,
        "colors": colors,
        "stock_quantity": stock,
        "published": "published" in request.form,
        "image_path": existing["image_path"] if existing else "",
        "image_paths": retained_paths,
        "removed_images": [
            path for path in existing_paths if path in selected_removals
        ],
    }
    if not (2 <= len(name) <= 120):
        return values, "Name must be between 2 and 120 characters."
    if not category_exists(g.db, category):
        return values, "Choose a valid category."
    if not (0.01 <= price <= 999999):
        return values, "Price must be between PKR 0.01 and PKR 999,999."
    if not (10 <= len(description) <= 2000):
        return values, "Description must be between 10 and 2,000 characters."
    if not sizes or any(len(size) > 10 for size in sizes):
        return values, "Enter at least one size (comma-separated)."
    if not colors or any(len(color) > 40 for color in colors):
        return values, "Enter at least one color (comma-separated)."
    if not (0 <= stock <= 999999):
        return values, "Stock quantity must be between 0 and 999,999."

    uploads = [
        upload
        for upload in request.files.getlist("images")
        if upload and upload.filename
    ]
    if len(uploads) > MAX_GALLERY_IMAGES:
        return values, f"Upload no more than {MAX_GALLERY_IMAGES} images."
    if len(retained_paths) + len(uploads) > MAX_GALLERY_IMAGES:
        return values, f"A product can have no more than {MAX_GALLERY_IMAGES} images."
    try:
        uploaded_paths = [save_upload(upload) for upload in uploads]
    except ValueError as error:
        return values, str(error)
    values["image_paths"] = retained_paths + uploaded_paths
    if values["image_paths"]:
        values["image_path"] = values["image_paths"][0]
    if not values["image_paths"]:
        return values, "An image is required."
    return values


def form_values(existing: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if existing:
        return dict(existing)
    return {
        "name": request.form.get("name", ""),
        "category": request.form.get("category", ""),
        "price": request.form.get("price", ""),
        "description": request.form.get("description", ""),
        "sizes": parse_csv(request.form.get("sizes", "")),
        "colors": parse_csv(request.form.get("colors", "")),
        "stock_quantity": request.form.get("stock_quantity", ""),
        "published": "published" in request.form,
        "image_path": "",
        "image_paths": [],
    }


def parse_csv(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def save_upload(upload) -> str:
    data = upload.read(MAX_IMAGE_BYTES + 1)

    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 5 MB or smaller.")

    if not data:
        raise ValueError("The uploaded image is empty.")

    if upload.mimetype not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Only JPG, PNG, and WebP images are allowed.")

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            image_format = image.format
    except Exception as error:
        raise ValueError("The uploaded file is not a valid image.") from error

    if image_format not in ("JPEG", "PNG", "WEBP"):
        raise ValueError("Only JPG, PNG, and WebP images are allowed.")

    try:
        result = cloudinary.uploader.upload(
            io.BytesIO(data),
            folder="ab-brand-shoes",
            public_id=uuid.uuid4().hex,
            resource_type="image",
            overwrite=False,
        )

        image_url = result.get("secure_url")

        if not image_url:
            raise ValueError("Cloudinary did not return an image URL.")

        return image_url

    except ValueError:
        raise
    except Exception as error:
        current_app.logger.exception("Cloudinary image upload failed")
        raise ValueError(
            "Image upload failed. Please try again."
        ) from error


def insert_product(values: Dict[str, Any]) -> int:
    cursor = g.db.execute(
        """
        INSERT INTO products
        (name, category, price, description, sizes, colors, stock_quantity,
         image_path, image_paths, published)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            values["name"],
            values["category"],
            values["price"],
            values["description"],
            json.dumps(values["sizes"]),
            json.dumps(values["colors"]),
            values["stock_quantity"],
            values["image_path"],
            json.dumps(values["image_paths"]),
            int(values["published"]),
        ),
    )
    g.db.commit()
    return cursor.lastrowid


def update_product(product_id: int, values: Dict[str, Any]) -> None:
    g.db.execute(
        """
        UPDATE products
        SET name=?, category=?, price=?, description=?, sizes=?, colors=?,
            stock_quantity=?, image_path=?, image_paths=?, published=?,
            updated_at=CURRENT_TIMESTAMP
        WHERE id=?
        """,
        (
            values["name"],
            values["category"],
            values["price"],
            values["description"],
            json.dumps(values["sizes"]),
            json.dumps(values["colors"]),
            values["stock_quantity"],
            values["image_path"],
            json.dumps(values["image_paths"]),
            int(values["published"]),
            product_id,
        ),
    )
    g.db.commit()
    for path in values.get("removed_images", []):
        delete_uploaded_image(path)


def delete_uploaded_image(image_path: str) -> None:
    if not image_path.startswith("/static/uploads/"):
        return
    filename = secure_filename(Path(image_path).name)
    if filename:
        path = Path(current_app.root_path) / "static" / "uploads" / filename
        if path.is_file():
            path.unlink()


app = create_app()
