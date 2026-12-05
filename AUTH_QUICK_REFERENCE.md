# 🚀 User Auth System - Quick Reference

## ⚡ 10-Minute Setup

```bash
# 1. Install
pip install -r requirements.txt

# 2. Database setup
python app/backend/init_db.py
# Create admin user when prompted

# 3. Run
python app/backend/app.py

# 4. Visit
# Signup: http://localhost:5000/signup
# Login:  http://localhost:5000/login
```

---

## 📋 What's New

| Item | Details |
|------|---------|
| **Signup Page** | `/signup` — Create new account |
| **Login Page** | `/login` — User authentication |
| **Profile Page** | `/profile` — Account settings (login required) |
| **Change Password** | `/change-password` — Update password |
| **Database** | SQLite (default) or PostgreSQL |
| **Authentication** | PBKDF2-SHA256 password hashing |
| **Security** | Rate limiting, CSRF, input validation |

---

## 🔐 Security Features

✅ Password hashing (PBKDF2-SHA256)  
✅ Rate limiting (5 attempts/min)  
✅ CSRF protection  
✅ Input sanitization  
✅ Real-time validation  
✅ Audit logging  
✅ IP tracking  

---

## 📁 Files Created (8)

**Backend:**
- `models.py` — Database models
- `user_auth.py` — Authentication routes
- `app_factory.py` — App initialization
- `init_db.py` — Database setup

**Frontend:**
- `signup.html` — Registration form
- `login_user.html` — Login form
- `profile.html` — Profile page
- `change_password.html` — Password form

**Documentation:**
- `USER_AUTH_GUIDE.md` — Full guide
- `USER_AUTH_COMPLETE.md` — Summary

---

## 🧪 Quick Test

```
1. Visit http://localhost:5000/signup
2. Create account:
   - Username: test_user
   - Email: test@example.com
   - Password: TestPass123!
3. Login at http://localhost:5000/login
4. Visit http://localhost:5000/profile
5. Test password change
```

---

## 🔑 Password Rules

✅ Minimum 8 characters  
✅ At least one uppercase (A-Z)  
✅ At least one number (0-9)  
✅ At least one special (!@#$%)  

Example: `SecurePass123!`

---

## 🗄️ Database

**Default:** SQLite (app/backend/auth.db)  
**Tables:** users, login_attempts  
**Initialize:** `python init_db.py`

---

## 👤 User Roles

- **Admin** (👑) — Full access
- **Teacher** (👨‍🏫) — View records, reports
- **User** (👤) — View own data (default)

---

## 🌐 All Routes

```
/signup              — Show signup form
/login               — Show login form
/logout              — Logout & clear session
/profile             — View profile (login required)
/change-password     — Change password (login required)
/api/check-username  — Username availability
/api/check-email     — Email availability
```

---

## ⚙️ Configuration

**Optional Environment Variables:**
```bash
export DATABASE_URL=sqlite:///auth.db
export SECRET_KEY=your-secret-key
export SESSION_TIMEOUT=3600
```

---

## ❓ Common Issues

| Issue | Solution |
|-------|----------|
| ModuleNotFoundError | `pip install -r requirements.txt` |
| No database | `python init_db.py` |
| Rate limit error | Wait 15 minutes or use different IP |
| CSRF error | Clear cookies, refresh page |
| Password weak | Use uppercase, number, special char |

---

## ✅ Checklist

- [ ] `pip install -r requirements.txt`
- [ ] `python app/backend/init_db.py`
- [ ] Create admin user
- [ ] `python app/backend/app.py`
- [ ] Test signup: `/signup`
- [ ] Test login: `/login`
- [ ] Test profile: `/profile` (after login)
- [ ] Test password change
- [ ] Test rate limiting

---

## 📚 Documentation Files

- `USER_AUTH_GUIDE.md` — Complete setup guide
- `USER_AUTH_COMPLETE.md` — Implementation summary
- Code comments in `models.py`, `user_auth.py`

---

## 🎯 Status

✅ Backend complete  
✅ Frontend complete  
✅ Security implemented  
✅ Database ready  
✅ Documentation done  
✅ Ready to test  

---

**Start Now:** `python app/backend/app.py`

Visit: `http://localhost:5000/signup` 🚀
