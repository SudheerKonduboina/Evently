# Manual Administrator Account Provisioning Guide

Evently intentionally blocks administrator self-registration through public API routes (`POST /api/auth/register` always assigns `role="user"`). New local administrator accounts are provisioned directly against the PostgreSQL database (`event_booking`) using the controlled CLI module `backend/scripts/create_admin.py`.

---

## Method 1: Interactive CLI Provisioning (Recommended)

1. Ensure PostgreSQL (`127.0.0.1:5432`) is running and `backend/.env` (`DATABASE_URL`) points to `event_booking`.
2. Open PowerShell in `backend/` and run the provisioning module inside the virtual environment:

```powershell
Set-Location "c:\Class notes\sem-8\Evently\backend"
.\.venv\Scripts\python.exe -m scripts.create_admin
```

3. Enter the requested fields at the interactive prompts:
   - **Administrator name:** `1`–`120` characters (e.g., `Admin`)
   - **Administrator email:** Valid unique email address (existing customer or admin emails are rejected without role promotion)
   - **Password:** `15`–`128` characters (hidden input via `getpass`)
   - **Confirm password:** Must match the password exactly

4. Expected terminal output:

```text
Administrator account created successfully.
```

---

## Method 2: Non-Interactive Python Provisioning (When Console `getpass` Cannot Be Used)

On Windows, Python's `getpass()` reads from the interactive console rather than redirected standard input. In automated or AI-assisted sessions, call `create_administrator(...)` from `scripts.create_admin` directly using `backend/.venv/Scripts/python.exe`:

```powershell
Set-Location "c:\Class notes\sem-8\Evently\backend"
.\.venv\Scripts\python.exe -c "
from getpass import getpass
from app.core.config import Settings
from app.core.security.password_hasher import Argon2PasswordHasher
from app.database.engine import build_engine
from app.database.session import build_session_factory
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.modules.users.repository import SqlAlchemyUserRepository
from scripts.create_admin import create_administrator

settings = Settings()
engine = build_engine(settings)
session_factory = build_session_factory(engine)
try:
    with session_factory() as session:
        user = create_administrator(
            name='Admin',
            email='admin@gmail.com',
            password=getpass('Enter password (15-128 chars): '),
            unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
            user_repository=SqlAlchemyUserRepository(session),
            password_hasher=Argon2PasswordHasher(),
        )
        print('Created:', user.id, user.email, user.role, user.is_active)
finally:
    engine.dispose()
"
```

---

## Verification Steps

1. **Database Check (Read-Only, Excluding Password Hash):**

```sql
SELECT id, name, email, role, is_active, created_at
FROM users
WHERE email = 'admin@gmail.com';
```

2. **UI Login Check:**
   - Open `http://localhost:5173/login`
   - Sign in with the provisioned email and password
   - Verify automatic redirect to `http://localhost:5173/admin`

---

## Reference Prompt Used

> **Security Note:** The local password has been redacted before committing to Git (`<REDACTED_PASSWORD>`).

```text
Create a new local Evently administrator account using the existing scripts.create_admin provisioning mechanism.
Name: Admin
Email: admin@gmail.com
Password: <REDACTED_PASSWORD>
Role: admin
Execute the account creation against the existing event_booking PostgreSQL database.
Verify that the account is active, has the admin role, and can successfully authenticate.
Do not modify existing accounts, source code, database schema, or Git history. Do not commit or log the password.
Keep PostgreSQL, FastAPI, and React running.
Provide the account creation result and administrator login URL.
```
