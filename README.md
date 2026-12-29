# AB Brand Shoes

Responsive Flask storefront and password-protected admin dashboard for AB Brand Shoes.

## Ubuntu setup

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip nodejs npm
cd "/media/adil/New Volume/AB Shoes"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   
npm install
npm run build
```

Set secrets before starting:

```bash
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD="123"
```

For production, set `ADMIN_PASSWORD_HASH` instead of `ADMIN_PASSWORD`. Generate a hash with:

```bash
python3 -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('choose-a-strong-password'))"
```

Then set `ADMIN_PASSWORD_HASH` to that output. Set `SESSION_COOKIE_SECURE=1` when serving over HTTPS.

## Run

```bash
source .venv/bin/activate
export FLASK_APP=app.py
export FLASK_ENV=development
flask run --host=0.0.0.0 --port=5000
```

Open `http://localhost:5000` for the storefront and `http://localhost:5000/admin/login` for the admin dashboard.

SQLite is initialized automatically at `instance/ab_shoes.db`. Existing products are not deleted. The React storefront is built into `static/react-dist`; rebuild it after changing files in `static/react`.

The admin product form accepts up to 12 JPG, PNG, or WebP images per shoe. Upload the views in clockwise order to create a complete 360° walkaround. On desktop, customers move the cursor across the viewer for smooth, frame-interpolated rotation. Touch users can drag, keyboard users can use arrow keys, and thumbnails provide direct angle selection. Existing products with one image continue to display normally.

The seeded “Court Strike Elite” product includes 12 generated test frames for trying the 360° viewer immediately.

## Checks

```bash
npm run build
pytest -q
```
# AB-Shoes
