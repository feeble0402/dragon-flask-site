from flask import Flask, render_template, request, redirect, url_for, session
from functools import wraps
from werkzeug.utils import secure_filename
import sqlite3
import os

app = Flask(__name__)

app.secret_key = "dragon-site-secret-key"

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "123456"

DB_NAME = "contacts.db"

UPLOAD_FOLDER = os.path.join("static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def get_db_connection():
    conn = sqlite3.connect(DB_NAME, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_product_image(file):
    if file and file.filename and allowed_file(file.filename):
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

        file.save(filepath)

        return filename

    return None


def init_db():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            price TEXT NOT NULL,
            image_filename TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS site_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT
        )
    """)

    cursor.execute("PRAGMA table_info(products)")
    columns = [column[1] for column in cursor.fetchall()]

    if "image_filename" not in columns:
        cursor.execute("ALTER TABLE products ADD COLUMN image_filename TEXT")

    if "is_active" not in columns:
        cursor.execute("ALTER TABLE products ADD COLUMN is_active INTEGER DEFAULT 1")

    cursor.execute("SELECT COUNT(*) FROM products")
    product_count = cursor.fetchone()[0]

    if product_count == 0:
        default_products = [
            ("商品 A", "適合日常使用，品質穩定，價格實惠。", "NT$ 399", None, 1),
            ("商品 B", "熱門推薦商品，適合團購與大量採購。", "NT$ 599", None, 1),
            ("商品 C", "高品質嚴選商品，提供完整售後服務。", "NT$ 899", None, 1)
        ]

        cursor.executemany("""
            INSERT INTO products (name, description, price, image_filename, is_active)
            VALUES (?, ?, ?, ?, ?)
        """, default_products)

    conn.commit()
    conn.close()


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return func(*args, **kwargs)
    return wrapper


def get_setting(setting_key):
    conn = get_db_connection()

    setting = conn.execute("""
        SELECT setting_value
        FROM site_settings
        WHERE setting_key = ?
    """, (setting_key,)).fetchone()

    conn.close()

    if setting:
        return setting["setting_value"]

    return None


def set_setting(setting_key, setting_value):
    conn = get_db_connection()

    conn.execute("""
        INSERT INTO site_settings (setting_key, setting_value)
        VALUES (?, ?)
        ON CONFLICT(setting_key)
        DO UPDATE SET setting_value = excluded.setting_value
    """, (setting_key, setting_value))

    conn.commit()
    conn.close()


@app.route("/")
def home():
    banner_image = get_setting("home_banner_image")

    return render_template(
        "index.html",
        title="首頁",
        banner_image=banner_image
    )


@app.route("/about")
def about():
    return render_template("about.html", title="關於我們")


@app.route("/products")
def products():
    conn = get_db_connection()

    products = conn.execute("""
        SELECT id, name, description, price, image_filename
        FROM products
        WHERE is_active = 1
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "products.html",
        title="商品介紹",
        products=products
    )


@app.route("/contact", methods=["GET", "POST"])
def contact():
    success_message = None

    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        message = request.form.get("message")

        conn = get_db_connection()

        conn.execute("""
            INSERT INTO contact_messages (name, email, message)
            VALUES (?, ?, ?)
        """, (name, email, message))

        conn.commit()
        conn.close()

        success_message = f"{name}，我們已收到您的留言，會盡快與您聯繫。"

    return render_template(
        "contact.html",
        title="聯絡我們",
        success_message=success_message
    )


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error_message = None

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        else:
            error_message = "帳號或密碼錯誤，請重新輸入。"

    return render_template(
        "admin_login.html",
        title="後台登入",
        error_message=error_message
    )


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@login_required
def admin_dashboard():
    conn = get_db_connection()

    product_count = conn.execute("""
        SELECT COUNT(*) AS count
        FROM products
    """).fetchone()["count"]

    message_count = conn.execute("""
        SELECT COUNT(*) AS count
        FROM contact_messages
    """).fetchone()["count"]

    conn.close()

    return render_template(
        "admin_dashboard.html",
        title="後台首頁",
        product_count=product_count,
        message_count=message_count
    )


