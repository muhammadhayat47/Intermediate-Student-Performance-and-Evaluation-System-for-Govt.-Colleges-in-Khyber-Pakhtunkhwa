# Security Implementation Guide

## What Was Fixed

### 1. **Password Hashing** ✅
- **Before:** Plain text password comparison (VULNERABLE)
- **After:** PBKDF2 SHA256 hashing with salt using Werkzeug
- **Impact:** Even if database is leaked, passwords remain secure

### 2. **Rate Limiting** ✅
- **Before:** Unlimited login attempts (brute force vulnerability)
- **After:** Max 5 attempts per minute, 15-minute lockout
- **Impact:** Protects against automated password attacks

### 3. **CSRF Protection** ✅
- **Before:** No CSRF token (cross-site forgery vulnerability)
- **After:** Flask-WTF CSRF tokens on login form
- **Impact:** Prevents malicious sites from forcing logins

### 4. **Secure Session Cookies** ✅
- **Before:** Cookies vulnerable to XSS and CSRF
- **After:** HttpOnly, Secure (HTTPS), SameSite=Lax flags
- **Impact:** JS cannot access auth cookies, better CSRF protection

### 5. **Input Validation & Sanitization** ✅
- **Before:** No input validation
- **After:** Length limits, control character removal
- **Impact:** Prevents injection attacks

### 6. **Open Redirect Prevention** ✅
- **Before:** User could redirect to malicious URLs after login
- **After:** Only relative URLs starting with "/" allowed
- **Impact:** Prevents phishing via redirect

---

## Setup Instructions

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

This installs:
- `Flask-WTF` — CSRF protection
- `Flask-Limiter` — Rate limiting
- `Werkzeug` — Secure password hashing

### Step 2: Generate Admin Password Hash

#### Option A: RECOMMENDED (Hashed Password)

Run this command to generate a secure hash:
```bash
python -c "from app.backend.auth import hash_password; print(hash_password('your-secure-password'))"
```

You'll get output like:
```
pbkdf2:sha256$260000$abc123...def456...
```

Copy this and set it in `.env`:
```
ADMIN_PASSWORD_HASH=pbkdf2:sha256$260000$abc123...def456...
```

#### Option B: Quick Testing (Plain Text)

For local testing only, you can use plain text:
```
ADMIN_PASSWORD=your-password
```

⚠️ **This will auto-hash on startup**, but is less secure for production.

### Step 3: Create `.env` File

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Then edit `.env` and add your admin password hash.

### Step 4: Optional - Generate Secret Key

For extra security, generate a strong secret key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Add it to `.env`:
```
SECRET_KEY=your-generated-key-here
```

### Step 5: Run the App

```bash
python app/backend/app.py
```

Visit: `http://localhost:5000/login`

---

## Security Features in Detail

### Rate Limiting
- **5 attempts per minute** on login endpoint
- **15-minute lockout** after exceeding limit
- **IP-based tracking** (accounts for proxies)

### Password Hashing
- **Algorithm:** PBKDF2-SHA256 with 260,000 iterations
- **Salt:** 16 bytes random salt per password
- **Compatible with:** Flask's check_password_hash()

### CSRF Tokens
- **Generated:** Fresh token on each login page load
- **Validated:** Server verifies token on POST
- **Format:** Cryptographically secure 64-character hex string

### Session Security
- **Timeout:** 1 hour of inactivity
- **HttpOnly:** JS cannot access via document.cookie
- **Secure Flag:** HTTPS only (set in production)
- **SameSite:** Lax (prevents cross-site cookie sending)

### Input Validation
- **Password field:** Max 500 characters
- **Null bytes:** Removed (injection protection)
- **Control characters:** Removed (XSS protection)
- **Redirect URLs:** Must be relative, start with /

---

## Environment Variables

### Required (at least one):
```
ADMIN_PASSWORD_HASH=pbkdf2:sha256$...    # Recommended
# OR
ADMIN_PASSWORD=plain-text-password       # Testing only
```

### Optional:
```
SECRET_KEY=your-secret-key               # Auto-generated if not set
```

---

## Testing the Security

### Test 1: Rate Limiting
```bash
# Try logging in with wrong password 6+ times
# You should see: "Too many login attempts. Please try again later."
```

### Test 2: CSRF Protection
```bash
# Remove the csrf_token from the form and submit
# You should see: "Security error: missing token."
```

### Test 3: Password Hashing
```bash
# Check that ADMIN_PASSWORD_HASH is a long hash, not plain text
# Try logging in with the correct password - should work
# Try logging in with wrong password - should fail
```

### Test 4: Secure Cookies
```javascript
// In browser console, try to access the session cookie:
console.log(document.cookie)
// Should NOT show admin session (HttpOnly flag prevents this)
```

---

## API Endpoints - Still Protected

These endpoints now require authentication:

- ✅ `/` — Dashboard
- ✅ `/predict` — Prediction form
- ✅ `/students` — Student records
- ✅ `/analytics` — Model analytics
- ✅ `/search` — Find student
- ✅ `/admin-only/*` — All admin pages

Public endpoints (no auth required):
- 🔓 `/login` — Login page
- 🔓 `/student-help` — Student/parent help page
- 🔓 `/api/chat` — Chatbot endpoint

---

## For Production Deployment

1. **Use Environment Variables:**
   ```bash
   export ADMIN_PASSWORD_HASH="pbkdf2:sha256$..."
   export SECRET_KEY="your-very-long-secret"
   ```

2. **Enable HTTPS:**
   - Set `SESSION_COOKIE_SECURE = True` in production
   - Use a reverse proxy (nginx) with SSL

3. **Use a Production WSGI Server:**
   ```bash
   pip install gunicorn
   gunicorn -w 4 -b 0.0.0.0:5000 app.backend.app:app
   ```

4. **Use Redis for Rate Limiting:**
   - In-memory rate limiting is fine for testing
   - For production, use Redis:
     ```python
     from flask_limiter.backends import RedisBackend
     limiter = Limiter(
         app=app,
         key_func=get_remote_address,
         storage_uri="redis://localhost:6379"
     )
     ```

5. **Monitor Failed Logins:**
   - Log all failed login attempts
   - Alert on repeated failures from same IP

---

## Files Changed

- `requirements.txt` — Added Flask-WTF, Flask-Limiter
- `app/backend/auth.py` — NEW: Authentication module
- `app/backend/app.py` — Updated: Secure login/logout
- `app/frontend/templates/login.html` — Updated: CSRF token, better styling
- `.env.example` — NEW: Setup instructions

---

## Questions?

If you need help:
1. Check the `.env` file is set correctly
2. Make sure dependencies are installed: `pip install -r requirements.txt`
3. Run with debug enabled to see detailed errors
