# 👤 User Authentication System - Complete Guide

## Overview

Your Student Insight project now has a **complete user authentication system** with:
- ✅ User registration (signup)
- ✅ Secure login with password hashing
- ✅ User profiles
- ✅ Password management
- ✅ Role-based access control
- ✅ Database storage
- ✅ Real-time availability checking

---

## 🚀 Quick Setup (10 Minutes)

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Initialize Database
```bash
python app/backend/init_db.py
```

This will:
- Create SQLite database
- Create tables for users and login attempts
- Prompt to create first admin user

### Step 3: Run the Application
```bash
python app/backend/app.py
```

### Step 4: Access the App
```
Signup:  http://localhost:5000/signup
Login:   http://localhost:5000/login
Profile: http://localhost:5000/profile (after login)
```

---

## 📋 Features

### User Registration (Signup)
✅ Create new account with username & email  
✅ Strong password requirements enforced  
✅ Real-time username availability check  
✅ Real-time email availability check  
✅ Password strength indicator  
✅ Email validation  
✅ Secure password hashing  

### User Login
✅ Login with username or email  
✅ Remember me option  
✅ Rate limiting (5 attempts/min)  
✅ CSRF protection  
✅ IP address tracking  
✅ Last login recording  
✅ Login attempt logging  

### User Profile
✅ View account information  
✅ See last login details  
✅ Track account creation date  
✅ View user role  
✅ Change password securely  

### Password Management
✅ Change password anytime  
✅ Current password verification  
✅ Strong password requirements  
✅ Confirmation password check  
✅ Password mismatch prevention  

---

## 🗄️ Database Schema

### Users Table
```sql
CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  username VARCHAR(80) UNIQUE NOT NULL,
  email VARCHAR(120) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  full_name VARCHAR(120),
  role VARCHAR(20) DEFAULT 'user',  -- 'admin', 'teacher', 'user'
  is_active BOOLEAN DEFAULT TRUE,
  created_at DATETIME,
  last_login DATETIME,
  last_ip VARCHAR(45)  -- IPv6 support
);
```

### Login Attempts Table
```sql
CREATE TABLE login_attempts (
  id INTEGER PRIMARY KEY,
  username VARCHAR(80) NOT NULL,
  ip_address VARCHAR(45) NOT NULL,
  success BOOLEAN DEFAULT FALSE,
  attempted_at DATETIME
);
```

---

## 📁 New Files Created

### Backend (Python)
```
✨ models.py         — Database models (User, LoginAttempt)
✨ user_auth.py      — Authentication routes & logic
✨ app_factory.py    — Flask app factory
✨ init_db.py        — Database initialization script
```

### Frontend (HTML)
```
✨ signup.html            — Registration form with validation
✨ login_user.html        — User login form
✨ profile.html           — User profile page
✨ change_password.html   — Password change form
```

### Configuration
```
✨ (Updated requirements.txt with new packages)
```

---

## 🔐 Security Features

### Password Security
- **Algorithm:** PBKDF2-SHA256
- **Salt Length:** 16 bytes
- **Iterations:** 260,000
- **Min Length:** 8 characters
- **Requirements:** Uppercase, number, special char

### Session Security
- **HttpOnly Flag:** Yes (JS cannot access)
- **Secure Flag:** Yes (HTTPS only in production)
- **SameSite Flag:** Lax (CSRF protection)
- **Timeout:** 1 hour of inactivity

### Rate Limiting
- **Login Attempts:** 5 per minute
- **IP-based Tracking:** Yes
- **Lockout Duration:** 15 minutes

### Input Validation
- **Username:** 3+ characters, lowercase
- **Email:** Valid email format
- **Password:** 8+ characters with complexity
- **All inputs:** Sanitized for injection

### Audit Trail
- **Login Attempts:** Logged (success/failure)
- **IP Address Tracking:** All logins
- **Last Login:** Recorded with timestamp
- **Failed Attempts:** Tracked per IP

---

## 📊 User Roles

### Admin (👑)
- Full system access
- Manage users
- View all records
- System settings

### Teacher (👨‍🏫)
- View student data
- Generate reports
- Create predictions
- Manage classes

### User (👤)
- View own data
- Submit complaints
- Check status
- Default role

---

## 🔄 User Flow

### Registration
```
1. User visits /signup
2. Fill form: username, email, password
3. Real-time availability checks
4. Password strength validation
5. Submit form
6. Account created
7. Redirect to login
```

### Login
```
1. User visits /login
2. Enter username/email & password
3. Check rate limiting
4. Verify CSRF token
5. Hash password & compare
6. Create session
7. Redirect to dashboard
```

### Profile
```
1. User clicks profile (after login)
2. View account information
3. See last login details
4. Option to change password
5. View security settings
```

---

## 🧪 Testing

### Test Signup
```bash
1. Visit http://localhost:5000/signup
2. Fill form:
   - Full Name: John Doe
   - Username: john_doe
   - Email: john@example.com
   - Password: SecurePass123!
   - Confirm: SecurePass123!
3. Click "Create Account"
4. Should redirect to login with success message
```

### Test Login
```bash
1. Visit http://localhost:5000/login
2. Enter credentials:
   - Username: john_doe
   - Password: SecurePass123!
3. Click "Sign In"
4. Should redirect to dashboard with welcome message
```

### Test Profile
```bash
1. After login, click "Profile" in sidebar
2. Should show account information
3. Click "Change Password"
4. Enter current and new password
5. Password should change successfully
```