@app.route("/admin/messages")
@login_required
def admin_messages():
    conn = get_db_connection()

    messages = conn.execute("""
        SELECT id, name, email, message, created_at
        FROM contact_messages
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin_messages.html",
        title="留言管理",
        messages=messages
    )


@app.route("/admin/products", methods=["GET", "POST"])
@login_required
def admin_products():
    success_message = None
    error_message = None

    if request.method == "POST":
        name = request.form.get("name")
        description = request.form.get("description")
        price = request.form.get("price")
        image = request.files.get("image")

        if not name or not description or not price:
            error_message = "商品名稱、商品說明與商品價格皆為必填，請確認後再送出。"
        else:
            image_filename = save_product_image(image)

            conn = get_db_connection()

            conn.execute("""
                INSERT INTO products (name, description, price, image_filename, is_active)
                VALUES (?, ?, ?, ?, ?)
            """, (name, description, price, image_filename, 1))

            conn.commit()
            conn.close()

            success_message = f"商品「{name}」已新增成功。"

    conn = get_db_connection()

    products = conn.execute("""
        SELECT id, name, description, price, image_filename, is_active, created_at
        FROM products
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin_products.html",
        title="商品管理",
        products=products,
        success_message=success_message,
        error_message=error_message
    )


@app.route("/admin/products/delete/<int:product_id>", methods=["POST"])
@login_required
def delete_product(product_id):
    conn = get_db_connection()

    conn.execute("""
        DELETE FROM products
        WHERE id = ?
    """, (product_id,))

    conn.commit()
    conn.close()

    return redirect(url_for("admin_products"))


@app.route("/admin/products/toggle/<int:product_id>", methods=["POST"])
@login_required
def toggle_product(product_id):
    conn = get_db_connection()

    product = conn.execute("""
        SELECT id, is_active
        FROM products
        WHERE id = ?
    """, (product_id,)).fetchone()

    if product:
        new_status = 0 if product["is_active"] == 1 else 1

        conn.execute("""
            UPDATE products
            SET is_active = ?
            WHERE id = ?
        """, (new_status, product_id))

        conn.commit()

    conn.close()

    return redirect(url_for("admin_products"))


@app.route("/admin/products/edit/<int:product_id>", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    conn = get_db_connection()

    product = conn.execute("""
        SELECT id, name, description, price, image_filename, is_active
        FROM products
        WHERE id = ?
    """, (product_id,)).fetchone()

    if product is None:
        conn.close()
        return redirect(url_for("admin_products"))

    if request.method == "POST":
        name = request.form.get("name") or product["name"]
        description = request.form.get("description") or product["description"]
        price = request.form.get("price") or product["price"]
        image = request.files.get("image")

        image_filename = save_product_image(image)

        if image_filename:
            conn.execute("""
                UPDATE products
                SET name = ?, description = ?, price = ?, image_filename = ?
                WHERE id = ?
            """, (name, description, price, image_filename, product_id))
        else:
            conn.execute("""
                UPDATE products
                SET name = ?, description = ?, price = ?
                WHERE id = ?
            """, (name, description, price, product_id))

        conn.commit()
        conn.close()

        return redirect(url_for("admin_products"))

    conn.close()

    return render_template(
        "admin_product_edit.html",
        title="編輯商品",
        product=product
    )


@app.route("/admin/banner", methods=["GET", "POST"])
@login_required
def admin_banner():
    success_message = None
    banner_image = get_setting("home_banner_image")

    if request.method == "POST":
        image = request.files.get("banner_image")
        image_filename = save_product_image(image)

        if image_filename:
            set_setting("home_banner_image", image_filename)
            banner_image = image_filename
            success_message = "首頁 Banner 圖片已更新成功。"
        else:
            success_message = "請選擇有效的圖片檔案。"

    return render_template(
        "admin_banner.html",
        title="首頁 Banner 管理",
        banner_image=banner_image,
        success_message=success_message
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)