### Test Real-time Validation
```bash
1. Visit signup form
2. Type existing username
3. Should show "Username already taken" immediately
4. Type existing email
5. Should show "Email already registered" immediately
```

### Test Rate Limiting
```bash
1. Visit login page
2. Try 6+ wrong passwords
3. Should get "Too many login attempts" error
4. Wait 15 minutes
5. Should be able to login again
```

---

## 🔑 API Endpoints

### Authentication Routes
```
GET  /signup              — Registration form
POST /signup              — Create new user
GET  /login               — Login form
POST /login               — Authenticate user
GET  /logout              — Logout user
GET  /profile             — View profile (login required)
GET  /change-password     — Change password form (login required)
POST /change-password     — Update password (login required)
```

### API Endpoints
```
GET  /api/check-username  — Check username availability
     ?username=john_doe
     Returns: {available: bool, message: string}

GET  /api/check-email     — Check email availability
     ?email=john@example.com
     Returns: {available: bool, message: string}
```

---

## 🛠️ Configuration

### Environment Variables
```bash
# Database
DATABASE_URL=sqlite:///auth.db    # Default: SQLite local
# DATABASE_URL=postgresql://...   # PostgreSQL in production

# Security
SECRET_KEY=your-secret-key         # Auto-generated if not set

# Session
SESSION_TIMEOUT=3600               # 1 hour default

# Rate Limiting
MAX_LOGIN_ATTEMPTS=5               # Per minute per IP
LOCKOUT_MINUTES=15                 # After max attempts
```

### Database Options
```
# SQLite (Default - for development)
DATABASE_URL=sqlite:///auth.db

# PostgreSQL (Production)
DATABASE_URL=postgresql://user:password@localhost/dbname

# MySQL (Alternative)
DATABASE_URL=mysql+pymysql://user:password@localhost/dbname
```

---

## 📖 File Descriptions

### models.py
Defines database models:
- `User` — User account data & authentication methods
- `LoginAttempt` — Track login attempts for security

### user_auth.py
Authentication routes:
- Signup form & processing
- Login form & authentication
- Profile page
- Password change
- API endpoints for availability checking

### app_factory.py
Flask app initialization:
- Database setup
- Authentication setup
- Extension initialization
- Blueprint registration

### init_db.py
Database initialization:
- Create tables
- Create admin user (interactive)
- Verify database setup

---

## 🚨 Troubleshooting

### "ModuleNotFoundError: No module named 'flask_sqlalchemy'"
```bash
pip install -r requirements.txt
```

### "Database is locked"
```bash
# Close all connections and try again
# Or use PostgreSQL instead of SQLite for production
```

### "CSRF token missing"
```bash
# Make sure signup/login forms include:
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
```

### "Password too weak"
```bash
# Password must contain:
# • At least 8 characters
# • At least one uppercase letter
# • At least one number
# • At least one special character
Example: SecurePass123!
```

### "Rate limit exceeded"
```bash
# Wait 15 minutes after 5 failed login attempts
# Or use different IP address
```

---

## 📈 Next Steps

### Phase 1: Testing (Today)
- [ ] Setup database: `python init_db.py`
- [ ] Create test user
- [ ] Test signup flow
- [ ] Test login flow
- [ ] Test profile page
- [ ] Test password change

### Phase 2: Integration (This Week)
- [ ] Integrate with existing pages
- [ ] Add user profile in navbar
- [ ] Restrict pages to authenticated users
- [ ] Add role-based access
- [ ] Test with real users

### Phase 3: Production (Next Week)
- [ ] Switch to PostgreSQL
- [ ] Enable HTTPS
- [ ] Setup email verification
- [ ] Add password reset
- [ ] Setup backup strategy

---

## 🔒 Security Best Practices

### For Developers
✅ Never commit credentials  
✅ Use environment variables  
✅ Keep dependencies updated  
✅ Validate all inputs  
✅ Use HTTPS in production  
✅ Monitor login attempts  
✅ Backup database regularly  

### For Users
✅ Use strong, unique passwords  
✅ Don't share credentials  
✅ Logout when done  
✅ Update password regularly  
✅ Report suspicious activity  
✅ Keep browser updated  

---

## 📞 Support

### Common Issues
See **Troubleshooting** section above.

### Documentation
- `models.py` — Code comments
- `user_auth.py` — Function docstrings
- `init_db.py` — Setup instructions

### For Help
1. Check error message carefully
2. Review troubleshooting section
3. Check code comments
4. Verify database is initialized

---

## ✅ Implementation Checklist

- [ ] Install dependencies: `pip install -r requirements.txt`
- [ ] Initialize database: `python app/backend/init_db.py`
- [ ] Create admin user (interactive)
- [ ] Start app: `python app/backend/app.py`
- [ ] Visit signup: `http://localhost:5000/signup`
- [ ] Test signup flow
- [ ] Test login flow
- [ ] Test profile page
- [ ] Test password change
- [ ] Test rate limiting
- [ ] Review documentation

---

## 🎉 Success!

Your User Authentication System is ready to use!

```
✅ Signup/Registration
✅ User Login
✅ Password Management
✅ User Profiles
✅ Role-Based Access
✅ Security Logging
✅ Rate Limiting
✅ Database Storage
```

**Start testing:** `python app/backend/app.py`

Visit: `http://localhost:5000/signup` to create your first account!

---

**Created:** October 17, 2026  
**Status:** ✅ Complete & Ready to Test
